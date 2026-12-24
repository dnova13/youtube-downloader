"""앱 시작점."""
import os
import sys
import traceback
from pathlib import Path


def self_test(link: str, folder: str) -> int:
    """설치용 앱에 필요한 것이 다 들어 있는지 실제 다운로드로 확인한다. 결과는 folder/result.txt에 쓴다."""
    import threading
    from app import engine, window  # noqa: F401  화면 모듈도 불러와지는지 본다
    from app.downloader import Options, download, fetch_items, parse_link
    lines, code = [f"engine {engine.current_version()}"], 0
    Path(folder).mkdir(parents=True, exist_ok=True)
    try:
        item = fetch_items(parse_link(link), False)[0]
        for mode in ("video", "audio"):
            result = download(item, Options(Path(folder), mode, "480", "mp3"), lambda p: None, threading.Event())
            lines.append(f"ok {result.path.name} {result.path.stat().st_size}")
    except Exception:
        lines.append(traceback.format_exc())
        code = 1
    (Path(folder) / "result.txt").write_text("\n".join(lines), "utf-8")
    return code


def main() -> None:
    # 창만 있는 앱에는 표준 출력이 없어서, 무언가 출력하려다 멈추지 않게 한다
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    from app import engine
    engine.activate()
    if sys.argv[1:2] == ["--self-test"]:
        sys.exit(self_test(*sys.argv[2:4]))

    from PySide6.QtWidgets import QApplication
    from app.window import Window
    app = QApplication(sys.argv)
    app.setApplicationName("YouTube Downloader")
    window = Window()
    window.show()
    code = app.exec()
    sys.stdout.flush()
    os._exit(code)  # 링크를 확인하던 작업이 남아 있어도 기다리지 않고 끝낸다


if __name__ == "__main__":
    main()
