"""커밋을 보고 다음 버전을 정한다. 버전 번호는 git 태그에만 있고 파일에는 적지 않는다.

feat는 가운데 번호, fix처럼 앱이 바뀌는 커밋은 끝 번호, `feat!:`나 BREAKING CHANGE는 앞 번호를 올린다.
문서나 테스트만 바뀌었으면 릴리스하지 않는다.

    python packaging/next_version.py        # GitHub Actions용 출력
    python packaging/next_version.py notes  # 릴리스 설명에 넣을 바뀐 점
"""
import re
import subprocess
import sys

COMMIT = re.compile(r"(\w+)(?:\([^)]*\))?(!)?:\s*(.+)")
NO_RELEASE = {"docs", "test", "ci", "chore", "style"}


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, check=True, encoding="utf-8").stdout.strip()


def last_tag() -> str | None:
    try:
        return _git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*")
    except subprocess.CalledProcessError:
        return None


def commits() -> list[str]:
    tag = last_tag()
    log = _git("log", "--no-merges", "--reverse", "--format=%B%x00", *([f"{tag}..HEAD"] if tag else []))
    return [message.strip() for message in log.split("\0") if message.strip()]


def bump(version: str, messages: list[str]) -> str | None:
    """다음 버전. 릴리스할 변경이 없으면 None."""
    level = 0
    for message in messages:
        match = COMMIT.match(message)
        kind, breaking = (match[1], match[2]) if match else ("", None)
        if breaking or "BREAKING CHANGE:" in message:
            level = 3
        elif kind == "feat":
            level = max(level, 2)
        elif kind not in NO_RELEASE:
            level = max(level, 1)
    major, minor, patch = map(int, version.split("."))
    return {0: None, 1: f"{major}.{minor}.{patch + 1}", 2: f"{major}.{minor + 1}.0", 3: f"{major + 1}.0.0"}[level]


def notes(messages: list[str]) -> str:
    lines = []
    for message in messages:
        match = COMMIT.match(message)
        if not match or match[1] not in NO_RELEASE:
            lines.append("- " + (match[3] if match else message.splitlines()[0]))
    return "## 바뀐 점\n\n" + "\n".join(lines) + "\n"


def current() -> str:
    return (last_tag() or "v0.0.0")[1:]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["notes"]:
        print(notes(commits()))
    else:
        new = bump(current(), commits())
        print(f"version={new or current()}\nrelease={'true' if new else 'false'}")
