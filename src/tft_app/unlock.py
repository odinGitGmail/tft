"""按羁绊和场上弈子判断解锁。金币、伤害、装备条件按已确认口径忽略。"""

from __future__ import annotations

import re

from tft_app.catalog import BARON_KEY, MALZAHAR_KEY, SMEECH_KEY, SONA_KEY, Catalog, Unit
from tft_app.score import activated_traits, board_traits, default_stars, nonunique_active_count

_LEVEL_RE = re.compile(r"达到(\d+)级")


def required_level(unit: Unit) -> int:
    match = _LEVEL_RE.search(unit.unlock_desc or "")
    return int(match.group(1)) if match else 1


def _stars(units: list[Unit], ten_pop: bool) -> dict[str, int]:
    return default_stars(units, ten_pop)


def _trait_units(units: list[Unit], names: tuple[str, ...]) -> list[Unit]:
    wanted = set(names)
    return [unit for unit in units if wanted.intersection(unit.traits)]


def _trait_star_sum(units: list[Unit], stars: dict[str, int], names: tuple[str, ...]) -> int:
    return sum(int(stars.get(unit.key, 1) or 1) for unit in _trait_units(units, names))


def _has_name(units: list[Unit], name: str) -> bool:
    return any(unit.name == name for unit in units)


def _trait_active(catalog: Catalog, units: list[Unit], collab_keys: set[str], stars: dict[str, int], name: str) -> bool:
    counts = board_traits(catalog, units, collab_keys, stars)
    return any(item[0] == name for item in activated_traits(catalog, counts))


def can_unlock(
    catalog: Catalog,
    unit: Unit,
    units: list[Unit],
    collab_keys: set[str],
    level: int,
    ten_pop: bool = False,
) -> bool:
    """当前这块盘、这个等级，能否解开该弈子。"""
    if not unit.needs_unlock():
        return True
    if unit.key == SONA_KEY:
        return level >= 10
    if unit.key == SMEECH_KEY:
        stars = _stars(units, ten_pop)
        return level >= 9 and nonunique_active_count(catalog, board_traits(catalog, units, collab_keys, stars)) >= 9
    if level < required_level(unit):
        return False

    stars = _stars(units, ten_pop)
    desc = unit.unlock_desc

    if unit.key == BARON_KEY or "玛尔扎哈" in desc:
        return any(item.key == MALZAHAR_KEY for item in units)
    if "K/DA" in desc and "非主流" in desc and "3个不同" in desc:
        return len(_trait_units(units, ("K/DA", "非主流"))) >= 3
    if "五杀乐队" in desc and "迅击鼓手" in desc:
        return len(_trait_units(units, ("五杀乐队", "迅击鼓手"))) >= 4
    if "摇滚恶魔" in desc and "花式射手" in desc:
        return _trait_star_sum(units, stars, ("摇滚恶魔", "花式射手")) >= 5
    if "海之歌" in desc and "主宰" in desc and "5个不同" in desc:
        return len(_trait_units(units, ("海之歌", "主宰"))) >= 5
    if "真实伤害" in desc and "舞者" in desc:
        return _trait_star_sum(units, stars, ("真实伤害", "舞者")) >= 6
    if "心之钢" in desc and "天才" in desc:
        return len(_trait_units(units, ("心之钢", "天才"))) >= 4
    if "五杀乐队" in desc and "星级总和达到9星" in desc:
        return _trait_star_sum(units, stars, ("五杀乐队",)) >= 9
    if "拉露恩" in desc or "永恩" in desc:
        return _has_name(units, "拉露恩") or _has_name(units, "永恩")
    if unit.key == "DA_AkaliKDA19" or ("K/DA" in desc and "12星" in desc):
        return board_traits(catalog, units, collab_keys, stars).get("K/DA", 0) >= 12
    if unit.key == "DA_Akali_TrueDamage19":
        return _trait_active(catalog, units, collab_keys, stars, "真实伤害")
    if "高能流行" in desc:
        return _trait_active(catalog, units, collab_keys, stars, "高能流行")
    if "海之歌" in desc:
        return bool(_trait_units(units, ("海之歌",)))
    if "霞" in desc:
        return _has_name(units, "霞")
    if "古典乐" in desc:
        return _trait_active(catalog, units, collab_keys, stars, "古典乐")
    if "吉格斯" in desc:
        return _has_name(units, "吉格斯")
    if "安妮" in desc:
        return _has_name(units, "安妮")
    if "史密奇" in desc:
        return False
    # 刷新、金币、伤害、装备、站位、连胜连败等按确认口径忽略。
    return True


def unlocked_by_boards(
    catalog: Catalog,
    unit: Unit,
    boards: list[tuple[list[Unit], int, bool]],
    collab_keys: set[str],
) -> bool:
    if not unit.needs_unlock():
        return True
    return any(can_unlock(catalog, unit, board, collab_keys, level, ten_pop) for board, level, ten_pop in boards)
