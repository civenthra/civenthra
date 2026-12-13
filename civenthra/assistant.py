"""Per-question private evidence selection. Only reviewed text reaches loopback."""
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

from . import library, library_qa, safety
from .collect import CollectionError


def books(folder, question):
    uri = (Path(folder) / "catalog.sqlite3").resolve().as_uri() + "?mode=ro"
    args = SimpleNamespace(workspace=Path(folder), query=question, item=None, limit=3,
                           model=None, language="auto", port=8080)
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        return library.ask(db, args)["citations"]


def preview(store, folder, question, sources, keyword=""):
    if not question.strip() or len(question) > 1000 or not sources:
        raise ValueError("请输入问题并选择来源 / Enter a question and choose sources")
    decision = safety.assess(question, [])
    if not decision["allowed"]:
        raise ValueError(decision["notice"])
    rows = []

    def add(label, text):
        if text.strip() and safety.assess(text, [])["allowed"]:
            rows.append((label, text[:512]))

    if "journal" in sources:
        notes = store.query("SELECT stamp,substr(note,1,512) FROM journal WHERE note != '' "
                            "AND instr(lower(note),lower(?)) ORDER BY id DESC LIMIT 3", keyword)
        for stamp, text in notes:
            add("日志 Journal · " + stamp, text)
    if "supplies" in sources:
        stock = [r for r in store.supplies() if keyword.casefold() in r[1].casefold()]
        stock.sort(key=lambda r: r[3] >= r[4])
        for stamp, name, unit, amount, minimum in stock[:4]:
            state = "不足 Low" if amount < minimum else "OK"
            add("物资 Supplies · " + stamp,
                f"{name[:150]} | {amount} {unit[:100]} | 下限 Minimum {minimum} | {state}")
    if "books" in sources:
        for hit in books(folder, question):
            add(f"书库 Library · {hit['title']} § {hit['section']} · #{hit['item']}", hit["quote"])
    return tuple(rows)


def select(question, rows, model):
    if not rows or not model.strip():
        raise ValueError("请选择摘录并填写模型 / Select excerpts and enter a model")
    hits = [{"label": label, "excerpt": text} for label, text in rows]
    result = library_qa.answer(question, hits, model=model, port=8080)
    if not result["citations"]:
        return result["answer"]
    return "\n\n".join(f"[{c['number']}] {c['label']}\n{c['quote']}" for c in result["citations"])


def page(tabs, store, folder, pool):
    import tkinter as tk
    from tkinter import ttk, messagebox
    from tkinter.scrolledtext import ScrolledText

    frame = tk.Frame(tabs, bg="white", padx=24, pady=14)
    tabs.add(frame, text="   助手 Assistant   ")
    teal = "#126961"
    state = {"rows": (), "busy": False}

    def line():
        row = tk.Frame(frame, bg="white")
        row.pack(fill="x", pady=4)
        return row

    def label(parent, text):
        tk.Label(parent, text=text, fg="#15334b", bg="white").pack(side="left", padx=(0, 8))

    def button(parent, text, command):
        tk.Button(parent, text=text, bg=teal, fg="white", relief="flat", padx=10, pady=4,
                  command=command).pack(side="left", padx=(0, 10))

    def show(text):
        output.configure(state="normal")
        output.delete("1.0", "end")
        output.insert("1.0", text)
        output.configure(state="disabled")

    def invalidate(*_):
        state["rows"] = ()
        state["token"] = object()
        picks.delete(0, "end")
        show("仅在本机预览。勾选来源后预览，点击列表逐条选择或取消。\n"
             "Preview locally. Click individual rows to include or exclude them.")

    def clear():
        for flag in flags.values():
            flag.set(False)
        question.set("")
        keyword.set("")
        invalidate()

    def execute(fn, args, local):
        if state["busy"]:
            return
        token = state["token"]
        state["busy"] = True
        show("正在本机检索 / Searching locally" if local else "正在等待本机模型 / Waiting for local model")
        job = pool.submit(fn, *args)

        def finish():
            if not job.done():
                frame.after(120, finish)
                return
            state["busy"] = False
            if token is not state["token"]:
                return
            try:
                result = job.result()
            except (OSError, sqlite3.Error, CollectionError, ValueError) as error:
                show("请检查来源或本机服务 / Check catalog or local service\n" + str(error))
                return
            if not local:
                show(result)
                return
            state["rows"] = result
            for i, (source, text) in enumerate(result, 1):
                picks.insert("end", f"{i}   {source}   ·   {' '.join(text.split())[:55]}")
            show("\n\n".join(f"{i}   {source}\n{text}" for i, (source, text) in enumerate(result, 1))
                 or "暂无匹配 / No matching excerpts")
        finish()

    def search():
        if not state["busy"]:
            invalidate()
            chosen = {name for name, flag in flags.items() if flag.get()}
            execute(preview, (store, folder.get(), question.get(), chosen, keyword.get().strip()), True)

    def send():
        if state["busy"]:
            return
        rows = tuple(state["rows"][i] for i in picks.curselection())
        if not rows or not model.get().strip():
            messagebox.showinfo("Civenthra", "请选择摘录并填写模型 / Select excerpts and enter a model")
            return
        prompt, alias = question.get(), model.get().strip()
        dialog = tk.Toplevel(frame)
        dialog.title("仅授权一次 / Review once · 127.0.0.1:8080")
        dialog.geometry("720x510")
        dialog.transient(frame.winfo_toplevel())
        dialog.grab_set()
        review = ScrolledText(dialog, wrap="word", padx=12, pady=10, height=15)
        review.pack(fill="both", expand=True)
        review.insert("end", f"Model · {alias}\n\n{prompt}\n\n" +
                      "\n\n".join(f"[{i}] {text}" for i, (_, text) in enumerate(rows, 1)))
        review.configure(state="disabled")
        tk.Label(dialog, text="本机服务可能记录输入。仅使用可信服务。 / A local server may log inputs.").pack()

        def confirm():
            dialog.destroy()
            clear()
            execute(select, (prompt, rows, alias), False)
        button(dialog, "确认发送一次 / Send once", confirm)
        button(dialog, "取消 Cancel", dialog.destroy)

    question, keyword, model = tk.StringVar(), tk.StringVar(), tk.StringVar(value="local")
    flags = {}
    row = line()
    label(row, "问题 Question")
    ttk.Entry(row, textvariable=question).pack(side="left", fill="x", expand=True)
    row = line()
    for key, title in (("journal", "日志 Journal"), ("supplies", "物资 Supplies"), ("books", "书库 Library")):
        flags[key] = tk.BooleanVar()
        tk.Checkbutton(row, text=title, variable=flags[key], bg="white").pack(side="left", padx=(0, 12))
    label(row, "日志与物资筛选 / Filter")
    ttk.Entry(row, textvariable=keyword, width=16).pack(side="left")
    row = line()
    button(row, "本机预览 Preview", search)
    label(row, "模型 Model")
    ttk.Entry(row, textvariable=model, width=16).pack(side="left", padx=(0, 10))
    button(row, "复核所选 Review", send)
    button(row, "清空 Clear", clear)
    label(line(), "来源与摘录   /   Select excerpts   ·   127.0.0.1:8080   ·   最多返回 3 条原文 / Up to 3 quotes")
    picks = tk.Listbox(frame, selectmode="multiple", exportselection=False, height=10,
                       selectbackground=teal, relief="flat", bg="#eef3f5")
    picks.pack(fill="x")
    output = ScrolledText(frame, wrap="word", relief="flat", height=8, padx=8, pady=8)
    output.pack(fill="both", expand=True, pady=6)
    for variable in (question, keyword, folder, *flags.values()):
        variable.trace_add("write", invalidate)
    invalidate()
