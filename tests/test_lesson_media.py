import json
import wave

import pytest

from civenthra import lesson_media as media
from civenthra.authorizations import AuthorizationError, file_sha256


def mp4_sample():
    return b"".join(b"\0\0\0\x0c" + kind + b"data" for kind in (b"ftyp", b"moov", b"mdat"))


@pytest.fixture
def approved(tmp_path, monkeypatch):
    avatar = tmp_path / "private.mp4"
    avatar.write_bytes(mp4_sample())
    audio = tmp_path / "private.wav"
    with wave.open(str(audio), "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", "NONE"))
        wav.writeframes(b"\0\0" * 8000)
    auth = tmp_path / "private.json"
    monkeypatch.setattr(media.C, "AUTHORIZATION_FILE", auth)
    monkeypatch.setattr(media.C, "DEPLOYMENT_TERRITORY", "CN")
    records = {}
    for component, path in (("lesson-avatar", avatar), ("lesson-narration", audio)):
        records[component] = {
            "component": component, "authorization_id": "test", "status": "approved",
            "subject_id": "test", "reviewer_id": "test", "evidence_ref": "test",
            "scopes": ["local-educational-playback"], "territories": ["CN"],
            "constraints": ["identity-consent", "no-redistribution"],
            "reviewed_on": "2020-01-01", "expires_on": "2099-01-01",
            "license": {"name": "test", "version": "1", "sha256": "a" * 64,
                        "source_uri": "https://example.invalid/test"},
            "input_sha256": file_sha256(path),
        }
    auth.write_text(json.dumps({"schema": 1, "records": records}), encoding="utf-8")
    return avatar, audio


def test_local_playback(tmp_path, approved):
    avatar, audio = approved
    lesson = {}
    media.prepare(lesson, tmp_path, avatar=avatar, narration=audio)
    assert lesson == {"avatar": "avatar.mp4", "narration": "narration.wav"}
    assert (tmp_path / lesson["avatar"]).read_bytes() == avatar.read_bytes()
    assert (tmp_path / lesson["narration"]).read_bytes() == audio.read_bytes()


def test_reject_changed_or_unapproved_media(tmp_path, approved, monkeypatch):
    avatar, audio = approved
    avatar.write_bytes(b"changed")
    with pytest.raises(AuthorizationError, match="hash"):
        media.prepare({}, tmp_path, avatar=avatar)
    monkeypatch.setattr(media.C, "AUTHORIZATION_FILE", tmp_path / "missing.json")
    with pytest.raises(AuthorizationError, match="missing"):
        media.prepare({}, tmp_path, narration=audio)
    assert not (tmp_path / "avatar.mp4").exists()
    assert not (tmp_path / "narration.wav").exists()


def test_bad_containers(tmp_path):
    path = tmp_path / "bad"
    path.write_bytes(mp4_sample()[:-1])
    with pytest.raises(ValueError, match="MP4"):
        media._check_mp4(path)
    with pytest.raises(ValueError, match="WAV"):
        media._check_wav(path)


def test_h3_opt_in(tmp_path, monkeypatch):
    requests = []

    def generate(request):
        request.validate()
        requests.append(request)
        path = tmp_path / f"{request.name}.mp4"
        path.write_bytes(mp4_sample())
        return path

    monkeypatch.setattr(media.scene_backend, "generate_h3", generate)
    lesson = {"segments": [{"scene": "sky"}, {"scene": "sea"}]}
    media.prepare(lesson, tmp_path)
    assert not requests
    media.prepare(lesson, tmp_path, h3=True)
    assert [r.prompt for r in requests] == ["sky", "sea"]
    assert [s["video"] for s in lesson["segments"]] == ["scene-01.mp4", "scene-02.mp4"]
    assert (tmp_path / "scene-02.mp4").read_bytes() == mp4_sample()
