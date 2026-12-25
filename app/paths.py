"""앱이 쓰는 폴더와 함께 넣은 실행 파일의 위치."""
import os
import sys
from pathlib import Path

APP_NAME = "YouTube Downloader"
try:
    from app._version import VERSION  # 앱을 만들 때 git 태그로 정해진다
except ImportError:
    VERSION = "0.0.0"  # 개발 중


def data_dir() -> Path:
    """설정과 업데이트한 엔진을 두는 폴더."""
    if override := os.environ.get("YTDL_DATA_DIR"):
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / APP_NAME
    return Path.home() / "Library/Application Support" / APP_NAME


def _bundled(name: str) -> str | None:
    if not getattr(sys, "frozen", False):
        return None
    return str(Path(sys._MEIPASS) / "bin" / (name + (".exe" if sys.platform == "win32" else "")))


def ffmpeg() -> str:
    if path := _bundled("ffmpeg"):
        return path
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def deno() -> str:
    if path := _bundled("deno"):
        return path
    import deno as package
    return os.fsdecode(package.find_deno_bin())
