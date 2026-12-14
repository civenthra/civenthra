"""Local release-kit fixtures. No package index, media downloads or real models."""
import hashlib
import zipfile

import pytest

from civenthra import offline_kit as kit


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _release(root, version="1.9.0", extra=None):
    folder = root / ("media-" + version)
    folder.mkdir()
    wheel = folder / f"civenthra_local-{version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("civenthra/__init__.py", "")
        archive.writestr("civenthra/webchat.py",
                         "import sys\nfrom pathlib import Path\ndef main():\n"
                         "    assert sys.flags.isolated and sys.flags.no_site\n"
                         "    assert sys.argv[3] == '--no-browser'\n"
                         f"    Path(sys.argv[2]).write_text('{version}', encoding='utf8')\n")
        archive.writestr("civenthra/web/app.js", "")
        archive.writestr("civenthra/web/app.css", "")
        if extra:
            archive.writestr(extra, "")
    digest = _digest(wheel)
    (folder / "SHA256SUMS").write_text(f"{digest}  {wheel.name}\n", encoding="utf8")
    return ["--wheel", str(wheel), "--sha256", digest]


def _reject(argv):
    with pytest.raises(SystemExit) as fail:
        kit.main(argv)
    assert fail.value.code == 2


def test_switch_versions_and_guard_target(tmp_path):
    releases = []
    for version in ["1.8.0", "1.9.0"]:
        args = _release(tmp_path, version)
        target = ["--target", str(tmp_path / version)]
        assert kit.main(["verify", *args]) == 0
        assert kit.main(["install", *args, *target]) == 0
        _reject(["install", *args, *target])
        releases.append(["run", *target, *args[2:], "--workspace", str(tmp_path / "marker"), "--no-browser"])
    for index in [0, 1, 0]:
        assert kit.main(releases[index]) == 0
        assert (tmp_path / "marker").read_text() == ("1.9.0" if index else "1.8.0")
    (tmp_path / "1.8.0/civenthra/webchat.py").write_text("bad")
    _reject(releases[0])


def test_corrupt_or_untrusted_kit(tmp_path):
    args = _release(tmp_path)
    _reject(["verify", *args[:-1], "0" * 64])
    wheel, = tmp_path.glob("*/*.whl")
    manifest = wheel.with_name("SHA256SUMS")
    original = manifest.read_bytes()
    manifest.write_bytes(original * 2)
    _reject(["verify", *args])
    manifest.write_bytes(original)
    wheel.write_bytes(b"damaged")
    _reject(["verify", *args])
    _reject(["verify", *_release(tmp_path, "1.9.1", "civenthra/../unexpected.py")])


def test_material_manifest(tmp_path):
    args = ["verify", *_release(tmp_path)]
    model = tmp_path / "sample model.gguf"
    model.write_bytes(b"fixture")
    data = tmp_path / "materials.txt"
    data.write_text(f"{_digest(model)}  {model.name}\n", encoding="utf8")
    args += ["--assets", str(data), "--assets-sha256", _digest(data)]
    assert kit.main(args) == 0
    _reject(args[:-2])
    model.write_bytes(b"changed")
    _reject(args)
    data.write_text(f"{_digest(model)}  {model.name}\n", encoding="utf8")
    _reject(args)
    data.write_text(f"{_digest(model)}  ../sample model.gguf\n", encoding="utf8")
    _reject([*args[:-1], _digest(data)])


def test_low_space_never_installs_partial_tree(tmp_path, monkeypatch):
    args = _release(tmp_path)
    original = kit.Path.open

    def no_space(path, mode="r", *a, **kw):
        if mode == "xb" and path.name == "webchat.py":
            raise OSError("disk full")
        return original(path, mode, *a, **kw)

    monkeypatch.setattr(kit.Path, "open", no_space)
    target = tmp_path / "new"
    _reject(["install", *args, "--target", str(target)])
    assert not target.exists() and len(list(tmp_path.iterdir())) == 1


def test_candidate_wheel(tmp_path):
    assert kit.main(["verify", *_release(tmp_path, "2.0.0rc1")]) == 0
