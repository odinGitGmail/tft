# 在 Windows 上打包到 dist/win，并把 data、resources 打进程序。
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $python -c "import PySide6, PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
  & $python -m pip install -r requirements.txt
}
if (Test-Path "build\pyinstaller") { Remove-Item -Recurse -Force "build\pyinstaller" }
if (Test-Path "dist\win") { Remove-Item -Recurse -Force "dist\win" }
New-Item -ItemType Directory -Force -Path "dist\win" | Out-Null
& $python -m PyInstaller --noconfirm --windowed --name "TFT合奏" `
  --paths src `
  --distpath dist\win `
  --workpath build\pyinstaller `
  --add-data "data;data" `
  --add-data "resources;resources" `
  src\tft_app\__main__.py
Write-Host "已输出到 dist\win"
