; 윈도우 설치 파일 설정 (Inno Setup). 관리자 권한 없이 사용자 폴더에 설치한다
; 버전은 ISCC.exe /DAppVersion=1.2.3 으로 받는다
[Setup]
AppId={{B1D7A0C4-52E3-4F0B-8A6D-94C2E71F3A58}
AppName=YouTube Downloader
AppVersion={#AppVersion}
DefaultDirName={autopf}\YouTube Downloader
DefaultGroupName=YouTube Downloader
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=YouTube-Downloader-{#AppVersion}-setup
SetupIconFile=icon.ico
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\YouTube Downloader.exe

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Files]
Source: "..\dist\YouTube Downloader\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\YouTube Downloader"; Filename: "{app}\YouTube Downloader.exe"
Name: "{autodesktop}\YouTube Downloader"; Filename: "{app}\YouTube Downloader.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "바탕 화면에 바로 가기 만들기"

[Run]
Filename: "{app}\YouTube Downloader.exe"; Description: "YouTube Downloader 실행"; Flags: nowait postinstall skipifsilent
