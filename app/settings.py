"""사용자 설정. 파일이 없거나 깨졌으면 기본값을 쓴다."""
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from app.paths import data_dir

MODES = ("video", "audio")
VIDEO_QUALITIES = ("best", "1080", "720", "480")
AUDIO_FORMATS = ("mp3", "m4a")


def default_download_dir() -> str:
    """운영체제가 정한 다운로드 폴더. 윈도우에서 위치를 옮긴 경우도 따른다."""
    from PySide6.QtCore import QStandardPaths
    found = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    return str(Path(found) if found else Path.home() / "Downloads")


@dataclass
class Settings:
    download_dir: str = ""  # 비어 있으면 다운로드 폴더
    mode: str = "video"
    quality: str = "1080"
    audio_format: str = "mp3"

    @property
    def folder(self) -> Path:
        return Path(self.download_dir or default_download_dir())

    @classmethod
    def load(cls) -> "Settings":
        try:
            raw = json.loads((data_dir() / "settings.json").read_text("utf-8"))
        except (OSError, ValueError):
            return cls()
        settings = cls()
        if not isinstance(raw, dict):
            return settings
        if isinstance(raw.get("download_dir"), str):
            settings.download_dir = raw["download_dir"]
        for key, allowed in (("mode", MODES), ("quality", VIDEO_QUALITIES), ("audio_format", AUDIO_FORMATS)):
            if raw.get(key) in allowed:
                setattr(settings, key, raw[key])
        return settings

    def save(self) -> None:
        path = data_dir() / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), "utf-8")
        temp.replace(path)
