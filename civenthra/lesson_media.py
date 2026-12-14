"""Optional local media for a reviewed lesson in a fresh staging directory."""
from __future__ import annotations

from pathlib import Path
import shutil
from uuid import uuid4
import wave

from . import config as C
from . import scene_backend
from .authorizations import AuthorizationError, file_sha256, require_authorization


def _check_mp4(path: Path) -> None:
    """Check container boundaries, without claiming codec compatibility."""
    size = path.stat().st_size
    required = {b"ftyp", b"moov", b"mdat"}
    with path.open("rb") as stream:
        while stream.tell() < size:
            start = stream.tell()
            header = stream.read(8)
            length = int.from_bytes(header[:4], "big")
            if length == 1:
                length = int.from_bytes(stream.read(8), "big")
            elif length == 0:
                length = size - start
            end = start + length
            if len(header) != 8 or end < stream.tell() or end > size:
                raise ValueError("Invalid MP4 box size")
            if end > stream.tell():
                required.discard(header[4:])
            stream.seek(end)
    if required:
        raise ValueError("Incomplete MP4 container")


def _check_wav(path: Path) -> None:
    try:
        with wave.open(str(path), "rb") as audio:
            frames = audio.getnframes()
            if not frames or not audio.getframerate() or audio.getnchannels() not in (1, 2):
                raise ValueError("Expected nonempty mono or stereo PCM WAV")
            audio.setpos(frames - 1)
            if len(audio.readframes(1)) != audio.getnchannels() * audio.getsampwidth():
                raise ValueError("Truncated WAV audio")
    except (wave.Error, EOFError) as exc:
        raise ValueError("Invalid PCM WAV") from exc


def _copy(source: Path, destination: Path) -> None:
    with source.open("rb") as src, destination.open("xb") as dst:
        shutil.copyfileobj(src, dst)


def _approval(role, path):
    return require_authorization(
        f"lesson-{role}", "local-educational-playback", C.DEPLOYMENT_TERRITORY,
        path=C.AUTHORIZATION_FILE, artifact=path,
        required_constraints=("identity-consent", "no-redistribution"),
    )


def revalidate(data: dict, folder: Path) -> None:
    """Reread permissions for staged files after potentially long rendering."""
    for role, filename in (("avatar", "avatar.mp4"), ("narration", "narration.wav")):
        if role in data:
            path = folder / filename
            if data[role] != filename or path.is_symlink():
                raise ValueError("Unexpected lesson attachment")
            _approval(role, path)
    segments = data.get("segments", [])
    if any("video" in part for part in segments):
        require_authorization(
            "minimax-h3", "local-educational-scene-generation", C.DEPLOYMENT_TERRITORY,
            path=C.AUTHORIZATION_FILE,
            required_constraints=("territory-reviewed", "no-redistribution"),
        )
        for i, part in enumerate(segments, 1):
            filename = f"scene-{i:02}.mp4"
            path = folder / filename
            if part.get("video") != filename or path.is_symlink():
                raise ValueError("Unexpected scene attachment")
            _check_mp4(path)


def prepare(lesson: dict, folder: Path, *, h3=False, avatar=None, narration=None) -> None:
    """Attach local basenames only. The caller validates review and stages publication."""
    media = {}
    for role, source, suffix in (("avatar", avatar, ".mp4"), ("narration", narration, ".wav")):
        if source is None:
            continue
        path = Path(source)
        if path.suffix.lower() != suffix or not path.is_file():
            raise ValueError(f"Expected a local {suffix} file for {role}")
        approval = _approval(role, path)
        destination = folder / (role + suffix)
        _copy(path, destination)
        if file_sha256(destination) != approval["input_sha256"]:
            raise AuthorizationError("Media changed during copy")
        if role == "avatar":
            _check_mp4(destination)
        else:
            _check_wav(destination)
        media[role] = destination.name

    if h3:
        job = uuid4().hex
        videos = []
        for index, segment in enumerate(lesson["segments"], 1):
            request = scene_backend.SceneRequest(segment["scene"], f"lesson-{job}-{index:02d}")
            video = scene_backend.generate_h3(request)
            destination = folder / f"scene-{index:02d}.mp4"
            _copy(video, destination)
            _check_mp4(destination)
            videos.append(destination.name)
        for segment, video_name in zip(lesson["segments"], videos):
            segment["video"] = video_name
    lesson.update(media)
