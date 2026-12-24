"""링크 확인과 다운로드. 화면 코드와 분리되어 있어 따로 테스트할 수 있다."""
import re
import shutil
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import yt_dlp
from yt_dlp.utils import DownloadCancelled, DownloadError

from app import paths

HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
ID = re.compile(r"[\w-]{11}")
MAX_NAME = 100  # 윈도우의 전체 경로 길이 제한(260자)을 넘지 않게 한다
_move_lock = threading.Lock()


class UserError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 오류."""


@dataclass(frozen=True)
class Link:
    video_id: str | None
    playlist_id: str | None


@dataclass(frozen=True)
class Item:
    video_id: str
    title: str
    folder: str = ""  # 재생목록 이름으로 만든 폴더. 영상 하나면 비어 있다
    prefix: str = ""  # 재생목록 순서. 예: "01 - "


@dataclass(frozen=True)
class Options:
    root: Path
    mode: str
    quality: str
    audio_format: str

    @property
    def extension(self) -> str:
        return "mp4" if self.mode == "video" else self.audio_format.split("-")[0]


@dataclass
class Progress:
    percent: float | None
    text: str


@dataclass
class Result:
    path: Path
    skipped: bool = False


@dataclass
class _Logger:
    """yt-dlp의 출력을 화면 대신 여기로 받는다."""
    errors: list[str] = field(default_factory=list)

    def debug(self, message): ...
    def info(self, message): ...
    def warning(self, message): ...

    def error(self, message):
        self.errors.append(message)


def parse_link(text: str) -> Link:
    text = text.strip()
    if "://" not in text:
        text = "https://" + text
    try:
        url = urlsplit(text)
        host = (url.hostname or "").lower()
    except ValueError:
        raise UserError("링크 형식이 올바르지 않습니다.") from None
    if url.scheme not in ("http", "https") or host not in HOSTS:
        raise UserError("유튜브 링크만 넣을 수 있습니다.")
    query = parse_qs(url.query)
    parts = [part for part in url.path.split("/") if part]
    video = None
    if host == "youtu.be":
        video = parts[0] if parts else None
    elif parts[:1] == ["watch"]:
        video = query.get("v", [None])[0]
    elif len(parts) >= 2 and parts[0] in ("shorts", "live", "embed"):
        video = parts[1]
    if video and not ID.fullmatch(video):
        raise UserError("영상 주소가 올바르지 않습니다. 링크를 다시 복사해 주세요.")
    playlist = query.get("list", [None])[0]
    if playlist and not re.fullmatch(r"[\w-]+", playlist):
        playlist = None
    # RD로 시작하는 목록은 유튜브가 끝없이 이어 붙이는 자동 믹스라서 영상만 받는다
    if playlist and video and playlist.startswith("RD"):
        playlist = None
    if not video and not playlist:
        raise UserError("영상이나 재생목록 링크를 넣어 주세요. 채널 주소는 지원하지 않습니다.")
    return Link(video, playlist)


def safe_name(name: str, fallback: str = "제목 없음") -> str:
    """맥과 윈도우 모두에서 쓸 수 있는 파일 이름으로 바꾼다."""
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    name = re.sub(r"[\x00-\x1f\x7f]", " ", name)
    name = re.sub(r"\s+", " ", name)[:MAX_NAME].strip(" .")
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name, re.IGNORECASE):
        name = "_" + name
    return name or fallback


def _base_options(logger: _Logger) -> dict:
    return {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": logger,
        "ffmpeg_location": paths.ffmpeg(),
        "js_runtimes": {"deno": {"path": paths.deno()}},
        "socket_timeout": 20,
        "retries": 5,
        "fragment_retries": 5,
        "color": "never",
    }


def explain(message: str) -> str:
    """yt-dlp의 영어 오류를 알아보기 쉬운 말로 바꾼다."""
    message = re.sub(r"\x1b\[[\d;]*m", "", message)
    known = (
        (r"private video", "비공개 영상입니다."),
        (r"confirm your age|age.restricted", "로그인이 필요한 연령 제한 영상입니다."),
        (r"not a bot|HTTP Error 429", "유튜브가 요청을 잠시 막았습니다. 시간을 두고 다시 시도해 주세요."),
        (r"members.only|join this channel", "채널 회원 전용 영상입니다."),
        (r"playlist does not exist|playlist.*(private|unviewable)", "재생목록이 없거나 비공개입니다."),
        (r"in your country|geo.?restrict", "이 지역에서는 볼 수 없는 영상입니다."),
        (r"premieres in|live event will begin", "아직 시작하지 않은 영상입니다."),
        (r"DRM", "보호된 영상이라 받을 수 없습니다."),
        (r"No space left|Errno 28", "저장 공간이 부족합니다."),
        (r"Permission denied|Errno 13|Operation not permitted", "저장 위치에 파일을 만들 권한이 없습니다."),
        (r"getaddrinfo|resolve|timed out|Network is unreachable|Connection", "인터넷 연결을 확인해 주세요."),
        (r"video.*(unavailable|not available|removed|terminated)", "삭제되었거나 볼 수 없는 영상입니다."),
        (r"HTTP Error 403|Requested format|nsig|signature|n challenge",
         "유튜브가 바뀌어 받지 못했을 수 있습니다. 설정에서 엔진을 업데이트해 보세요."),
    )
    for pattern, text in known:
        if re.search(pattern, message, re.IGNORECASE):
            return text
    detail = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?([\w-]{11}:\s*)?", "", message).split("; please report")[0]
    return "받지 못했습니다: " + detail.strip()[:200]


def fetch_items(link: Link, whole_playlist: bool) -> list[Item]:
    """링크에 든 영상 목록을 읽는다. 이때는 내려받지 않는다."""
    use_playlist = bool(link.playlist_id) and (whole_playlist or not link.video_id)
    url = (f"https://www.youtube.com/playlist?list={link.playlist_id}" if use_playlist
           else f"https://www.youtube.com/watch?v={link.video_id}")
    options = _base_options(_Logger()) | {"extract_flat": "in_playlist", "skip_download": True}
    if not use_playlist:
        # 제목만 필요하다. 받을 수 있는 형식인지는 내려받을 때 확인한다
        options |= {"noplaylist": True, "ignore_no_formats_error": True}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    except DownloadError as error:
        raise UserError(explain(str(error))) from error
    if not info:
        raise UserError("링크의 정보를 읽지 못했습니다.")
    if not use_playlist:
        return [Item(link.video_id, info.get("title") or link.video_id)]
    entries = [entry for entry in info.get("entries") or [] if entry and ID.fullmatch(entry.get("id") or "")]
    if not entries:
        raise UserError("재생목록에 받을 수 있는 영상이 없습니다.")
    folder = safe_name(info.get("title") or "", "재생목록")
    width = max(2, len(str(len(entries))))
    return [Item(entry["id"], entry.get("title") or entry["id"], folder, f"{number:0{width}} - ")
            for number, entry in enumerate(entries, 1)]


def format_options(options: Options) -> dict:
    if options.mode == "audio":
        codec, _, bitrate = options.audio_format.partition("-")
        return {
            "format": "ba/b",
            # 원본이 같은 형식이면 yt-dlp가 변환하지 않고 그대로 담으므로 음질이 떨어지지 않는다
            "format_sort": {"m4a": ["acodec:aac"], "opus": ["acodec:opus"]}.get(codec, []),
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": codec, "preferredquality": bitrate or "192"},
                {"key": "FFmpegMetadata"},
            ],
        }
    size = "res" if options.quality == "best" else f"res:{options.quality}"
    return {
        # 같은 화질이면 맥과 윈도우 기본 재생기에서 바로 열리는 H.264와 AAC를 고른다
        "format": "bv*+ba/b",
        "format_sort": [size, "vcodec:h264", "acodec:aac"],
        "merge_output_format": "mp4",
        "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}, {"key": "FFmpegMetadata"}],
    }


def _size(number: float) -> str:
    for unit in ("B", "KB", "MB"):
        if number < 1024:
            return f"{number:.0f}{unit}"
        number /= 1024
    return f"{number:.1f}GB"


def download(item: Item, options: Options, report: Callable[[Progress], None],
             cancelled: threading.Event) -> Result:
    """영상 하나를 받는다. 임시 폴더에서 완성한 뒤 옮기므로 받다 만 파일이 남지 않는다."""
    extension = options.extension
    target_dir = options.root / item.folder if item.folder else options.root
    name = item.prefix + safe_name(item.title)
    target = target_dir / f"{name}.{extension}"
    # 재생목록을 다시 받으면 이미 있는 영상은 건너뛰고 빠진 것만 받는다
    if item.folder and target.exists():
        return Result(target, skipped=True)

    def check():
        if cancelled.is_set():
            raise DownloadCancelled("취소")

    def on_progress(state: dict):
        check()
        info = state.get("info_dict") or {}
        kind = "음성" if info.get("vcodec") == "none" else "영상"
        if state["status"] != "downloading":
            return
        done = state.get("downloaded_bytes") or 0
        total = state.get("total_bytes") or state.get("total_bytes_estimate")
        text = f"{kind} 받는 중"
        if total:
            text += f" · {_size(done)} / {_size(total)}"
        if state.get("speed"):
            text += f" · 초당 {_size(state['speed'])}"
        report(Progress(min(100.0, done / total * 100) if total else None, text))

    def on_process(state: dict):
        check()
        if state["status"] == "started":
            report(Progress(None, "파일로 만드는 중"))

    work = None
    logger = _Logger()
    try:
        check()
        target_dir.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=".ytdl-", dir=options.root))
        report(Progress(None, "준비 중"))
        settings = _base_options(logger) | format_options(options) | {
            "outtmpl": {"default": "media.%(ext)s"},
            "paths": {"home": str(work)},
            "noplaylist": True,
            "progress_hooks": [on_progress],
            "postprocessor_hooks": [on_process],
            # 진행 중인 생방송은 끝나지 않으므로 받지 않는다
            "match_filter": lambda info, *, incomplete=False:
                "생방송" if info.get("live_status") == "is_live" else None,
        }
        with yt_dlp.YoutubeDL(settings) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/watch?v={item.video_id}", download=True)
        check()
        made = work / f"media.{extension}"
        if not made.exists():
            if info and info.get("live_status") == "is_live":
                raise UserError("생방송 중인 영상은 끝난 뒤에 받을 수 있습니다.")
            raise UserError(explain(logger.errors[-1]) if logger.errors else "파일을 만들지 못했습니다.")
        with _move_lock:
            number = 2
            while target.exists():
                target = target_dir / f"{name} ({number}).{extension}"
                number += 1
            made.rename(target)
        return Result(target)
    except DownloadError as error:
        if cancelled.is_set():
            raise DownloadCancelled("취소") from error
        raise UserError(explain(str(error))) from error
    except OSError as error:
        raise UserError(explain(str(error))) from error
    finally:
        if work:
            shutil.rmtree(work, ignore_errors=True)
