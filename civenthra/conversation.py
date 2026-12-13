"""Opt-in conversation workspace for source-based study."""
import json
import sqlite3
import re
from pathlib import Path
from uuid import uuid4

from . import assistant, safety, models
from .collect import CollectionError
from .textutil import tokenize


SAMPLE = (
    "排队体现了先到先服务的社会规范。即使没有人指挥，新来的人也会主动站到队尾。",
    "在诊所，大家拿号后分散坐下。虽然看不到队伍，人们仍按号码顺序等候。",
    "公交站有乘客插队时，其他人可能出声提醒。这种日常反馈也会维持共同的规则。",
)


class History:
    """Persist questions only. No source text, credentials or model permissions."""
    def __init__(self, store):
        self.db = store
        store.query("""CREATE TABLE IF NOT EXISTS conversations(
            id TEXT PRIMARY KEY, title TEXT, questions TEXT, archived INTEGER DEFAULT 0)""")

    def save(self, key, title, questions):
        self.db.query("""INSERT INTO conversations(id,title,questions) VALUES(?,?,?)
            ON CONFLICT(id) DO UPDATE SET title=excluded.title,questions=excluded.questions""",
                      key, title, json.dumps(questions, ensure_ascii=False))

    def list(self, term="", archived=False):
        return self.db.query("""SELECT id,title,questions FROM conversations
            WHERE archived=? AND instr(lower(title),lower(?)) ORDER BY rowid DESC""", archived, term)

    def archive(self, key, value):
        self.db.query("UPDATE conversations SET archived=? WHERE id=?", value, key)

    def delete(self, key):
        self.db.query("DELETE FROM conversations WHERE id=?", key)


def topic(question, previous):
    follow = re.search(r"另一个|再举|还有呢|继续|上面|刚才|为什么呢|another example|tell me more",
                       question, re.I)
    return previous if follow and previous else question


def retrieve(folder, query, offset):
    decision = safety.assess(query, [])
    if not decision["allowed"]:
        raise ValueError(decision["notice"])
    if folder is None:
        terms = {t.lower() for t in tokenize(query) if len(t) > 1}
        if not terms.intersection({"社会学", "sociology", "queue", "queueing", "norm", "排队", "规范"}):
            if not any(term in text for term in terms for text in SAMPLE):
                return ()
        i = offset % len(SAMPLE)
        return ((f"原创示例 · 排队观察笔记 § {i+1}", SAMPLE[i]),)
    hits = assistant.books(Path(folder), query)
    rows = [(f"#{h['item']} · {h['title']} § {h['section']} · {h['heading']}", h["quote"])
            for h in hits]
    if rows:
        n = offset % len(rows)
        rows = rows[n:] + rows[:n]
    return tuple(rows)


def page(tabs, store, folder, pool):
    import tkinter as tk
    from tkinter import messagebox, simpledialog, ttk
    from tkinter.scrolledtext import ScrolledText

    history = History(store)
    frame = tk.Frame(tabs, bg="#edf2f5", padx=10, pady=12)
    tabs.add(frame, text="   对话 Chat · 试用   ")
    teal, ink = "#14695f", "#16324a"
    state = {}
    saved = []
    sample = tk.BooleanVar(value=True)
    archived = tk.BooleanVar()
    term = tk.StringVar()
    status = tk.StringVar()
    alias = tk.StringVar(value="local")

    def column(title, side, width):
        panel = tk.Frame(frame, bg="white", padx=10, pady=10, width=width)
        panel.pack(side=side, fill="both", expand=not width, padx=4)
        if width:
            panel.pack_propagate(False)
        tk.Label(panel, text=title, fg=ink, bg="white", font=("TkDefaultFont", -17, "bold")).pack(anchor="w")
        return panel

    def row(parent):
        box = tk.Frame(parent, bg="white")
        box.pack(fill="x", pady=5)
        return box

    def button(parent, label, action, primary=False):
        tk.Button(parent, text=label, command=action, relief="flat", padx=4, pady=4,
                  bg=teal if primary else "#e8eff2", fg="white" if primary else ink).pack(
                      side="left", fill="x", expand=True, padx=1)

    def text(parent, height):
        return ScrolledText(parent, wrap="word", width=16, height=height, padx=9, pady=9,
                            relief="flat", bg="#f3f7f8", fg=ink, spacing3=5)

    left = column("会话  /  Sessions", "left", 190)
    right = column("模式与原文  /  Sources", "right", 275)
    center = column("对话  /  Chat", "left", 0)
    listing = tk.Listbox(left, exportselection=False, relief="flat", selectbackground=teal)
    chat = text(center, 10)
    entry = text(center, 3)
    evidence = text(right, 10)

    def write(widget, value):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("end", value)
        widget.configure(state="disabled")

    def refresh(*_):
        saved[:] = history.list(term.get(), archived.get())
        listing.delete(0, "end")
        for _, title, _ in saved:
            listing.insert("end", title)

    def stop():
        if state.get("job"):
            state["job"].cancel()
        state["token"] = None
        status.set("已停止接收 · Stop receiving")

    def reset(*_, key=None, title="", questions=None):
        stop()
        for tag in chat.tag_names():
            if tag != "sel":
                chat.tag_delete(tag)
        state.clear()
        carry.set(False)
        state.update(key=key, title=title, questions=questions or [], rows=(), query="", offset=0)
        for prior in state["questions"]:
            state["query"] = topic(prior, state["query"])
        entry.delete("1.0", "end")
        write(chat, "\n\n".join("我   " + q for q in state["questions"]) or
              "从问题开始\n\n试问「排队为什么是一种社会规范？」\n再问「给我另一个例子」。\n\n"
              "默认使用原创示例。取消右侧示例选项可检索教育页所选书库。")
        write(evidence, "点击对话中的引文编号，查看对应章节摘录。\n\nClick a reference to locate its excerpt.")
        status.set(("已打开 · " + title if key else "临时会话 · 未保存") + "  |  " + mode.get())
        entry.focus_set()

    def save():
        title = simpledialog.askstring("保存问题 / Save", "仅保存标题与问题（本机明文）\nTitle and questions only",
                                       initialvalue=state["title"] or next(iter(state["questions"]), "")[:24])
        if title and title.strip():
            key = state["key"] or uuid4().hex
            history.save(key, title.strip(), state["questions"])
            state.update(key=key, title=title.strip())
            refresh()
            status.set("问题已保存 · Saved")

    def manage(action):
        if not listing.curselection():
            status.set("请先选中已保存的会话")
            return
        key, title, data = saved[listing.curselection()[0]]
        if action == "open":
            reset(key=key, title=title, questions=json.loads(data))
            return
        if action == "delete":
            if not messagebox.askyesno("删除 Delete", title + "\n删除本机记录？"):
                return
            history.delete(key)
        else:
            history.archive(key, not archived.get())
        if state["key"] == key:
            reset()
        refresh()

    def locate(rows, index):
        write(evidence, "\n\n".join(f"[{i}] {label}\n{quote}" for i, (label, quote) in enumerate(rows, 1)))
        evidence.tag_remove("active", "1.0", "end")
        line_no = 1 + sum(3 + label.count("\n") + quote.count("\n") for label, quote in rows[:index])
        evidence.tag_add("active", f"{line_no}.0", f"{line_no}.end")
        evidence.tag_configure("active", foreground=teal, background="#d0f0e8")
        evidence.see(f"{line_no}.0")

    def append(value, rows=()):
        chat.configure(state="normal")
        chat.insert("end", ("\n\n" if chat.compare("end-1c", ">", "1.0") else "") + value)
        for i, (_, quote) in enumerate(rows):
            tag = uuid4().hex
            chat.insert("end", "\n")
            chat.insert("end", f"[{i+1}] 查看原文  ", tag)
            chat.tag_configure(tag, foreground=teal, underline=True)
            chat.tag_bind(tag, "<Button-1>", lambda e, n=i: locate(rows, n))
            chat.insert("end", quote)
        chat.configure(state="disabled")
        chat.see("end")

    def run(task, done, *args):
        if state.get("token"):
            return
        token = state["token"] = object()
        status.set("本机处理中 · Working")
        job = state["job"] = pool.submit(task, *args)

        def poll():
            if state.get("token") is not token:
                return
            if not job.done():
                frame.after(100, poll)
                return
            state["token"] = None
            try:
                result = job.result()
            except (OSError, ValueError, CollectionError, sqlite3.Error) as error:
                status.set("未完成 · 可重试")
                append(str(error))
                return
            status.set("已完成 · 手动保存问题")
            done(result)
        poll()

    def switch(*_):
        stop()
        state.update(turns=[], rows=(), last="", query="", offset=0)
        write(evidence, "切换服务或模型已清空待发送上下文。历史记录不会自动转发。")
        status.set(mode.get() + " · 已重置上下文")
        carry.set(False)
        context.configure(state="normal" if mode.get() == models.LOCAL else "disabled")

    def review_chat(q, retry):
        provider = mode.get()
        model_id = (cloud_alias if provider == models.CLOUD else local_alias).get().strip()
        turns = state.get("turns", [])
        if retry and turns and turns[-1][0] == q:
            turns = turns[:-1]
        try:
            request = models.prepare(provider, model_id, port.get(), q, turns if carry.get() else ())
        except ValueError as error:
            messagebox.showerror("无法发送", str(error))
            return
        dialog = tk.Toplevel(frame)
        dialog.title("本次请求 · 核对目的地和全部消息")
        dialog.geometry("730x530")
        dialog.transient(frame.winfo_toplevel())
        dialog.grab_set()
        cloud = provider == models.CLOUD
        warning = ("云端请求可能计费，金额未知。请先移除个人信息。仅发送当前问题与系统提示。"
                   if cloud else "本机服务可能记录输入。仅使用可信服务。")
        tk.Label(dialog, text=f"{request.destination}\n{request.model} · 输出上限 1024 tokens\n{warning}",
                 wraplength=680, fg="#943514" if cloud else teal).pack(pady=8)
        view = text(dialog, 12)
        view.pack(fill="both", expand=True)
        write(view, request.preview())

        def confirm():
            dialog.destroy()
            if not retry:
                state["questions"].append(q)
                entry.delete("1.0", "end")
            if len(state["questions"]) == 1 and not retry:
                write(chat, "")
            state.update(last=q, rows=())
            append("我   " + q)
            write(evidence, f"{provider}\n{model_id}\n\n模型生成内容未核实。要核对来源，请切换到离线查书。")

            def received(reply):
                state["turns"] = (turns + [(q, reply)])[-3:] if not cloud and carry.get() else []
                append(f"{model_id} · 模型生成，未经核实\n{reply}")
            run(models.generate, received, request)
        controls = row(dialog)
        button(controls, "确认发送至云端一次" if cloud else "确认本机发送一次", confirm, True)
        button(controls, "取消", dialog.destroy)
        dialog.bind("<Escape>", lambda event: dialog.destroy())

    def ask(event=None, retry=False):
        if state.get("token"):
            return "break"
        q = state.get("last", "") if retry else entry.get("1.0", "end").strip()
        if not q or len(q) > 1000:
            status.set("请输入 1–1000 字的问题")
            return "break"
        decision = safety.assess(q, [])
        if not decision["allowed"]:
            append(decision["notice"])
            return "break"
        if mode.get() != models.SEARCH:
            review_chat(q, retry)
            return "break"
        previous = state["query"]
        query = topic(q, previous)
        offset = state["offset"] + 1 if query == previous and q != query else 0
        if retry:
            query, offset = state["request"]
        else:
            entry.delete("1.0", "end")
            state["questions"].append(q)
        state.update(last=q, rows=(), request=(query, offset))
        write(evidence, "")
        if len(state["questions"]) == 1 and not retry:
            write(chat, "")
        append("我   " + q)

        def found(rows):
            state.update(rows=rows, query=query, offset=offset)
            append("原文摘录 · " + query if rows else "未找到匹配原文，请更换关键词。", rows)
            if rows:
                locate(rows, 0)
        run(retrieve, found, None if sample.get() else folder.get(), query, offset)
        return "break"

    def model():
        if not state["rows"] or state.get("token"):
            status.set("请先检索原文")
            return
        q = state["last"]
        rows = state["rows"]
        name = alias.get().strip()
        review = tk.Toplevel(frame)
        review.title("仅本次发送 · 127.0.0.1:8080 · 服务可能记录输入")
        review.transient(frame.winfo_toplevel())
        review.grab_set()
        view = text(review, 16)
        view.configure(width=64)
        view.pack(fill="both", expand=True)
        write(view, name + "\n" + q + "\n\n" + "\n\n".join(v for _, v in rows))

        def confirm():
            review.destroy()
            run(assistant.select, lambda result: append("本机选文\n" + result), q, rows, name)
        bar = row(review)
        button(bar, "确认发送一次", confirm, True)
        button(bar, "取消", review.destroy)

    button(row(left), "＋ 新建临时会话", reset, True)
    button(row(left), "保存问题 / 改名", save)
    tk.Label(left, text="搜索标题", bg="white", fg=teal).pack(anchor="w")
    ttk.Entry(left, textvariable=term).pack(fill="x", pady=4)
    tk.Checkbutton(left, text="显示归档", variable=archived, command=refresh, bg="white").pack(anchor="w")
    controls = row(left)
    button(controls, "打开", lambda: manage("open"))
    button(controls, "归档/恢复", lambda: manage("archive"))
    button(row(left), "删除选中会话", lambda: manage("delete"))
    listing.pack(fill="both", expand=True)
    listing.bind("<Double-Button-1>", lambda e: manage("open"))
    term.trace_add("write", refresh)
    mode = tk.StringVar(value=models.SEARCH)
    local_alias = tk.StringVar(value="local")
    cloud_alias = tk.StringVar()
    port = tk.StringVar(value="8080")
    carry = tk.BooleanVar()
    choices = [models.SEARCH, models.LOCAL]
    if models.cloud_enabled():
        choices.append(models.CLOUD)
    picker = ttk.Combobox(right, values=choices, textvariable=mode, state="readonly")
    picker.pack(fill="x", pady=5)
    for label, variable in [("本机模型 ID", local_alias), ("本机端口", port)]:
        line = row(right)
        tk.Label(line, text=label, bg="white").pack(side="left")
        ttk.Entry(line, textvariable=variable, width=14).pack(side="right")
    if models.cloud_enabled():
        line = row(right)
        tk.Label(line, text="云端模型 ID", bg="white").pack(side="left")
        ttk.Entry(line, textvariable=cloud_alias, width=14).pack(side="right")
    context = tk.Checkbutton(right, text="附带本机上文（最多三轮）", variable=carry,
                             bg="white", state="disabled", command=lambda: state.update(turns=[]))
    context.pack(anchor="w")
    for setting in (mode, local_alias, port, cloud_alias):
        setting.trace_add("write", switch)
    tk.Label(right, bg="white", text="下方仅用于查书选文 · 端口 8080", fg=teal).pack(anchor="w")
    tk.Checkbutton(right, text="原创示例 · 切换会清空临时对话", bg="white",
                   variable=sample, command=reset).pack(anchor="w", pady=6)
    model_bar = row(right)
    ttk.Entry(model_bar, textvariable=alias, width=10).pack(side="left")
    button(model_bar, "本机模型选文…", model)
    evidence.pack(fill="both", expand=True)
    tk.Label(center, textvariable=status, anchor="w", bg="white", fg=teal, wraplength=300).pack(fill="x", pady=6)
    chat.pack(fill="both", expand=True)
    entry.pack(fill="x", pady=8)
    bar = row(center)
    button(bar, "停止接收", stop)
    button(bar, "重试", lambda: ask(retry=True))
    button(bar, "发送 Enter", ask, True)
    entry.bind("<Return>", ask)
    entry.bind("<Shift-Return>", lambda event: (entry.insert("insert", "\n"), "break")[1])
    folder.trace_add("write", lambda *_: reset() if not sample.get() else None)
    refresh()
    reset()
    tabs.select(0)
