"""Synthetic role tasks. No live services or private libraries."""
import json

import pytest

from civenthra import models, roles


def start(**changes):
    return dict({"question": "排队", "source": "demo", "roles": list(roles.DUTIES),
                 "budget": 4, "model": "local", "port": 8080}, **changes)


def step(result, confirmed=True):
    return {"ticket": result["ticket"], "confirmed": confirmed}


def reply(text="分析", quote="排队", conflict=False):
    answer = json.dumps(dict(text=text, quote=quote, conflict=conflict))
    return iter((answer[:8], answer[8:]))


def test_material_scope_and_sequential_handoffs(tmp_path, monkeypatch):
    rows = [("第一章", "排队摘录"), ("第二章", "不能外发的其他材料")]
    monkeypatch.setattr(roles.conversation, "retrieve", lambda folder, question, offset: rows)
    calls = []

    def stream(request):
        assert request.provider == models.LOCAL and request.port == 8080
        assert len(request.messages) == 2 and rows[1][1] not in request.preview()
        payload = json.loads(request.messages[-1][1])
        assert payload["excerpt"] == rows[0][1]
        calls.append([r["role"] for r in payload["prior"]])
        return reply(str(len(calls)))

    session = roles.Session(tmp_path)
    result = session.request(start(source="library", roles=list(reversed(roles.DUTIES))), stream)
    assert result["sources"] == [list(rows[0])] and not calls
    for role, prior in zip(roles.DUTIES, [[], [], ["research", "translate"], ["check"]]):
        assert result["next"] == role and result["handoff"] == prior
        result = session.request(step(result), stream)
        assert calls[-1] == prior
    assert result["status"] == "done" and result["used"] == 4 and "ticket" not in result
    assert [r["role"] for r in result["results"]] == list(roles.DUTIES)


@pytest.mark.parametrize("role", roles.DUTIES)
def test_single_role(tmp_path, role):
    session = roles.Session(tmp_path)
    first = session.request(start(roles=[role], budget=1), None)
    result = session.request(step(first), lambda _: reply())
    assert result["status"] == "done" and result["results"][0]["role"] == role


def test_retry_only_failed_role_and_count_failed_calls(tmp_path):
    def failure(request):
        raise OSError("sensitive")

    session = roles.Session(tmp_path)
    first = session.request(start(budget=3), None)
    ready = session.request(step(first), lambda _: reply())
    retry = session.request(step(ready), failure)
    assert retry["status"] == "retry" and retry["next"] == "translate"
    assert retry["used"] == 2 and retry["results"] == ready["results"] and "sensitive" not in str(retry)
    end = session.request(step(retry), lambda _: reply())
    assert end["status"] == "exhausted" and "ticket" not in end
    assert [r["role"] for r in end["results"]] == ["research", "translate"]
    single = session.request(start(budget=1), None)
    assert session.request(step(single), lambda _: iter(["broken"]))["status"] == "exhausted"


@pytest.mark.parametrize("quote,conflict", [("不存在的引文", False), ("排队", True), ("", False)])
def test_citation_conflict_stops(tmp_path, quote, conflict):
    session = roles.Session(tmp_path)
    result = session.request(start(), None)
    end = session.request(step(result), lambda _: reply(quote=quote, conflict=conflict))
    assert end["status"] == "conflict" and not end["results"] and "ticket" not in end


def test_replay_cancel_expiration_and_revalidation(tmp_path, monkeypatch):
    session = roles.Session(tmp_path)
    first = session.request(start(), None)
    with pytest.raises(ValueError):
        roles.Session(tmp_path).request(step(first), None)
    with pytest.raises(ValueError):
        session.request(dict(step(first), port=9999), None)
    with pytest.raises(ValueError):
        session.request(step(first, 1), None)
    assert session.request(step(first, False), None)["status"] == "cancelled"
    with pytest.raises(ValueError):
        session.request(step(first), None)
    second = session.request(start(), None)
    third = session.request(start(), None)
    monkeypatch.setattr(roles.conversation, "retrieve", lambda *args: [("changed", "changed")])
    with pytest.raises(ValueError, match="已变化"):
        session.request(step(second), None)
    monkeypatch.setattr(roles.time, "monotonic", lambda: float("inf"))
    with pytest.raises(ValueError, match="过期"):
        session.request(step(third), None)


@pytest.mark.parametrize("changes", [dict(roles=[]), dict(roles=["teach", "teach"]),
                                     dict(roles=["tool"]), dict(budget=True), dict(budget=5),
                                     dict(port=0), dict(source="journal"), dict(history=[])])
def test_reject_extra_authority(tmp_path, changes):
    with pytest.raises(ValueError):
        roles.Session(tmp_path).request(start(**changes), None)


def test_explicit_conflict_without_a_quote_still_stops(tmp_path):
    session = roles.Session(tmp_path)
    first = session.request(start(), None)
    result = session.request(step(first), lambda _: iter(['{"conflict":true}']))
    assert result["status"] == "conflict" and "ticket" not in result


def test_english_role_requires_approval_and_verbatim_quote(tmp_path):
    session = roles.Session(tmp_path)
    calls = []

    def stream(request):
        calls.append(request.messages[0][1])
        return reply("Order", "A queue")

    body = start(locale="en", question="Why queue?", roles=["research"])
    first = session.request(body, stream)
    assert not calls and "A queue" in first["sources"][0][1]
    done = session.request(step(first), stream)
    assert done["status"] == "done" and "Quote:" in done["results"][0]["text"]
    assert len(calls) == 1 and "Reply in English" in calls[0]
    with pytest.raises(ValueError):
        session.request(step(first), stream)
    with pytest.raises(ValueError):
        session.request(dict(body, locale="fr"), stream)
