"""Verify trusted removable media and install a standalone WebChat tree without pip."""
import argparse
import hashlib
import io
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

from .authorizations import file_sha256

WHEEL = re.compile(r"civenthra_local-(\d+\.\d+\.\d+(?:rc\d+)?)-py3-none-any\.whl")
MAX_BYTES = 64 * 1024 * 1024


def _regular(path):
    return path.is_file() and not path.is_symlink() and path.resolve() == path.absolute()


def _manifest(path, expected=None):
    if not _regular(path) or path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("invalid checksum file")
    raw = path.read_bytes()
    if expected is not None and hashlib.sha256(raw).hexdigest() != expected.lower():
        raise ValueError("manifest digest mismatch")
    entries = {}
    for line in raw.decode("utf-8-sig").splitlines():
        match = re.fullmatch(r"([a-fA-F0-9]{64})  ([^:/\\\x00]+)", line)
        if not match or match[2] in (".", "..") or match[2] in entries:
            raise ValueError("expected unique SHA256SUMS entries with plain filenames")
        entries[match[2]] = match[1].lower()
    if not entries:
        raise ValueError("empty manifest")
    return entries


def _assets(path, expected):
    if path is None and expected is None:
        return 0
    if path is None or not expected:
        raise ValueError("supply both --assets and --assets-sha256")
    entries = _manifest(path, expected)
    for name, digest in entries.items():
        asset = path.parent / name
        if not _regular(asset) or file_sha256(asset) != digest:
            raise ValueError("material or model missing or changed")
    return len(entries)


def _package(wheel, expected):
    match = WHEEL.fullmatch(wheel.name)
    if not match or not _regular(wheel) or wheel.stat().st_size > MAX_BYTES:
        raise ValueError("expected a local Civenthra release wheel")
    raw = wheel.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected.lower():
        raise ValueError("wheel differs from trusted digest")
    files = {wheel.name: raw}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sum(member.file_size for member in archive.infolist()) > MAX_BYTES:
            raise ValueError("package exceeds size limit")
        for member in archive.infolist():
            name = member.filename
            if name.startswith(f"civenthra_local-{match[1]}.dist-info/"):
                continue
            if (not re.fullmatch(r"civenthra/(?:[A-Za-z0-9_]+/)*(?:LICENSE|[A-Za-z0-9_-]+\.(?:py|json|css|js|txt))", name)
                    or name in files):
                raise ValueError("unexpected wheel entry")
            files[name] = archive.read(member)
    if not {"civenthra/__init__.py", "civenthra/webchat.py", "civenthra/web/app.js",
            "civenthra/web/app.css"}.issubset(files):
        raise ValueError("incomplete WebChat package")
    return files


def _install(target, files):
    if target.exists() or target.is_symlink():
        raise ValueError("choose a new target for each version")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "release"
        for name, data in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(data)
            if path.read_bytes() != data:
                raise ValueError("installed data mismatch")
        stage.rename(target)


def _run(args):
    target = args.target.absolute()
    workspace = args.workspace.resolve()
    if workspace.is_relative_to(target.resolve()):
        raise ValueError("keep data outside the installation")
    wheels = list(target.glob("*.whl"))
    if len(wheels) != 1:
        raise ValueError("expected one installed wheel")
    files = _package(wheels[0], args.sha256)
    for entry in target.rglob("*"):
        if entry.is_symlink() or entry.resolve() != entry:
            raise ValueError("unexpected linked installation entry")
        if not entry.is_dir():
            name = entry.relative_to(target).as_posix()
            if name not in files or not _regular(entry) or entry.read_bytes() != files.pop(name):
                raise ValueError("installation changed")
    if files:
        raise ValueError("incomplete installation")
    command = [sys.executable, "-I", "-S", "-B", "-c",
               "import sys; sys.path.append(sys.argv.pop(1)); "
               "from civenthra.webchat import main; sys.exit(main())",
               str(target), "--workspace", str(workspace)]
    if args.no_browser:
        command.append("--no-browser")
    return subprocess.run(command).returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("verify", "install", "run"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--sha256", required=True, help="independently trusted release wheel digest")
        cmd.add_argument("--assets", type=Path, help="optional SHA256SUMS for adjacent model or material files")
        cmd.add_argument("--assets-sha256", help="independently trusted hash of the optional manifest")
        if name != "run":
            cmd.add_argument("--wheel", type=Path, required=True)
        if name != "verify":
            cmd.add_argument("--target", type=Path, required=True)
        if name == "run":
            cmd.add_argument("--workspace", type=Path, required=True)
            cmd.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    try:
        assets = _assets(args.assets, args.assets_sha256)
        if args.action == "run":
            return _run(args)
        entries = _manifest(args.wheel.with_name("SHA256SUMS"))
        if entries.get(args.wheel.name) != args.sha256.lower():
            raise ValueError("release checksum differs from trusted digest")
        files = _package(args.wheel, args.sha256)
        if args.action == "install":
            _install(args.target, files)
    except (ValueError, OSError, RuntimeError, zipfile.BadZipFile) as exc:
        parser.error(str(exc) if type(exc) is ValueError else "kit unavailable or invalid")
    print(f"OFFLINE_KIT=PASS action={args.action} wheel={args.wheel.name} assets={assets}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
