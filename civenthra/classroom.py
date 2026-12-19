"""Offline close reading and exact, chapter-local evidence for the web classroom."""
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from . import lesson
from .collect import CollectionError


def _chapter(workspace, item, section):
    if (type(item) is not int or not 0 <= item < 2**63 or type(section) is not int
            or not 1 <= section < 2**63 or (item == 0 and section not in (1, 2))):
        raise ValueError("请核对书号和章节。")
    try:
        if item:
            path = workspace / "catalog.sqlite3"
            if path.is_symlink() or not path.is_file():
                raise ValueError
            source, body = lesson.original(SimpleNamespace(workspace=workspace, item=item, section=section))
            title = source["title"][:160]
        else:
            demo, body = lesson.demo()
            title, source = demo["subject"], demo["source"]
            if section == 2:
                title = demo["subject_en"]
                body = "\n".join(part["en"] for part in demo["segments"])
                source = dict(source, sha256=hashlib.sha256(body.encode()).hexdigest())
        lesson.check(title + "\n" + body)
        if not body.strip() or "\x00" in body:
            raise ValueError
        key = json.dumps([item, section, title, source["sha256"], body], ensure_ascii=False)
        return title, body, hashlib.sha256(key.encode()).hexdigest()
    except (OSError, sqlite3.Error, CollectionError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("章节不可用，请检查书号、原文索引、入库许可和内容范围。") from None


def _exercise(body, quote, answer):
    offset = body.find(quote)
    if offset < 0 or not answer or answer not in quote or "＿＿" in quote:
        raise ValueError("缺少可核对的原文依据。")
    return dict(prompt=quote.replace(answer, "＿＿", 1), answer=answer, quote=quote, offset=offset)


def _practice(body):
    # Prefer a whole short phrase or word, with at least some visible context.
    examples = []
    for match in re.finditer(r"[^。！？.!?\n]{1,180}[。！？.!?]?", body):
        quote = match[0].strip()
        if "＿＿" in quote:
            continue
        words = re.findall(r"[\u3400-\u9fff]+|[^\W\d_]+", quote)
        choices = []
        for word in words:
            if re.fullmatch(r"[\u3400-\u9fff]{6,}", word):
                word = word[-3:]
            if 2 <= len(word) <= 32 and len(quote) - len(word) >= 3:
                choices.append(word)
        if not choices:
            continue
        answer = max(choices, key=len)
        if not any(answer == row["answer"] for row in examples):
            examples.append(_exercise(body, quote, answer))
        if len(examples) == 3:
            break
    if not examples:
        raise ValueError("本节缺少可核对的练习片段，请换一个章节。")
    return examples


def build(workspace: Path, item: int, section: int) -> dict:
    title, body, fingerprint = _chapter(workspace, item, section)
    course = dict(title=title, label=f"#{item} · {title} § {section}" if item else "原创示例 · 排队观察笔记 § 1",
                  fingerprint=fingerprint)
    if not item:
        lines = body.splitlines()
        if section == 2:
            return dict(course, label="Original example · Queue observations § 2",
                        goal="Explain how a social norm keeps a queue in order even without a visible line.",
                        outline=["Watch a newcomer", "Identify the shared expectation", "Compare a bus stop and a clinic"],
                        explanation="A newcomer joins the back because people expect earlier arrivals to board first. "
                                    "A reminder reinforces that expectation. At a clinic, numbered tickets let "
                                    "people keep their place while sitting down.",
                        question="How could you tell whether someone skipped a turn at the clinic?",
                        review="Compare the two queues today. Tomorrow, observe who keeps a queue in order. "
                               "Try the exercises again next week.",
                        exercises=[_exercise(body, lines[i], word)
                                   for i, word in ((1, "back"), (2, "social norm"), (4, "numbered tickets"))])
        return dict(course, goal="解释社会规范如何维持等候次序，举出一个没有实体队伍的例子。",
                    outline=["观察新来者", "理解共同期待", "比较车站与诊所"],
                    explanation="新来的人站到最后，是因为大家都期待先到者先上车。有人插队时，旁人的提醒会维护这种共同期待。在诊所，取号代替了站队，先后次序依然存在。",
                    question="诊所里没有人排成一列，我们怎么判断是否有人插队？",
                    review="今天复述车站和诊所的共同点。明天观察一次等候，记录谁在维护次序。一周后重做填空。",
                    exercises=[_exercise(body, lines[i], word)
                               for i, word in ((1, "最后"), (2, "社会规范"), (4, "取号"))])
    exercises = _practice(body)
    focus = exercises[0]["answer"]
    excerpts = "\n".join(f"「{e['quote']}」" for e in exercises)
    return dict(course, goal=f"结合第 {section} 节上下文解释「{focus}」，并指出原文依据。",
                outline=[f"定位「{focus}」", "对照原句复述", "填空并核对出处"],
                explanation=f"先读下面的原句，留意「{focus}」前后的限定词。\n{excerpts}\n用自己的话复述，保留原句的条件和范围。",
                question=f"如果省略「{focus}」，原句会失去什么信息？",
                review=f"今天核对填空，明天默写包含「{focus}」的原句，一周后不看提示复述本节。",
                exercises=exercises)


def followup(workspace: Path, item: int, section: int, fingerprint: str, query: str) -> dict:
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 100 or "\x00" in query:
        raise ValueError("请输入 1 至 100 个字符的原文关键词。")
    _, body, current = _chapter(workspace, item, section)
    if current != fingerprint:
        raise ValueError("章节已变化，请重新打开课程。")
    try:
        query.encode("utf-8")
        lesson.check(query)
    except ValueError:
        raise ValueError("请更换检索词。") from None
    match = re.search(re.escape(query.strip()), body, re.IGNORECASE)
    if not match:
        raise ValueError("本节找不到该关键词，请换用原文中的词。")
    start = max(0, match.start() - 64)
    return dict(quote=body[start:match.end() + 96], offset=start)
