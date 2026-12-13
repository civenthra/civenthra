import json

from civenthra import conversation as chat
from civenthra.workspace import Records


def test_followup_and_isolation():
    initial = "排队为什么是一种社会规范？"
    follow = "给我另一个例子"
    assert chat.topic(follow, initial) == initial
    assert chat.topic(follow, "") == follow
    assert chat.retrieve(None, follow, 0) == ()
    assert chat.retrieve(None, initial, 0)[0][1] != chat.retrieve(None, initial, 1)[0][1]
    assert "诊所" in chat.retrieve(None, initial, 1)[0][1]
    assert chat.topic("月球轨道", initial) == "月球轨道"


def test_saved_questions(tmp_path):
    history = chat.History(Records(tmp_path))
    history.save("one", "A", ["排队", "还有呢"])
    history.save("two", "B", ["moon"])
    history.save("two", "C", ["moon"])
    history = chat.History(Records(tmp_path))
    assert not history.list("B")
    assert json.loads(history.list("A")[0][2]) == ["排队", "还有呢"]
    history.archive("one", True)
    assert len(history.list()) == 1 and history.list("", True)[0][0] == "one"
    history.archive("one", False)
    history.delete("one")
    assert [r[0] for r in history.list()] == ["two"]


def test_source_and_rotation(monkeypatch, tmp_path):
    def hits(path, query):
        assert path == tmp_path and query == "paper"
        return [dict(item=4, title="Notes", heading="Paper", section=i, quote=str(i)) for i in (1, 2)]
    monkeypatch.setattr(chat.assistant, "books", hits)
    label, quote = chat.retrieve(tmp_path, "paper", 1)[0]
    assert "#4" in label and "§ 2" in label and quote == "2"
