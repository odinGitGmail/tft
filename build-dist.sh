#!/bin/sh
# 在 macOS 上打包到 dist/macos，并把 data、resources 打进程序。
set -eu
cd "$(dirname "$0")"
python3 -m pip install -r requirements.txt
rm -rf build/pyinstaller dist/macos
mkdir -p dist/macos
python3 -m PyInstaller --noconfirm --windowed --name "TFT合奏" \
  --paths src \
  --distpath dist/macos \
  --workpath build/pyinstaller \
  --add-data "data:data" \
  --add-data "resources:resources" \
  src/tft_app/__main__.py
echo "已输出到 dist/macos"
