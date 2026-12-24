import json
import threading
from pathlib import Path

import pytest

from app import downloader, engine
from app.downloader import Item, Link, Options, UserError, download, fetch_items, parse_link, safe_name
from app.settings import Settings

VIDEO = "jNQXAC9IVRw"


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("YTDL_DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data"


@pytest.mark.parametrize("text, expected", [
    (f"https://www.youtube.com/watch?v={VIDEO}", Link(VIDEO, None)),
    (f"  youtu.be/{VIDEO}?si=abc&t=3 ", Link(VIDEO, None)),
    (f"https://youtube.com/shorts/{VIDEO}", Link(VIDEO, None)),
    (f"https://m.youtube.com/live/{VIDEO}?feature=share", Link(VIDEO, None)),
    (f"https://www.youtube.com/watch?v={VIDEO}&list=PL123&index=2", Link(VIDEO, "PL123")),
    ("https://www.youtube.com/playlist?list=PL123", Link(None, "PL123")),
    (f"https://www.youtube.com/watch?v={VIDEO}&list=RD{VIDEO}", Link(VIDEO, None)),
])
def test_link(text, expected):
    assert parse_link(text) == expected


@pytest.mark.parametrize("text", [
    "", "안녕", "https://example.com/watch?v=" + VIDEO, "https://youtube.com.evil.com/watch?v=" + VIDEO,
    "https://www.youtube.com/@channel", "https://www.youtube.com/watch?v=short", "file:///etc/passwd", "http://[",
])
def test_bad_link(text):
    with pytest.raises(UserError):
        parse_link(text)


@pytest.mark.parametrize("name, expected", [
    ("a/b\\c:d?", "a_b_c_d_"), ("끝에 점...", "끝에 점"), ("..", "제목 없음"), ("CON", "_CON"),
    ("nul.txt", "_nul.txt"), ("줄\n바꿈", "줄 바꿈"), ("가" * 300, "가" * 100),
])
def test_safe_name(name, expected):
    assert safe_name(name) == expected


def test_settings_roundtrip_and_broken_file(data):
    assert Settings.load() == Settings()
    Settings("/어딘가", "audio", "720", "m4a").save()
    assert Settings.load() == Settings("/어딘가", "audio", "720", "m4a")
    (data / "settings.json").write_text(json.dumps({"mode": "x", "quality": ["1080"], "download_dir": 3}))
    assert Settings.load() == Settings()
    (data / "settings.json").write_text("{")
    assert Settings.load() == Settings()
    assert Settings().folder.name


class FakeYdl:
    """인터넷 없이 yt-dlp를 흉내 낸다."""
    info: dict = {}
    error = None

    def __init__(self, options):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def extract_info(self, url, download):
        if download:
            for hook in self.options["progress_hooks"]:
                hook({"status": "downloading", "downloaded_bytes": 5, "total_bytes": 10, "info_dict": {}})
            if self.error:
                raise downloader.DownloadError(self.error)
            extension = self.options.get("merge_output_format") or "mp3"
            (Path(self.options["paths"]["home"]) / f"media.{extension}").write_text("x")
        return self.info


@pytest.fixture
def fake(monkeypatch):
    class Local(FakeYdl):
        pass
    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", Local)
    return Local


def test_playlist_items(fake):
    fake.info = {"title": "내 목록: 1/2", "entries": [{"id": VIDEO, "title": "하나"}, None, {"id": "x" * 11}]}
    assert fetch_items(Link(None, "PL1"), False) == [
        Item(VIDEO, "하나", "내 목록_ 1_2", "01 - "), Item("x" * 11, "x" * 11, "내 목록_ 1_2", "02 - ")]


def run(item, root, mode="video", event=None, report=lambda p: None):
    return download(item, Options(root, mode, "1080", "mp3"), report, event or threading.Event())


def test_playlist_goes_to_named_folder_and_skips_existing(fake, tmp_path):
    item = Item(VIDEO, "하나", "목록", "01 - ")
    root = tmp_path / "out"
    result = run(item, root)
    assert result.path == root / "목록" / "01 - 하나.mp4" and result.path.exists()
    assert run(item, root).skipped
    assert run(item, root, "audio").path.name == "01 - 하나.mp3"
    assert [p.name for p in root.iterdir()] == ["목록"]


@pytest.mark.parametrize("choice, codec, bitrate, extension", [
    ("mp3-320", "mp3", "320", "mp3"), ("mp3", "mp3", "192", "mp3"), ("opus", "opus", "192", "opus"),
])
def test_audio_quality(choice, codec, bitrate, extension):
    options = Options(Path(), "audio", "1080", choice)
    first = downloader.format_options(options)["postprocessors"][0]
    assert (first["preferredcodec"], first["preferredquality"], options.extension) == (codec, bitrate, extension)


def test_same_title_is_not_overwritten(fake, tmp_path):
    root = tmp_path / "out"
    assert run(Item(VIDEO, "하나"), root).path.name == "하나.mp4"
    assert run(Item(VIDEO, "하나"), root).path.name == "하나 (2).mp4"


def test_cancel_and_failure_leave_nothing(fake, tmp_path):
    root, event = tmp_path / "out", threading.Event()

    def cancel_midway(progress):
        if progress.percent:
            event.set()

    with pytest.raises(downloader.DownloadCancelled):
        run(Item(VIDEO, "하나"), root, event=event, report=cancel_midway)
    fake.error = "ERROR: [youtube] abc: Private video. Sign in"
    with pytest.raises(UserError, match="비공개"):
        run(Item(VIDEO, "하나"), root)
    assert list(root.iterdir()) == []


def test_unwritable_folder(fake, tmp_path):
    (tmp_path / "file").write_text("")
    with pytest.raises(UserError):
        run(Item(VIDEO, "하나"), tmp_path / "file")


def test_engine_falls_back_when_broken(data):
    broken = data / "engine" / "2999.1.1" / "yt_dlp"
    broken.mkdir(parents=True)
    (broken / "__init__.py").write_text("raise RuntimeError")
    old = data / "engine" / "2000.1.1"
    old.mkdir()
    before = engine.current_version()
    engine.activate()
    assert engine.current_version() == before
    assert not old.exists()
