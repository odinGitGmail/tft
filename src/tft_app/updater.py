"""从官网拉取弈子资料，写到用户数据目录。合奏 40 套和阵容码对照不改。"""

from __future__ import annotations

import json
import shutil
import urllib.request
from pathlib import Path

from tft_app.paths import bundled_data_dir, user_data_dir

VERSION_URL = "https://game.gtimg.cn/images/lol/tfth5lib/v1/versionconfig.json"


def _fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "TFTCollab/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def _fetch_json(url: str):
    return json.loads(_fetch(url))


def _split_stats(text: str) -> list[float] | None:
    parts = [part.strip() for part in str(text or "").split("/") if part.strip() != ""]
    if len(parts) < 3:
        return None
    values = [float(part) for part in parts[:3]]
    if all(value == 0 for value in values):
        return None
    return values


def _season_config() -> dict:
    payload = _fetch_json(VERSION_URL)
    for item in payload:
        if item.get("idSeason") == "s19":
            return item
    raise RuntimeError("官网版本配置里没有 S19")


def _source_units() -> dict:
    override = user_data_dir() / "units.json"
    path = override if override.exists() else bundled_data_dir() / "units.json"
    return json.loads(path.read_text(encoding="utf-8"))


def update_from_official() -> str:
    """返回给界面显示的版本说明。失败时抛出异常。"""
    season = _season_config()
    chess = _fetch_json(season["urlChessData"])
    # 羁绊和装备一并拉取，用来确认官网这一版资料可以访问。
    _fetch_json(season["urlRaceData"])
    _fetch_json(season["urlJobData"])
    _fetch_json(season["urlEquipData"])

    by_key = {}
    for raw in chess.get("data") or []:
        key = raw.get("hero_EN_name") or raw.get("name")
        if key:
            by_key[str(key)] = raw

    payload = _source_units()
    updated = 0
    kept_health = 0
    for unit in payload.get("units") or []:
        official = by_key.get(unit.get("key"))
        if not official:
            continue
        unit["price"] = int(official.get("price") or unit.get("price") or 0)
        if official.get("armor") not in (None, ""):
            unit["armor"] = float(official["armor"])
        if official.get("spellBlock") not in (None, ""):
            unit["magic_resist"] = float(official["spellBlock"])
        if official.get("attackSpeed") not in (None, ""):
            unit["attack_speed"] = float(official["attackSpeed"])
        attack = _split_stats(official.get("attackData"))
        if attack:
            unit["attack_by_star"] = attack
        health = _split_stats(official.get("lifeData"))
        if health:
            unit["health_by_star"] = health
        else:
            kept_health += 1
        updated += 1

    meta = payload.setdefault("meta", {})
    meta["official_version"] = f"Ver {chess.get('version') or season.get('arrVersionLimit', ['?'])[0]}"
    meta["official_time"] = chess.get("time") or ""
    meta["source_page"] = "https://lol.qq.com/tft/#/index"
    meta["database_update_time"] = chess.get("time") or meta.get("database_update_time")

    target = user_data_dir()
    # 羁绊和合奏名单继续用安装包里的本地文件；这里只覆盖弈子数值。
    for name in ("traits.json", "items.json"):
        source = bundled_data_dir() / name
        dest = target / name
        if source.exists() and not dest.exists():
            shutil.copy2(source, dest)
    (target / "units.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    version = meta["official_version"]
    when = meta["official_time"]
    return f"已更新 {updated} 个弈子，{version} {when}。{kept_health} 个弈子官网生命为空，保留了原来的生命。"
