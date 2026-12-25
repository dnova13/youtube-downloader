"""GitHub에 새 버전의 앱이 올라왔는지 확인한다."""
import json
import ssl
import urllib.request

import certifi
from packaging.version import Version

from app.paths import VERSION

API = "https://api.github.com/repos/dnova13/youtube-downloader/releases/latest"
PAGE = "https://github.com/dnova13/youtube-downloader/releases/latest"


def newer_version() -> str | None:
    """지금보다 새 버전이 있으면 그 번호. 개발 중이거나 확인하지 못하면 None."""
    if VERSION == "0.0.0":
        return None
    try:
        context = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(API, timeout=10, context=context) as response:
            latest = json.load(response)["tag_name"].removeprefix("v")
        return latest if Version(latest) > Version(VERSION) else None
    except Exception:  # 알림일 뿐이므로 인터넷이 안 되어도 앱은 그대로 쓸 수 있어야 한다
        return None
