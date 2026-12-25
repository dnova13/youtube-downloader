# YouTube Downloader

유튜브 링크를 넣으면 영상(MP4)이나 음성(MP3, M4A, Opus, FLAC)으로 받는 맥·윈도우용 앱입니다.

- **영상 하나:** 기본 저장 위치에 바로 저장합니다. 이름이 같은 파일은 덮어쓰지 않고 `(2)`를 붙입니다.
- **재생목록:** 목록 이름으로 폴더를 만들고 3개씩 동시에 받습니다. 다시 받으면 이미 있는 영상은 건너뜁니다.
- **재생목록에 든 영상 링크:** 이 영상만 받을지, 목록 전체를 받을지 물어봅니다.
- **음질:** `원본 그대로`(M4A, Opus)는 변환하지 않아 음질이 떨어지지 않습니다. MP3는 320·192·128kbps 중에 고릅니다.
  유튜브 음성은 이미 압축된 것이라 FLAC으로 받아도 원본보다 좋아지지 않고 용량만 커집니다.
- **저장 위치:** 처음에는 다운로드 폴더이고, 설정에서 바꿀 수 있습니다.
- **갑자기 안 될 때:** 설정에서 `업데이트 확인`을 누르고 앱을 다시 켭니다.

로그인이 필요한 영상(비공개, 연령 제한, 회원 전용)과 생방송 중인 영상은 받을 수 없습니다.
본인 영상이나 다운로드가 허용된 영상에만 사용하세요.

## 설치

[Releases](https://github.com/dnova13/youtube-downloader/releases/latest)에서 컴퓨터에 맞는 파일을 받습니다.

- **맥(애플 실리콘, macOS 14.4 이상):** DMG를 열어 앱을 `Applications`로 옮깁니다. 서명하지 않은 앱이라 다른 맥에서는
  처음 열 때 막힐 수 있습니다. 그때는 `시스템 설정 > 개인정보 보호 및 보안`에서 `그래도 열기`를 누릅니다.
- **윈도우(64비트):** `YouTube-Downloader-버전-setup.exe`를 실행합니다. 서명하지 않아 SmartScreen 경고가 나올 수 있습니다.
- **윈도우 무설치:** `YouTube-Downloader-버전-windows-portable.zip`의 압축을 모두 풀고 `YouTube Downloader.exe`를 실행합니다.
  옆에 있는 `_internal` 폴더가 있어야 하므로 exe만 따로 옮기지 마세요.

## 개발

```bash
uv sync
uv run python -m app
uv run pytest
```

설치 파일은 해당 운영체제에서만 만들 수 있습니다. GitHub에 올리면 `.github/workflows/build.yml`이 둘 다 만듭니다.

```bash
uv run pyinstaller packaging/youtube-downloader.spec --noconfirm
packaging/make-dmg.sh                 # 맥
ISCC.exe packaging\windows.iss /DAppVersion=1.2.3   # 윈도우 (Inno Setup 6)
```

### 버전과 릴리스

`main`에 올리면 버전 번호와 릴리스가 자동으로 만들어집니다. 번호는 마지막 릴리스 뒤의 커밋 종류로 정합니다.

| 커밋 | 번호 |
|---|---|
| `fix`, `perf`, `refactor`, `build` | 0.1.0 → 0.1.1 |
| `feat` | 0.1.0 → 0.2.0 |
| `feat!`, `fix!` 등 크게 바뀐 것 | 0.1.0 → 1.0.0 |
| `docs`, `test`, `ci`, `chore`, `style` | 릴리스하지 않음 |

설정 파일과 업데이트한 엔진의 위치:
맥 `~/Library/Application Support/YouTube Downloader`, 윈도우 `%LOCALAPPDATA%\YouTube Downloader`
