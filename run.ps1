# �?Windows 上直接启动程序，不打包�?$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $python -c "import PySide6" 2>$null
if ($LASTEXITCODE -ne 0) {
  & $python -m pip install -r requirements.txt
}
$env:PYTHONPATH = "src"
& $python -m tft_app
pause