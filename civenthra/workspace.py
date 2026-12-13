"""Private, local records. No model calls or catalog ingestion."""
import math
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path


TASKS = (
    ("盘点常用物品，记录数量与单位", "Count supplies and record units", "在物资页更新余量，检查低于自定下限的项目。", "Review items below your own thresholds in Supplies."),
    ("复习一段原著", "Review a passage", "在教育页检索主题，核对回答的书名与章节。", "Search in Learn and verify the title and section of each answer."),
    ("记录今天的变化", "Record what changed", "写下观察、疑问和明日计划，可关联本地视频。", "Save an observation, an open question and a plan. Attach a video if useful."),
    ("核对离线备份", "Check offline backups", "退出程序后备份私有目录和视频原件，定期验证副本能否打开。", "Close the app before copying the private folder and original videos. Test your backups."),
)


def media_path(value):
    path = Path(value)
    if (not path.is_absolute() or str(path).startswith(("//", "\\\\")) or
            path.suffix.lower() not in {".mp4", ".mov", ".webm"} or not path.is_file()
            or path.resolve().suffix.lower() != path.suffix.lower()):
        raise ValueError("请选择可用的本机视频 / Choose an existing local MP4, MOV or WebM")
    return path


class Records:
    def __init__(self, folder):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.file = folder / "workspace.sqlite3"
        with closing(sqlite3.connect(self.file)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY, stamp TEXT, note TEXT, video TEXT);
                CREATE TABLE IF NOT EXISTS stock(id INTEGER PRIMARY KEY, stamp TEXT, name TEXT,
                    unit TEXT, amount REAL, minimum REAL);
                CREATE TABLE IF NOT EXISTS tasks(day TEXT, task INTEGER, PRIMARY KEY(day,task));
            """)

    def query(self, sql, *params):
        with closing(sqlite3.connect(self.file)) as db, db:
            return db.execute(sql, params).fetchall()

    def log(self, note, video=""):
        if not note.strip() and not video:
            raise ValueError("请输入内容 / Add a note or video")
        self.query("INSERT INTO journal(stamp,note,video) VALUES(?,?,?)",
                   datetime.now().astimezone().isoformat(timespec="seconds"), note.strip(),
                   str(media_path(video)) if video else "")

    def notes(self, term=""):
        return self.query("SELECT stamp,note,video FROM journal WHERE instr(lower(note),lower(?)) "
                          "ORDER BY id DESC LIMIT 200", term)

    def count(self, name, unit, amount, minimum):
        amount, minimum = float(amount), float(minimum)
        if not name.strip() or not unit.strip() or not all(
                math.isfinite(x) and x >= 0 for x in (amount, minimum)):
            raise ValueError("请检查名称、单位和数量 / Check name, unit and quantities")
        self.query("INSERT INTO stock(stamp,name,unit,amount,minimum) VALUES(?,?,?,?,?)",
                   datetime.now().astimezone().isoformat(timespec="seconds"),
                   name.strip(), unit.strip(), amount, minimum)

    def supplies(self, history=False):
        sql = "SELECT stamp,name,unit,amount,minimum FROM stock"
        if not history:
            sql += " WHERE id IN (SELECT max(id) FROM stock GROUP BY name,unit)"
        return self.query(sql + " ORDER BY id DESC")

    def mark(self, day, index, done):
        self.query("INSERT OR IGNORE INTO tasks VALUES(?,?)" if done else
                   "DELETE FROM tasks WHERE day=? AND task=?", day, index)

    def completed(self, day):
        return {r[0] for r in self.query("SELECT task FROM tasks WHERE day=?", day)}


def pages(tabs, folder):
    import tkinter as tk
    import webbrowser
    from tkinter import filedialog, messagebox, ttk
    from tkinter.scrolledtext import ScrolledText
    from datetime import date, timedelta

    store = Records(folder)

    def page(title, heading):
        frame = tk.Frame(tabs, bg="white", padx=26, pady=18)
        tabs.add(frame, text="   " + title + "   ")
        tk.Label(frame, text=heading, font=("TkDefaultFont", -21, "bold"),
                 bg="white", fg="#126961").pack(anchor="w", pady=(0, 14))
        return frame

    def row(frame):
        box = tk.Frame(frame, bg="white")
        box.pack(fill="x", pady=6)
        return box

    def button(box, label, callback):
        def call():
            try:
                callback()
            except (ValueError, sqlite3.Error, OSError) as exc:
                messagebox.showerror("Civenthra", str(exc))
        tk.Button(box, text=label, command=call, bg="#126961", fg="white", relief="flat",
                  padx=10, pady=5).pack(side="left", padx=(0, 8))

    journal = page("日志 Journal", "个人日志   /   Private journal")
    tk.Label(journal, text="本机明文保存，仅引用视频路径。 Local plaintext. Video files stay in place.",
             bg="white").pack(anchor="w")
    note = ScrolledText(journal, height=5, wrap="word", relief="flat", bg="#eef3f5", padx=10, pady=8)
    note.pack(fill="x", pady=8)
    video = tk.StringVar()
    line = row(journal)
    button(line, "关联视频 Attach", lambda: video.set(filedialog.askopenfilename(
        filetypes=[("Video", "*.mp4 *.mov *.webm")]) or video.get()))
    button(line, "移除关联 Detach", lambda: video.set(""))
    ttk.Entry(line, state="readonly", textvariable=video).pack(side="left", expand=True, fill="x")
    line = row(journal)
    term = tk.StringVar()
    entries = []
    listing = tk.Listbox(journal, exportselection=False, height=6, relief="flat", bg="#eef3f5")
    preview = ScrolledText(journal, height=6, wrap="word", relief="flat", state="disabled")

    def select(event=None):
        preview.configure(state="normal")
        preview.delete("1.0", "end")
        if listing.curselection():
            stamp, body, path = entries[listing.curselection()[0]]
            preview.insert("1.0", f"{stamp}\n{body}\n{path}")
        preview.configure(state="disabled")

    def refresh():
        entries[:] = store.notes(term.get())
        listing.delete(0, "end")
        for stamp, body, path in entries:
            listing.insert("end", stamp[:16] + "    " + ("▶  " if path else "") + " ".join(body.split())[:80])
        listing.selection_set(0)
        select()

    def save():
        store.log(note.get("1.0", "end-1c"), video.get())
        note.delete("1.0", "end")
        video.set("")
        term.set("")
        refresh()

    def play():
        if not listing.curselection() or not entries[listing.curselection()[0]][2]:
            raise ValueError("请选择视频日志 / Select a video entry")
        webbrowser.open(media_path(entries[listing.curselection()[0]][2]).as_uri())

    button(line, "保存新日志 Save", save)
    ttk.Entry(line, textvariable=term).pack(side="left", padx=8)
    button(line, "检索 Search", refresh)
    button(line, "播放 Play", play)
    listing.bind("<<ListboxSelect>>", select)
    tk.Label(journal, text="最近 200 条匹配记录   /   Latest 200 matches", bg="white", fg="#126961").pack(anchor="w")
    listing.pack(fill="both", expand=True, pady=8)
    tk.Label(journal, text="所选记录   /   Selected entry", bg="white", fg="#126961").pack(anchor="w")
    preview.pack(fill="both", expand=True)
    refresh()

    stock = page("物资 Supplies", "物资盘点   /   Supply counts")
    tk.Label(stock, bg="white", text="同名同单位按最新盘点显示，低于下限标记。 Latest count per name and unit.").pack(anchor="w")
    fields = []
    line = row(stock)
    for label in ("名称 Name", "单位 Unit", "余量 Count", "下限 Minimum"):
        box = tk.Frame(line, bg="white")
        box.pack(side="left", padx=(0, 12))
        tk.Label(box, text=label, bg="white").pack(anchor="w")
        entry = ttk.Entry(box, width=18)
        entry.pack()
        fields.append(entry)
    table = ttk.Treeview(stock, columns=("time", "name", "unit", "amount", "min", "state"), show="headings")
    for col, title in zip(table["columns"], ("时间 Time", "名称 Name", "单位 Unit", "余量 Count", "下限 Min", "状态 Status")):
        table.heading(col, text=title)
        table.column(col, width=175 if col == "time" else 120)
    table.tag_configure("low", foreground="#a33716")

    def counts(history=False):
        table.delete(*table.get_children())
        for stamp, name, unit, amount, minimum in store.supplies(history):
            low = amount < minimum
            table.insert("", "end", values=(stamp[:19], name, unit, amount, minimum,
                         "不足 Low" if low else "OK"), tags=("low",) if low else ())

    def record():
        store.count(*(field.get() for field in fields))
        counts()
        fields[2].delete(0, "end")

    line = row(stock)
    button(line, "记录盘点 Save", record)
    button(line, "当前 Current", counts)
    button(line, "历史 History", lambda: counts(True))
    table.pack(fill="both", expand=True)
    counts()

    daily = page("日常 Daily", "日常清单   /   Daily routine")
    day = tk.StringVar(value=date.today().isoformat())
    checks = []
    line = row(daily)

    def change(delta):
        chosen = date.today() if delta == 0 else date.fromisoformat(day.get()) + timedelta(days=delta)
        done = store.completed(chosen.isoformat())
        day.set(chosen.isoformat())
        for i, var in enumerate(checks):
            var.set(i in done)

    button(line, "前一天 Previous", lambda: change(-1))
    button(line, "今天 Today", lambda: change(0))
    button(line, "后一天 Next", lambda: change(1))
    tk.Label(line, textvariable=day, bg="white").pack(side="left")
    for i, (zh, en, detail, hint) in enumerate(TASKS):
        var = tk.BooleanVar()
        checks.append(var)
        tk.Checkbutton(daily, text=zh + "   /   " + en, variable=var, bg="white", fg="#126961",
                       command=lambda n=i: store.mark(day.get(), n, checks[n].get())).pack(anchor="w", pady=(16, 3))
        tk.Label(daily, text=detail + "\n" + hint, justify="left", bg="white",
                 fg="#314c61").pack(anchor="w", padx=24)
    change(0)
    return store
