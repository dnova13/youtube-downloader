#!/bin/sh
# dist의 앱을 설치용 DMG로 만든다
set -eu
cd "$(dirname "$0")/.."
stage=$(mktemp -d)
trap 'rm -rf "${stage:?}"' EXIT
cp -R "dist/YouTube Downloader.app" "$stage/"
ln -s /Applications "$stage/Applications"
hdiutil create -quiet -volname "YouTube Downloader" -srcfolder "$stage" -ov -format UDZO "dist/YouTube-Downloader-0.1.0.dmg"
echo "dist/YouTube-Downloader-0.1.0.dmg"
