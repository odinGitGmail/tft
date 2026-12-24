# 云顶 S19 阵容

<p>
  <img alt="版本" src="https://img.shields.io/badge/版本-1.0-blue">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white">
  <img alt="界面" src="https://img.shields.io/badge/界面-PySide6-41CD52?logo=qt&logoColor=white">
  <img alt="平台" src="https://img.shields.io/badge/平台-Windows-0078D6?logo=windows&logoColor=white">
</p>

云顶之弈 S19 的桌面阵容工具。用来查看预设阵容、按本局合奏弈子出推荐，并从官网更新弈子资料。

## 功能

- **阵容 → 预设阵容**：查看预设阵容、终局和反推过渡。
- **阵容 → 合奏**：按局内合奏羁绊点选弈子，至少 3 个后给出推荐。
- **帮助 → 更新**：从官网拉取弈子资料。更新结果写到用户目录，不改仓库里的合奏名单和预设阵容。

程序版本写在 `src/tft_app/__init__.py` 的 `APP_VERSION`，当前是 `1.0`。窗口标题显示为「云顶 S19 阵容 1.0」。

## 环境

- Windows
- [uv](https://docs.astral.sh/uv/) 管理的 Python 3.13
- 依赖见 `requirements.txt`：`PySide6-Essentials`、`pyinstaller`

## 启动

在仓库根目录双击：

```text
run.bat
```

`run.bat` 会调用 `run.ps1`。脚本使用项目里的 `.venv`。虚拟环境里还没有 `PySide6` 时，才会安装依赖。

也可以在 PowerShell 里手动启动：

```powershell
uv venv --python 3.13
uv pip install -r requirements.txt
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m tft_app
```

## 数据

赛季资料在 `data/s19/`：

| 文件 | 用途 |
| --- | --- |
| `units.json` | 弈子 |
| `traits.json` | 羁绊 |
| `items.json` | 装备 |
| `collab_groups.json` | 合奏 40 套 |
| `preset_lineups.json` | 预设阵容 |
| `strong_low_cost.json` | 低费强势标记 |

自录阵容、推荐缓存和官网更新后的资料不在仓库里，写到：

```text
%APPDATA%\TFTCollab
```

## 打包

在 Windows 上执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\build-dist.ps1
```

输出目录是 `dist/win`。打包会把 `data` 和 `resources` 打进程序。

## 目录

```text
src/tft_app/    程序代码
data/s19/       赛季资料
resources/      图片等资源
tests/          不启动界面的核心检查
run.bat         Windows 双击启动
run.ps1         启动脚本
build-dist.ps1  打包脚本
```
