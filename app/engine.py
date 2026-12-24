"""다운로드 엔진(yt-dlp) 업데이트.

유튜브가 바뀌면 yt-dlp만 새로 받으면 되는 경우가 많다. 앱 전체를 다시 설치하지 않도록
PyPI의 공식 파일을 앱 데이터 폴더에 풀어 두고, 다음에 켤 때 앱에 든 것보다 먼저 쓴다.
"""
import hashlib
import importlib
import io
import json
import re
import shutil
import ssl
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from packaging.version import InvalidVersion, Version

from app.paths import data_dir

MODULES = ("yt_dlp", "yt_dlp_ejs")


def _root() -> Path:
    return data_dir() / "engine"


def _forget() -> None:
    for name in list(sys.modules):
        if name.split(".")[0] in MODULES:
            del sys.modules[name]
    importlib.invalidate_caches()


def installed() -> list[tuple[Version, Path]]:
    found = []
    for path in _root().glob("*"):
        try:
            found.append((Version(path.name), path))
        except InvalidVersion:
            continue  # 풀다 만 폴더
    return sorted(found, reverse=True)


def activate() -> None:
    """받아 둔 엔진이 앱에 든 것보다 새것이면 그것을 쓴다. yt_dlp를 처음 불러오기 전에 부른다."""
    from yt_dlp.version import __version__ as bundled
    for version, path in installed():
        if version <= Version(bundled):
            shutil.rmtree(path, ignore_errors=True)
            continue
        _forget()
        sys.path.insert(0, str(path))
        try:
            importlib.import_module("yt_dlp")
            return
        except Exception:  # 새 엔진이 맞지 않으면 앱에 든 것으로 돌아간다
            sys.path.remove(str(path))
            _forget()


def current_version() -> str:
    from yt_dlp.version import __version__
    return __version__


def _get(url: str) -> bytes:
    import certifi
    if not url.startswith(("https://pypi.org/", "https://files.pythonhosted.org/")):
        raise ValueError("알 수 없는 주소입니다.")
    context = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(url, timeout=30, context=context) as response:
        return response.read()


def _wheel(release: dict) -> bytes:
    file = next(f for f in release["urls"] if f["packagetype"] == "bdist_wheel")
    data = _get(file["url"])
    if hashlib.sha256(data).hexdigest() != file["digests"]["sha256"]:
        raise ValueError("받은 파일이 원본과 다릅니다.")
    return data


def update() -> str | None:
    """새 엔진을 받는다. 새 버전 이름을 돌려주고, 이미 최신이면 None을 돌려준다."""
    release = json.loads(_get("https://pypi.org/pypi/yt-dlp/json"))
    version = Version(release["info"]["version"])
    newest = max([Version(current_version()), *(v for v, _ in installed())])
    if version <= newest:
        return None
    wheels = [_wheel(release)]
    # 유튜브 해석에 쓰는 자바스크립트는 yt-dlp가 지정한 버전과 맞아야 한다
    for need in release["info"].get("requires_dist") or []:
        if match := re.match(r"yt-dlp-ejs==([\d.]+)", need):
            wheels.append(_wheel(json.loads(_get(f"https://pypi.org/pypi/yt-dlp-ejs/{match[1]}/json"))))
            break
    _root().mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix="new-", dir=_root()))
    try:
        for data in wheels:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                archive.extractall(temp)
        temp.rename(_root() / str(version))
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    return str(version)
