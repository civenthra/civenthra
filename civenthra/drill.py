"""Synthetic offline exercise and private study data recovery commands."""
import argparse
import json
import sqlite3
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, airgap, conversation, life, memory, models, progress, recovery, studio


def require(condition, task):
    if not condition:
        raise RuntimeError(task)


def exercise(root, model=None, port=8080):
    """Use a fresh disposable workspace. Never read the user's library."""
    with airgap.guard():
        require(airgap.verify(), "network guard")
        rows = conversation.retrieve(None, "排队", 0)
        require(rows and "队尾" in rows[0][1], "retrieval")
        source = root / "sample"
        demo = dict(item=0, section=1)
        course = progress.request(source, dict(demo, op="open"))
        auth = dict(demo, fingerprint=course["fingerprint"], version=0)
        result = progress.request(source, dict(auth, op="answer", confirmed=True,
                                               index=0, answer="最后"))
        require(result["correct"], "classroom")
        auth["version"] = result["version"]
        cuts = studio.request(source, dict(auth, op="preview"))["segments"]
        studio.request(source, dict(auth, op="export", segments=cuts, confirmed=True,
                                    mp4=False, avatar=False, narration=False, h3=False))
        package, = (source / "lessons").iterdir()
        require((package / "index.html").is_file() and
                (package / "captions.srt").read_text("utf8").count("-->") == 6, "media")
        item = dict(leftType="书籍", left="观察笔记", relation="举例", rightType="概念",
                    right="社会规范", label=rows[0][0], quote=rows[0][1])
        saved = memory.Store(source).request(dict(op="save", item=item, confirmed=True))
        snapshot, target = root / "backup", root / "restored"
        day = "2026-12-14"
        notes = life.request(source, dict(op="log", confirmed=True, note="合成演练记录"))
        for unit in ("张", "包"):
            life.request(source, dict(op="count", name="纸", unit=unit, amount=2, minimum=1, confirmed=True))
        life.request(source, dict(op="mark", day=day, index=0, done=True, confirmed=True))
        manifest = recovery.backup(source, snapshot, include_life=True)
        require(recovery.verify(snapshot) == manifest, "snapshot digest")
        start = time.monotonic()
        require(recovery.restore(snapshot, target) == manifest, "restore digest")
        elapsed = round((time.monotonic() - start) * 1000, 2)
        require(memory.Store(target).request(dict(op="rebuild")) == saved, "graph restore")
        require(progress.request(target, dict(demo, op="open"))["completed"] == [0], "progress restore")
        def records(tab):
            return life.request(target, dict(op="list", tab=tab, day=day))

        require(records("journal") == notes, "journal restore")
        require({s["unit"] for s in records("stock")["supplies"]} == {"张", "包"}, "inventory restore")
        require(records("tasks")["tasks"][0]["done"], "checklist restore")
        if model:
            prompt = models.prepare(models.LOCAL, model, port, "用一句话说明排队的意义。")
            require(models.generate(prompt).strip(), "local model")
        return dict(guard="process-only", retrieval="demo", classroom="pass", captions=len(cuts),
                    recovery="pass", life="pass", restore_ms=elapsed, model="local-response" if model else "not-tested",
                    physical_isolation="unverified", cloud="disabled")


def run(hours, report, model=None, port=8080):
    start = time.monotonic()
    previous = start
    count = 0

    def record(status, **data):
        entry = dict(version=__version__, utc=datetime.now(timezone.utc).isoformat(),
                     status=status, cycles=count, elapsed_s=round(time.monotonic()-start, 2), **data)
        print(json.dumps(entry), file=report, flush=True)

    record("started", requested_hours=hours)
    try:
        while True:
            now = time.monotonic()
            require(now - previous <= 420, "sampling gap")
            previous = now
            with tempfile.TemporaryDirectory() as tmp:
                # Windows TEMP can use an 8.3 alias. Canonicalize only our fresh sandbox.
                result = exercise(Path(tmp).resolve(strict=True), model, port)
            count += 1
            record("sample", **result)
            remaining = hours * 3600 - (time.monotonic() - start)
            if remaining <= 0:
                break
            time.sleep(min(300, remaining))
    except (Exception, KeyboardInterrupt) as exc:
        record("interrupted" if isinstance(exc, KeyboardInterrupt) else "failed",
               error=type(exc).__name__)
        raise
    record("completed", scope="synthetic-process-only", physical_isolation="unverified")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    check = commands.add_parser("check")
    check.add_argument("--hours", type=int, choices=range(73), metavar="0-72", default=0)
    check.add_argument("--report", type=Path, help="new JSONL file")
    check.add_argument("--model", help="optional trusted local model ID for a synthetic prompt")
    check.add_argument("--port", type=int, default=8080)
    for action in ("backup", "verify", "restore"):
        cmd = commands.add_parser(action)
        cmd.add_argument("source", type=Path)
        if action == "backup":
            options = cmd.add_mutually_exclusive_group()
            options.add_argument("--include-life", action="store_true", help="include private journal, stock and tasks")
            options.add_argument("--desktop-folder", type=Path, help="import legacy desktop records into the snapshot")
        if action != "verify":
            cmd.add_argument("destination", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "check":
            if args.hours and not args.report:
                parser.error("long runs require --report")
            if args.report:
                with args.report.open("x", encoding="utf8") as out:
                    run(args.hours, out, args.model, args.port)
            else:
                run(0, None, args.model, args.port)
        else:
            if args.action == "backup":
                recovery.backup(args.source, args.destination, include_life=args.include_life,
                                desktop=args.desktop_folder)
            elif args.action == "verify":
                recovery.verify(args.source)
            else:
                recovery.restore(args.source, args.destination)
            print(json.dumps(dict(action=args.action, status="completed")))
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        parser.exit(1, f"{args.action} failed ({type(exc).__name__}). Check source, space and permissions.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
