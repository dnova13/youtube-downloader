# 설치용 앱 설정. 실행: uv run pyinstaller packaging/youtube-downloader.spec --noconfirm
import os
import shutil
import sys
from pathlib import Path

import deno
import imageio_ffmpeg
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent
sys.path[:0] = [str(ROOT), str(ROOT / "packaging")]
import next_version

# 자동 빌드는 새 버전을 APP_VERSION으로 알려 준다. 직접 만들 때는 마지막 태그의 버전을 쓴다
VERSION = os.environ.get("APP_VERSION") or next_version.current()
(ROOT / "app" / "_version.py").write_text(f'VERSION = "{VERSION}"\n', "utf-8")
from app.paths import APP_NAME

# 쓰는 사람이 따로 설치하지 않도록 ffmpeg과 deno를 함께 넣는다
tools = ROOT / "build" / "bin"
tools.mkdir(parents=True, exist_ok=True)
suffix = ".exe" if sys.platform == "win32" else ""
binaries = []
for name, source in (("ffmpeg", imageio_ffmpeg.get_ffmpeg_exe()), ("deno", os.fsdecode(deno.find_deno_bin()))):
    shutil.copy2(source, tools / (name + suffix))
    binaries.append((str(tools / (name + suffix)), "bin"))

datas, hidden = [], []
for package in ("yt_dlp", "yt_dlp_ejs"):
    d, b, h = collect_all(package)
    datas, binaries, hidden = datas + d, binaries + b, hidden + h

analysis = Analysis(
    [str(ROOT / "packaging" / "start.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "pytest", "PyInstaller", "imageio_ffmpeg", "deno"],
)
icon = str(ROOT / "packaging" / ("icon.icns" if sys.platform == "darwin" else "icon.ico"))
exe = EXE(PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name=APP_NAME, console=False, icon=icon)
collected = COLLECT(exe, analysis.binaries, analysis.datas, name=APP_NAME)
if sys.platform == "darwin":
    app = BUNDLE(
        collected,
        name=f"{APP_NAME}.app",
        icon=icon,
        bundle_identifier="io.github.youtube-downloader",
        version=VERSION,
        info_plist={
            "CFBundleDevelopmentRegion": "ko",
            "LSMinimumSystemVersion": "14.4",
            "NSHighResolutionCapable": True,
        },
    )
