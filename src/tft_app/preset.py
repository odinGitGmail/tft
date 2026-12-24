"""从预设终局反推 5/7/9 过渡。终局固定为给出的阵容。"""

from __future__ import annotations

from tft_app.catalog import RAKAN_KEY, SMEECH_KEY, SONA_KEY, Catalog, Unit
from tft_app.score import (
    board_traits,
    default_stars,
    nonunique_active_names,
    score_board,
    search_value,
)
from tft_app.solver import PlannedBoard, _hill_climb, _keys, _power, _strong_bonus, _strong_rank, _units_of
from tft_app.unlock import can_unlock


def transition_sizes(final_size: int) -> list[int]:
    """终局 10 人口反推 5/7/9；8 或 9 人口只反推 5/7。"""
    if final_size >= 10:
        return [5, 7, 9]
    if final_size >= 7:
        return [5, 7]
    if final_size >= 5:
        return [5]
    return []


def _final_trait_names(catalog: Catalog, final: list[Unit]) -> set[str]:
    stars = default_stars(final, False)
    counts = board_traits(catalog, final, set(), stars)
    return set(nonunique_active_names(catalog, counts))


def _board_ok(catalog: Catalog, units: list[Unit], size: int, keep: set[str]) -> bool:
    if len(units) != size or len({unit.key for unit in units}) != size:
        return False
    if any(key not in {unit.key for unit in units} for key in keep):
        return False
    if any(unit.key == SONA_KEY for unit in units) and size < 10:
        return False
    # 5 人口过渡不上 5 费。
    if size <= 5 and any(unit.price >= 5 for unit in units):
        return False
    return all(can_unlock(catalog, unit, units, set(), size, False) for unit in units)


def _objective(
    catalog: Catalog,
    units: list[Unit],
    size: int,
    final_keys: set[str],
    final_traits: set[str],
) -> float:
    stars = default_stars(units, False)
    scored = score_board(catalog, units, stars, set())
    counts = board_traits(catalog, units, set(), stars)
    active = set(nonunique_active_names(catalog, counts))
    overlap = len(active & final_traits)
    keep_final = sum(1 for unit in units if unit.key in final_keys)
    high_cost = 0
    cheap = 0
    if size <= 5:
        high_cost = sum(1 for unit in units if unit.price >= 4)
        cheap = sum(1 for unit in units if unit.price <= 3)
        outsider_penalty = 20000
        high_cost_penalty = 80000
        cheap_bonus = 40000
    elif size <= 7:
        high_cost = sum(1 for unit in units if unit.price >= 5)
        cheap = sum(1 for unit in units if unit.price <= 3)
        outsider_penalty = 90000
        high_cost_penalty = 70000
        cheap_bonus = 15000
    else:
        high_cost = 0
        cheap = 0
        outsider_penalty = 90000
        high_cost_penalty = 35000
        cheap_bonus = 0
    late = sum(1 for unit in units if unit.price >= 7)
    outsider = sum(1 for unit in units if unit.key not in final_keys)
    return (
        keep_final * 250000
        + overlap * 25000
        + cheap * cheap_bonus
        + _strong_bonus(catalog, units, 10000 if size <= 7 else 4000)
        - outsider * outsider_penalty
        - high_cost * high_cost_penalty
        - late * 40000
        + search_value(scored, units, custom=False, catalog=catalog, stars=stars, collab_keys=set())
    )


def _candidate_pool(catalog: Catalog, size: int, final: list[Unit]) -> list[Unit]:
    final_keys = {unit.key for unit in final}
    final_traits = set()
    for unit in final:
        final_traits.update(unit.traits)
    pool = []
    for unit in catalog.units.values():
        if unit.key == SONA_KEY:
            continue
        if unit.key == SMEECH_KEY and size < 9:
            continue
        if unit.key == RAKAN_KEY and size < 8:
            continue
        if unit.price >= 7 and unit.key not in final_keys:
            continue
        # 5 人口过渡一律不上 5 费，终局里的 5 费也先不上。
        if size <= 5 and unit.price >= 5:
            continue
        if (
            unit.key in final_keys
            or unit.price <= 3
            or catalog.strong_low_cost.get(unit.key)
            or final_traits.intersection(unit.traits)
            or (size >= 7 and unit.price <= 4)
            or (size >= 9 and unit.price <= 5)
        ):
            pool.append(unit)
    pool.sort(key=lambda unit: (0 if unit.key in final_keys else 1, unit.price, -_strong_rank(catalog, unit), -_power(unit), unit.key))
    return pool


def _build_transition(
    catalog: Catalog,
    size: int,
    keep: list[Unit],
    final: list[Unit],
) -> list[Unit]:
    final_keys = {unit.key for unit in final}
    final_traits = _final_trait_names(catalog, final)
    keep_keys = {unit.key for unit in keep}
    pool = _candidate_pool(catalog, size, final)
    chosen = list(keep)
    while len(chosen) < size:
        best = None
        best_value = -1e18
        for candidate in pool:
            if any(unit.key == candidate.key for unit in chosen):
                continue
            trial = chosen + [candidate]
            if any(not can_unlock(catalog, unit, trial, set(), size, False) for unit in trial):
                continue
            value = _objective(catalog, trial, size, final_keys, final_traits)
            if value > best_value:
                best = candidate
                best_value = value
        if best is None:
            break
        chosen.append(best)

    def guard(units: list[Unit]) -> bool:
        return _board_ok(catalog, units, size, keep_keys)

    def objective(units: list[Unit]) -> float:
        return _objective(catalog, units, size, final_keys, final_traits)

    if len(chosen) == size:
        climbed = _hill_climb(catalog, chosen, pool, keep_keys, set(), objective, guard)
        if guard(climbed):
            chosen = climbed
    return chosen


def plan_preset(catalog: Catalog, final_keys: list[str]) -> list[PlannedBoard]:
    """左侧终局固定；右侧按人口反推过渡，并尽量让低人口牌留到下一档。"""
    final = _units_of(catalog, final_keys)
    boards = [
        PlannedBoard(kind="final", title=f"{len(final)} 人口终局", unit_keys=_keys(final), note=""),
    ]
    keep: list[Unit] = []
    for size in transition_sizes(len(final)):
        chosen = _build_transition(catalog, size, keep, final)
        boards.append(PlannedBoard(kind=f"pop{size}", title=f"{size} 人口过渡", unit_keys=_keys(chosen), note=""))
        keep = chosen
    return boards
