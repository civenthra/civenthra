"""Build private one-minute classroom packages with no implicit media inputs."""
import shutil
import threading
from uuid import uuid4

from . import lesson, progress

BASE = {"op", "item", "section", "fingerprint", "version"}
OPTIONS = {"mp4", "h3", "avatar", "narration"}
LOCK = threading.Lock()


def _course(workspace, body):
    course = progress.request(workspace, dict(op="open", item=body["item"], section=body["section"]))
    if (type(body["version"]) is not int or body["version"] != course["version"]
            or body["fingerprint"] != course["fingerprint"]):
        raise ValueError("课程已变化，请重新打开章节。")
    return course


def _preview(course, demo, english=False):
    if demo:
        data, _ = lesson.demo()
        return [dict(zh=p["zh"], scene=p["scene"], quote=p["en" if english else "quote"])
                for p in data["segments"]]
    exercises = course["exercises"]
    rows = []
    for i, (field, scene) in enumerate((
        ("goal", "展示章节标题与学习目标"), ("explanation", "突出第一段原文"),
        ("question", "展示思考问题"), ("explanation", "并排对照关键词与上下文"),
        ("explanation", "回顾练习中的原句"), ("review", "整理复习要点"),
    )):
        quote = exercises[min(max(i-2, 0), len(exercises)-1)]["quote"]
        text = quote if field == "explanation" else course[field]
        text = " ".join(text.split())
        rows.append(dict(quote=quote, scene=scene, zh=text if len(text) <= 42 else text[:41] + "…"))
    return rows


def request(workspace, body):
    export = body.get("op") == "export"
    if not export and (body.get("op") != "preview" or set(body) != BASE):
        raise ValueError("请先预览课件。")
    if export and (set(body) != BASE | OPTIONS | {"segments", "confirmed"}
                   or body["confirmed"] is not True or any(type(body[k]) is not bool for k in OPTIONS)):
        raise ValueError("请核对导出选项并确认。")
    course = _course(workspace, body)
    english = body["item"] == 0 and body["section"] == 2
    rows = _preview(course, not body["item"], english)
    available = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    if not export:
        return dict(title=course["title"], segments=rows, mp4=available)
    if body["mp4"] and not available:
        raise ValueError("请安装 FFmpeg 和 ffprobe，或取消 MP4 后导出图文课。")
    parts = body["segments"]
    if not isinstance(parts, list) or len(parts) != 6:
        raise ValueError("课件需要六段。")
    segments = []
    for part, original in zip(parts, rows):
        if (not isinstance(part, dict) or set(part) != set(original)
                or part["quote"] != original["quote"]):
            raise ValueError("出处已变化，请重新预览。")
        try:
            lesson.line(part["zh"], 42)
            lesson.line(part["scene"], 300)
        except ValueError:
            raise ValueError("请检查六段讲稿及场景的长度、换行和内容。") from None
        segments.append(dict(part, en=original["quote"] if english else ""))
    data = dict(subject=course["title"], subject_en="", segments=segments,
                source=dict(title=course["title"], section=body["section"], item=body["item"],
                            fingerprint=course["fingerprint"], label=course["label"]))
    if not LOCK.acquire(blocking=False):
        raise ValueError("已有课件正在导出，请稍后再试。")
    try:
        dest = workspace.absolute() / "lessons" / uuid4().hex
        if dest.parent.resolve() != dest.parent:
            raise ValueError("请使用非链接的课件目录。")
        options = {"h3": body["h3"]}
        for key, ext in (("avatar", ".mp4"), ("narration", ".wav")):
            if body[key]:
                path = workspace.absolute() / ".private" / (key + ext)
                if path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1:
                    raise ValueError("请检查本机预录素材及授权。")
                options[key] = path
        try:
            lesson.publish(data, dest, body["mp4"], options, lambda: _course(workspace, body))
        except Exception:
            raise ValueError("未导出。请检查章节、素材授权、H3 与编码环境，或关闭可选媒体后重试。") from None
        extra = "、lesson.mp4" if body["mp4"] else ""
        return {"summary": f"已导出到工作区 lessons/{dest.name}/，打开 index.html 查看。含 captions.srt、lesson.json{extra}。"}
    finally:
        LOCK.release()
