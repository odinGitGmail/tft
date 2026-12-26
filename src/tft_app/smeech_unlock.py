"""按网站史密奇解锁搜索，找出能激活至少 9 个非专属羁绊的卡组。"""

from __future__ import annotations

from dataclasses import dataclass

from tft_app.catalog import KDA_TRAIT, SMEECH_KEY, Catalog, Unit
from tft_app.score import activated_traits, board_traits, default_stars, nonunique_active_count, score_board

MAX_SIZE = 9
MAX_RESULTS = 40
BEAM_WIDTH = 72
MAX_COST = 3
TRAIT_TARGET = 9


@dataclass
class UnlockLineup:
    unit_keys: list[str]
    active_traits: int
    gold: int
    score: float
    kda: bool


def unlock_pool(catalog: Catalog) -> list[Unit]:
    """默认可补位弈子：1 到 3 费，不含史密奇。"""
    units = [
        unit
        for unit in catalog.units.values()
        if unit.key != SMEECH_KEY and 1 <= unit.price <= MAX_COST and unit.traits
    ]
    return sorted(units, key=lambda unit: (unit.price, unit.name, unit.key))


def required_blocked_reason(catalog: Catalog, required_keys: list[str]) -> str:
    if len(required_keys) > MAX_SIZE:
        return "已选弈子超过 9 人。"
    for key in required_keys:
        unit = catalog.units.get(key)
        if unit is None:
            return "已选弈子不在当前数据里。"
        if unit.key == SMEECH_KEY or unit.price > MAX_COST:
            return "已选弈子含 4 费及以上，当前默认排除这些费用。"
    return ""


def _collab_keys(catalog: Catalog) -> set[str]:
    keys: set[str] = set()
    for group in catalog.groups:
        keys.update(group.keys)
    return keys


def _score(catalog: Catalog, units: list[Unit], collab_keys: set[str]) -> tuple[int, float, int]:
    stars = default_stars(units, False)
    counts = board_traits(catalog, units, collab_keys, stars)
    active = nonunique_active_count(catalog, counts)
    progress = 0.0
    for name, count in counts.items():
        info = catalog.traits.get(name)
        if info is None or info.unique:
            continue
        need = max(1, info.min_count)
        if count < need:
            progress += count / need
    gold = sum(unit.price for unit in units)
    return active, progress, gold


def find_unlock_lineups(catalog: Catalog, required_keys: list[str] | None = None) -> list[UnlockLineup]:
    """必选已点选弈子，再按网站同样的束搜索补齐解锁卡组。"""
    required_keys = list(required_keys or [])
    if required_blocked_reason(catalog, required_keys):
        return []
    pool = unlock_pool(catalog)
    by_key = {unit.key: unit for unit in pool}
    required_units = [by_key[key] for key in required_keys if key in by_key]
    if len(required_units) != len(required_keys):
        return []
    collab_keys = _collab_keys(catalog)
    available = [unit for unit in pool if unit.key not in set(required_keys)]

    def pack(units: list[Unit]) -> tuple[list[Unit], int, float, int]:
        active, progress, gold = _score(catalog, units, collab_keys)
        ordered = sorted(units, key=lambda unit: unit.key)
        return ordered, active, progress, gold

    start_units, start_active, start_progress, start_gold = pack(required_units)
    candidates = [(start_units, start_active, start_progress, start_gold)]
    matches: list[tuple[list[Unit], int, float, int]] = []
    for size in range(len(required_units), MAX_SIZE + 1):
        if not candidates:
            break
        matches.extend(row for row in candidates if row[1] >= TRAIT_TARGET)
        if size == MAX_SIZE:
            break
        nxt: dict[tuple[str, ...], tuple[list[Unit], int, float, int]] = {}
        for units, _active, _progress, _gold in candidates:
            used = {unit.key for unit in units}
            for unit in available:
                if unit.key in used:
                    continue
                packed = pack(units + [unit])
                key = tuple(item.key for item in packed[0])
                if key not in nxt:
                    nxt[key] = packed
        candidates = sorted(nxt.values(), key=lambda row: (-row[1], -row[2], row[3]))[:BEAM_WIDTH]
    ranked: list[UnlockLineup] = []
    seen: set[tuple[str, ...]] = set()
    for units, active, _progress, gold in matches:
        keys = tuple(unit.key for unit in units)
        if keys in seen:
            continue
        seen.add(keys)
        stars = default_stars(units, False)
        scored = score_board(catalog, units, stars, collab_keys)
        counts = board_traits(catalog, units, collab_keys, stars)
        kda = any(name == KDA_TRAIT for name, _style in activated_traits(catalog, counts))
        ranked.append(
            UnlockLineup(
                unit_keys=list(keys),
                active_traits=active,
                gold=gold,
                score=scored.total,
                kda=kda,
            )
        )
    # 综合分按界面整数比较；同分时 KDA 靠后，再按人数和金币稳定排序。
    ranked.sort(key=lambda item: (-round(item.score), item.kda, len(item.unit_keys), item.gold))
    return ranked[:MAX_RESULTS]
