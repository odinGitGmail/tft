"""定位安装包内的数据和用户可写目录。"""

from __future__ import annotations

import sys
from pathlib import Path


def bundle_root() -> Path:
    """开发时是仓库根目录，打包后是 PyInstaller 解包目录。"""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parents[2]


def bundled_data_dir() -> Path:
    return bundle_root() / "data" / "s19"


def resource_dir() -> Path:
    return bundle_root() / "resources"


def user_dir() -> Path:
    """缓存、自录阵容和更新后的数据都放这里，避免写进安装包。"""
    if sys.platform == "win32":
        base = Path.home() / "AppData" / "Roaming"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path.home() / ".local" / "share"
    path = base / "TFTCollab"
    path.mkdir(parents=True, exist_ok=True)
    return path


def user_data_dir() -> Path:
    path = user_dir() / "data" / "s19"
    path.mkdir(parents=True, exist_ok=True)
    return path


def state_path() -> Path:
    return user_dir() / "state.json"
