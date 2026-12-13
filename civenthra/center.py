"""Local desktop launcher for the verified library and lesson workflows."""
import json
import os
import subprocess
import sys
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4


def invoke(workspace, action, *params):
    module = "lesson" if action in ("demo", "draft", "build") else "library"
    cmd = [sys.executable, "-X", "utf8", "-m", "civenthra." + module,
           "--workspace", str(workspace), action, *params]
    result = subprocess.run(cmd, capture_output=True, encoding="utf8", errors="replace",
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise ValueError(result.stderr.strip()[-600:] or "Check the catalog or model settings.")
    return json.loads(result.stdout)


def display(result):
    if "books" in result:
        return "\n\n".join(f"#{b['item']}   {b['title']}  ·  " +
                           (f"{b['chapters']} §" if b["indexed"] else "待索引 / Pending")
                           for b in result["books"]) or "暂无书目 / No books"
    if "answer" in result or "hits" in result:
        lines = [result.get("answer", "")]
        for hit in result.get("hits", result.get("citations", [])):
            lines.append(f"#{hit['item']}   {hit['title']}   § {hit['section']}   {hit['kind']}\n"
                         + hit.get("quote", hit["excerpt"]) + "\n" + hit["url"])
        return "\n\n".join(lines).strip() or "无匹配 / No matches"
    return json.dumps(result, ensure_ascii=False, indent=2)


def window(root):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter.scrolledtext import ScrolledText

    root.title("文明穹顶   /   Civenthra")
    root.geometry("1040x720")
    root.minsize(890, 690)
    root.configure(bg="#eef3f5")
    ink, teal = "#102940", "#126961"
    font = ("Microsoft YaHei UI" if os.name == "nt" else "TkDefaultFont", -14)
    root.option_add("*Font", font)
    bar = tk.Frame(root, bg=ink, padx=24, pady=17)
    bar.pack(fill="x")
    tk.Label(bar, bg=ink, fg="white", text="文明穹顶    /    Offline Workspace",
             font=(font[0], -23, "bold")).pack(side="left")
    status = tk.StringVar(value="本机就绪  ·  Ready")
    tk.Label(bar, bg=ink, fg="#9ce4cd", textvariable=status).pack(side="right")
    pool = ThreadPoolExecutor(max_workers=1)
    workspace = tk.StringVar(value=str(Path("staging/bulk").resolve()))
    from .workspace import pages
    from . import assistant, conversation
    tabs = ttk.Notebook(root)
    tabs.pack(fill="both", expand=True)
    learn = tk.Frame(tabs, bg="#eef3f5")
    tabs.add(learn, text="   教育 Learn   ")
    try:
        import sqlite3
        store = pages(tabs, Path.home() / ".civenthra" / "private")
        assistant.page(tabs, store, workspace, pool)
        conversation.page(tabs, store, workspace, pool)
    except (OSError, sqlite3.Error) as error:
        messagebox.showerror("Private workspace unavailable", str(error))
    panel = tk.Frame(learn, bg="white", padx=18, pady=14)
    panel.pack(side="left", fill="y", padx=(18, 9), pady=9)
    right = tk.Frame(learn, bg="white", padx=18, pady=14)
    right.pack(side="right", fill="both", expand=True, padx=(9, 18), pady=9)
    Path("staging/education").mkdir(parents=True, exist_ok=True)
    busy = False
    mp4 = tk.BooleanVar()
    last = {}

    def row(parent=panel):
        line = tk.Frame(parent, bg="white")
        line.pack(fill="x", pady=3)
        return line

    def heading(parent, title):
        tk.Label(parent, text=title, bg="white", fg=teal, anchor="w",
                 font=(font[0], -15, "bold")).pack(fill="x", pady=(7, 4))

    def button(parent, text, callback, primary=False):
        tk.Button(parent, text=text, command=callback, relief="flat", cursor="hand2",
                  padx=7, pady=4, bg=teal if primary else "#e6eff1",
                  fg="white" if primary else ink).pack(side="left", expand=True, fill="x", padx=2)

    def field(label, default=""):
        line = row()
        tk.Label(line, text=label, width=15, anchor="w", fg=ink, bg="white").pack(side="left")
        entry = ttk.Entry(line, width=24, font=font)
        entry.insert(0, default)
        entry.pack(side="left", expand=True, fill="x")
        return entry

    def show(text):
        output.configure(state="normal")
        output.delete("1.0", "end")
        output.insert("1.0", text)
        output.configure(state="disabled")

    def choose():
        name = filedialog.askdirectory(title="包含 catalog.sqlite3 的目录 / Catalog folder")
        if name:
            workspace.set(name)

    def run(action, *args):
        nonlocal busy
        if busy:
            messagebox.showinfo("Civenthra", "请等待当前任务完成 / Task in progress")
            return
        if action in ("draft", "translate"):
            if not messagebox.askyesno("Civenthra", "确认有权处理本书并发送到本机模型？\n"
                                       "Authorized to process this book with the local model?"):
                return
            args += ("--confirm-permission",)
        if action == "build":
            draft = filedialog.askopenfilename(title="选择已复核草稿 / Reviewed draft",
                                               filetypes=[("Draft", "*.json")])
            if not draft or not messagebox.askyesno("Civenthra", "已逐段核对讲解、翻译与引文？\n"
                                                     "Reviewed narration, translations and quotes?"):
                return
            args += ("--draft", draft, "--confirm-reviewed")
        video = mp4.get()
        dest = Path("staging/education").resolve() / (action + "-" + uuid4().hex[:10])
        if action == "export":
            args += ("--output", str(dest / "translation.jsonl"))
        if action in ("demo", "draft", "build"):
            args += ("--output", str(dest))
            if action != "draft" and video:
                args += ("--mp4",)
        busy = True
        status.set("处理中  ·  " + action)
        job = pool.submit(invoke, workspace.get(), action, *args)

        def finish():
            nonlocal busy
            if not job.done():
                root.after(150, finish)
                return
            busy = False
            try:
                data = job.result()
                if action in ("demo", "build", "draft"):
                    last["folder"] = dest
                    if action == "draft":
                        show(str(dest) + "\n\n" + (dest / "draft.json").read_text(encoding="utf8"))
                    else:
                        show(str(dest) + "\n\nindex.html   ·   captions.srt   ·   lesson.json"
                             + ("\nlesson.mp4" if video else ""))
                        webbrowser.open((dest / "index.html").as_uri())
                elif action == "export":
                    last["folder"] = dest
                    show(str(dest / "translation.jsonl") + "\n" + display(data))
                else:
                    show(display(data))
                status.set("已完成  ·  Done")
            except (ValueError, OSError) as error:
                status.set("未完成  ·  Check details")
                show(str(error))
        finish()

    heading(panel, "01    书库与问答   /   Library")
    line = row()
    button(line, "选择库 Folder", choose)
    button(line, "索引 Sync", lambda: run("sync", "--limit", "10"))
    button(line, "书目 List", lambda: run("list", "--limit", "50"))
    query = field("关键词 / Query")
    line = row()
    for action, label in [("search", "检索 Search"), ("ask", "原文问答 Ask")]:
        button(line, label, lambda a=action: run(a, "--limit", "8", "--", query.get()), True)
    heading(panel, "02    本机翻译   /   Translation")
    item = field("书号 / Item", "1")
    model = field("模型 / Model", "local")
    target = field("译为 / Target", "zh-CN")
    line = row()
    for command, label in [("translate", "翻译全书 Translate"), ("export", "导出译文 Export")]:
        button(line, label, lambda a=command: run(
            a, "--item=" + item.get(), "--model=" + model.get(), "--target=" + target.get()))
    heading(panel, "03    一分钟课程   /   Lessons")
    section = field("章节 / Section", "1")
    zh = field("中文主题")
    en = field("English topic")
    line = row()
    button(line, "生成草稿 Draft", lambda: run("draft", "--item=" + item.get(), "--model=" + model.get(),
           "--section=" + section.get(), "--subject=" + zh.get(), "--subject-en=" + en.get()))
    button(line, "审后制作 Build", lambda: run("build"), True)
    tk.Checkbutton(panel, bg="white", fg=ink, variable=mp4,
                   text="同时导出 MP4   /   Requires FFmpeg").pack(anchor="w")
    heading(right, "学习工作区   /   Workspace")
    tk.Label(right, textvariable=workspace, anchor="w", fg=teal, bg="white",
             wraplength=440, justify="left").pack(fill="x")
    line = row(right)
    button(line, "播放示例  /  Demo", lambda: run("demo"), True)
    button(line, "输出目录  /  Outputs", lambda: webbrowser.open(
        last.get("folder", Path("staging/education").resolve()).as_uri()))
    output = ScrolledText(right, wrap="word", bg="#f4f7f8", fg=ink, relief="flat",
                          padx=16, pady=14, font=font, width=40, spacing3=6)
    output.pack(expand=True, fill="both", pady=(10, 0))
    show("从一分钟社会学开始  /  Start with sociology\n\n"
         "点击上方示例，无需书库或模型。勾选 MP4 可同时导出视频。\n"
         "Try Demo without a catalog or model. Select MP4 for video.\n\n"
         "选择已入库目录，索引后检索或提问。用 # 后的数字填写书号。\n"
         "Choose an admitted catalog, sync and search. Use the number after #.\n\n"
         "翻译与起草需要本机模型（端口 8080）。请在输出目录编辑 draft.json，复核后制作。\n"
         "Translation and drafting need a local model on port 8080. Edit draft.json "
         "in Outputs before Build. This pane only previews results.")



def main():
    import tkinter as tk
    root = tk.Tk()
    window(root)
    root.mainloop()


if __name__ == "__main__":
    main()
