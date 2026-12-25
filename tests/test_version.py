import sys
from pathlib import Path

import pytest

from app import release

sys.path.append(str(Path(__file__).parent.parent / "packaging"))
import next_version  # noqa: E402


@pytest.mark.parametrize("messages, expected", [
    ([], None),
    (["docs: 설명", "ci(release): 배포", "test: 추가"], None),
    (["fix(core): 오류"], "0.1.4"),
    (["build(windows): 무설치판", "docs: 설명"], "0.1.4"),
    (["형식 없는 커밋"], "0.1.4"),
    (["feat(audio): 음질", "fix: 오류"], "0.2.0"),
    (["feat!: 새 설정"], "1.0.0"),
    (["fix: 저장\n\nBREAKING CHANGE: 설정 형식"], "1.0.0"),
])
def test_bump(messages, expected):
    assert next_version.bump("0.1.3", messages) == expected


def test_notes_leave_out_internal_changes():
    assert next_version.notes(["feat(ui): 버튼 추가\n\n본문", "ci: 배포"]) == "## 바뀐 점\n\n- 버튼 추가\n"


@pytest.mark.parametrize("current, expected", [("0.1.0", "0.10.0"), ("0.10.0", None), ("0.0.0", None)])
def test_newer_version(monkeypatch, current, expected):
    import io
    monkeypatch.setattr(release, "VERSION", current)
    monkeypatch.setattr(release.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b'{"tag_name": "v0.10.0"}'))
    assert release.newer_version() == expected


def test_newer_version_without_internet(monkeypatch):
    def fail(*args, **kwargs):
        raise OSError
    monkeypatch.setattr(release, "VERSION", "0.1.0")
    monkeypatch.setattr(release.urllib.request, "urlopen", fail)
    assert release.newer_version() is None
