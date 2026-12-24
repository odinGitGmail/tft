"""按选定合奏组计算 7 人口过渡、9 人口解锁史密奇和两套 10 人口终局。"""

from __future__ import annotations

from dataclasses import dataclass

from tft_app.catalog import AMP_TRAITS, ONE_UNIT_TRAITS, RAKAN_KEY, SMEECH_KEY, SONA_KEY, TRY_TRAITS, Catalog, CollabGroup, Unit
from tft_app.score import (
    activated_traits,
    amp_trait_weight,
    board_traits,
    default_stars,
    nonunique_active_count,
    score_board,
    search_value,
    tank_trait_count,
    ten_pop_search_value,
    unit_dps,
    unit_effective_health,
    USEFUL_FIVE_TRAITS,
)
from tft_app.unlock import can_unlock, unlocked_by_boards


@dataclass
class PlannedBoard:
    kind: str
    title: str
    unit_keys: list[str]
    note: str


def _power(unit: Unit) -> float:
    return unit_dps(unit, 1) + unit_effective_health(unit, 1) / 80.0


def _strong_rank(catalog: Catalog, unit: Unit) -> int:
    return int(catalog.strong_low_cost.get(unit.key, 0))


def _strong_bonus(catalog: Catalog, units: list[Unit], weight: float) -> float:
    return sum(_strong_rank(catalog, unit) * weight for unit in units)


def _ordered(units: list[Unit], key) -> list[Unit]:
    return sorted(units, key=key)


def _keys(units: list[Unit]) -> list[str]:
    return [unit.key for unit in units]


def _units_of(catalog: Catalog, keys: list[str]) -> list[Unit]:
    return [catalog.units[key] for key in keys if key in catalog.units]


def _hill_climb(
    catalog: Catalog,
    chosen: list[Unit],
    pool: list[Unit],
    locked: set[str],
    collab_keys: set[str],
    objective,
    guard,
) -> list[Unit]:
    current = list(chosen)
    for _pass in range(5):
        improved = False
        for index, old in enumerate(list(current)):
            if old.key in locked:
                continue
            best = current
            best_value = objective(current)
            for candidate in pool:
                if any(unit.key == candidate.key for unit in current):
                    continue
                trial = list(current)
                trial[index] = candidate
                if not guard(trial):
                    continue
                value = objective(trial)
                if value > best_value + 1e-6:
                    best = trial
                    best_value = value
            if best is not current:
                current = best
                improved = True
        if not improved:
            break
    return current


def _collab_count(units: list[Unit], collab_keys: set[str]) -> int:
    return sum(1 for unit in units if unit.key in collab_keys)


def _transition_pool(catalog: Catalog) -> list[Unit]:
    """7 人口过渡不上 4 费、5 费和 7 费。"""
    return [
        unit
        for unit in catalog.units.values()
        if unit.key not in {SONA_KEY, SMEECH_KEY, RAKAN_KEY} and unit.price <= 3
    ]


def _unlock_pool(catalog: Catalog, max_price: int) -> list[Unit]:
    """9 人口解锁盘不上史密奇、娑娜和 7 费。"""
    return [
        unit
        for unit in catalog.units.values()
        if unit.key not in {SONA_KEY, SMEECH_KEY} and unit.price <= max_price
    ]


def _counts(catalog: Catalog, units: list[Unit], collab_keys: set[str], ten_pop: bool = False):
    from tft_app.score import board_traits

    return board_traits(catalog, units, collab_keys, default_stars(units, ten_pop))


def _one_unit_trait_count(catalog: Catalog, units: list[Unit], collab_keys: set[str]) -> int:
    """心之钢、R&B 一人激活也计入解锁史密奇的羁绊数。"""
    counts = _counts(catalog, units, collab_keys)
    total = 0
    for name in ONE_UNIT_TRAITS:
        need = catalog.traits[name].min_count if name in catalog.traits else 1
        if counts.get(name, 0) >= need:
            total += 1
    return total


def _nine_objective(
    catalog: Catalog,
    units: list[Unit],
    collab_keys: set[str],
    board7: list[Unit],
    keep_weight: float,
    keep_late: int = 0,
) -> float:
    stars = default_stars(units, False)
    scored = score_board(catalog, units, stars, collab_keys)
    trait_count = nonunique_active_count(catalog, _counts(catalog, units, collab_keys))
    four_cost = sum(1 for unit in units if unit.price == 4)
    five_cost = sum(1 for unit in units if unit.price >= 5)
    keep = sum(1 for unit in units if any(unit.key == old.key for old in board7))
    locked = sum(1 for unit in units if unit.needs_unlock())
    cheap = _one_unit_trait_count(catalog, units, collab_keys)
    return (
        trait_count * 1000000
        + cheap * 12000
        + keep * keep_weight
        + keep_late * 4000
        - four_cost * 30000
        - five_cost * 50000
        - locked * 20000
        + _strong_bonus(catalog, units, 8000)
        + search_value(scored, units, custom=False, catalog=catalog, stars=stars, collab_keys=collab_keys)
    )


def _transition_ok(catalog: Catalog, units: list[Unit], collab_keys: set[str]) -> bool:
    """7 人口若上了解锁弈子，这块 7 人口盘自己要能解开。"""
    return all(
        (not unit.needs_unlock()) or can_unlock(catalog, unit, units, collab_keys, 7, False)
        for unit in units
    )


def _nine_ok(
    catalog: Catalog,
    units: list[Unit],
    collab_keys: set[str],
    board7: list[Unit],
) -> bool:
    if len(units) != 9 or any(unit.key in {SONA_KEY, SMEECH_KEY} for unit in units):
        return False
    prior = [(board7, 7, False), (units, 9, False)]
    return all(unlocked_by_boards(catalog, unit, prior, collab_keys) for unit in units)


def _ten_ok(
    catalog: Catalog,
    units: list[Unit],
    collab_keys: set[str],
    board7: list[Unit],
    board9: list[Unit],
) -> bool:
    keys = {unit.key for unit in units}
    if len(units) != 10 or SONA_KEY not in keys or SMEECH_KEY not in keys:
        return False
    prior = [(board7, 7, False), (board9, 9, False)]
    for unit in units:
        if unit.key in {SONA_KEY, SMEECH_KEY}:
            continue
        if not unlocked_by_boards(catalog, unit, prior, collab_keys):
            return False
    return True


def _build_transition(catalog: Catalog, group: CollabGroup, collab_keys: set[str]) -> PlannedBoard:
    size = 7
    collab_units = _ordered(
        [catalog.units[key] for key in group.keys if key in catalog.units and catalog.units[key].price <= 3],
        key=lambda unit: (unit.needs_unlock(), -_strong_rank(catalog, unit), -_power(unit), unit.key),
    )
    pool = _ordered(
        _transition_pool(catalog),
        key=lambda unit: (unit.needs_unlock(), -_strong_rank(catalog, unit), -_power(unit), unit.key),
    )
    chosen = collab_units[: min(3, len(collab_units), size)]
    for unit in pool:
        if len(chosen) >= size:
            break
        if any(have.key == unit.key for have in chosen):
            continue
        chosen.append(unit)

    def guard(units: list[Unit]) -> bool:
        return (
            len(units) == size
            and _collab_count(units, collab_keys) >= min(3, len(collab_units))
            and _transition_ok(catalog, units, collab_keys)
        )

    def objective(units: list[Unit]) -> float:
        stars = default_stars(units, False)
        scored = score_board(catalog, units, stars, collab_keys)
        locked = sum(1 for unit in units if unit.needs_unlock())
        return (
            search_value(scored, units, custom=False, catalog=catalog, stars=stars, collab_keys=collab_keys)
            - locked * 25000
            + _strong_bonus(catalog, units, 40000)
        )

    chosen = _hill_climb(catalog, chosen, pool, set(), collab_keys, objective, guard)
    if not guard(chosen):
        # 初始填充可能带上暂时解不开的牌，再按可上场池重填一次。
        safe_pool = [unit for unit in pool if not unit.needs_unlock()]
        chosen = collab_units[: min(3, len(collab_units), size)]
        for unit in safe_pool:
            if len(chosen) >= size:
                break
            if any(have.key == unit.key for have in chosen):
                continue
            chosen.append(unit)
        chosen = _hill_climb(catalog, chosen, pool, set(), collab_keys, objective, guard)
    return PlannedBoard(
        kind="transition",
        title="7 人口过渡",
        unit_keys=_keys(chosen),
        note="",
    )


def _fill_nine_scratch(
    catalog: Catalog,
    collab_keys: set[str],
    board7: list[Unit],
    pool: list[Unit],
) -> list[Unit]:
    """7 人口衍生凑不满 9 羁绊时，重新搜索 9 人口解锁盘。"""
    chosen: list[Unit] = []
    ordered = _ordered(
        pool,
        key=lambda unit: (unit.needs_unlock(), unit.price > 3, unit.price > 4, -_strong_rank(catalog, unit), -_power(unit), unit.key),
    )
    while len(chosen) < 9:
        best_unit = None
        best_rank = None
        for candidate in ordered:
            if any(unit.key == candidate.key for unit in chosen):
                continue
            trial = chosen + [candidate]
            trait_count = nonunique_active_count(catalog, _counts(catalog, trial, collab_keys))
            cheap = _one_unit_trait_count(catalog, trial, collab_keys)
            keep = sum(1 for unit in trial if any(unit.key == old.key for old in board7))
            rank = (trait_count, cheap, keep, _strong_rank(catalog, candidate), 0 if candidate.price <= 3 else -1, 0 if candidate.price <= 4 else -1, _power(candidate), candidate.key)
            if best_rank is None or rank > best_rank:
                best_rank = rank
                best_unit = candidate
        if best_unit is None:
            break
        chosen.append(best_unit)

    def guard(units: list[Unit]) -> bool:
        return _nine_ok(catalog, units, collab_keys, board7)

    def objective(units: list[Unit]) -> float:
        return _nine_objective(catalog, units, collab_keys, board7, 5000)

    climbed = _hill_climb(catalog, chosen, ordered, set(), collab_keys, objective, guard)
    if guard(climbed):
        chosen = climbed
    else:
        chosen = _two_swap(catalog, climbed if len(climbed) == 9 else chosen, ordered, guard, objective)
    if len(chosen) == 9 and nonunique_active_count(catalog, _counts(catalog, chosen, collab_keys)) < 9:
        chosen = _repair_nine_traits(catalog, chosen, ordered, collab_keys, board7)
    return chosen


def _two_swap(catalog: Catalog, chosen: list[Unit], pool: list[Unit], guard, objective) -> list[Unit]:
    """单换不够时，再试同时换两个人。"""
    if len(chosen) != 9:
        return chosen
    best = list(chosen)
    best_value = objective(best) if guard(best) else -1e18
    for i in range(9):
        for j in range(i + 1, 9):
            for a in pool:
                if any(unit.key == a.key for unit in best):
                    continue
                for b in pool:
                    if a.key == b.key or any(unit.key == b.key for unit in best):
                        continue
                    trial = list(best)
                    trial[i] = a
                    trial[j] = b
                    if not guard(trial):
                        continue
                    value = objective(trial)
                    if value > best_value + 1e-6:
                        best = trial
                        best_value = value
    return best


def _repair_nine_traits(
    catalog: Catalog,
    chosen: list[Unit],
    pool: list[Unit],
    collab_keys: set[str],
    board7: list[Unit],
) -> list[Unit]:
    """缺羁绊时，优先换上能一人激活心之钢或 R&B 的弈子。"""
    if len(chosen) != 9:
        return chosen
    best = list(chosen)
    best_count = nonunique_active_count(catalog, _counts(catalog, best, collab_keys))
    if best_count >= 9:
        return best
    helpers = [unit for unit in pool if any(name in unit.traits for name in ONE_UNIT_TRAITS)]
    helpers = _ordered(helpers, key=lambda unit: (unit.price, unit.needs_unlock(), -_power(unit), unit.key))
    for helper in helpers:
        if any(unit.key == helper.key for unit in best):
            continue
        for index in range(len(best)):
            trial = list(best)
            trial[index] = helper
            if not _nine_ok(catalog, trial, collab_keys, board7):
                continue
            count = nonunique_active_count(catalog, _counts(catalog, trial, collab_keys))
            if count > best_count:
                best = trial
                best_count = count
                if best_count >= 9:
                    return best
    return best


def _fill_nine(
    catalog: Catalog,
    collab_keys: set[str],
    board7: list[Unit],
    pool: list[Unit],
) -> list[Unit]:
    chosen = list(board7)
    ordered = _ordered(
        pool,
        key=lambda unit: (unit.needs_unlock(), unit.price > 3, unit.price > 4, -_strong_rank(catalog, unit), -_power(unit), unit.key),
    )
    while len(chosen) < 9:
        best_unit = None
        best_rank = None
        for candidate in ordered:
            if any(unit.key == candidate.key for unit in chosen):
                continue
            trial = chosen + [candidate]
            if len(trial) == 9 and not _nine_ok(catalog, trial, collab_keys, board7):
                continue
            trait_count = nonunique_active_count(catalog, _counts(catalog, trial, collab_keys))
            cheap = _one_unit_trait_count(catalog, trial, collab_keys)
            keep = sum(1 for unit in trial if any(unit.key == old.key for old in board7))
            rank = (trait_count, cheap, keep, _strong_rank(catalog, candidate), 0 if candidate.price <= 3 else -1, 0 if candidate.price <= 4 else -1, 0 if not candidate.needs_unlock() else -1, _power(candidate), candidate.key)
            if best_rank is None or rank > best_rank:
                best_rank = rank
                best_unit = candidate
        if best_unit is None:
            break
        chosen.append(best_unit)

    def guard(units: list[Unit]) -> bool:
        return _nine_ok(catalog, units, collab_keys, board7)

    def make_objective(keep_weight: float):
        def objective(units: list[Unit]) -> float:
            return _nine_objective(catalog, units, collab_keys, board7, keep_weight)

        return objective

    climbed = _hill_climb(catalog, chosen, ordered, set(), collab_keys, make_objective(80000), guard)
    if guard(climbed):
        chosen = climbed
    elif guard(chosen):
        pass
    else:
        chosen = climbed
    # 保留 7 人口后若仍不够 9 羁绊，再允许更多替换去解锁史密奇。
    if len(chosen) == 9 and nonunique_active_count(catalog, _counts(catalog, chosen, collab_keys)) < 9:
        relaxed = _hill_climb(catalog, chosen, ordered, set(), collab_keys, make_objective(5000), guard)
        if guard(relaxed):
            chosen = relaxed
        if nonunique_active_count(catalog, _counts(catalog, chosen, collab_keys)) < 9:
            swapped = _two_swap(catalog, chosen, ordered, guard, make_objective(5000))
            if guard(swapped):
                chosen = swapped
        if nonunique_active_count(catalog, _counts(catalog, chosen, collab_keys)) < 9:
            chosen = _repair_nine_traits(catalog, chosen, ordered, collab_keys, board7)
    return chosen


def _build_smeech(catalog: Catalog, collab_keys: set[str], board7: list[Unit]) -> PlannedBoard:
    """9 人口用来解锁史密奇：尽量沿用 7 人口，场上不能有史密奇，需激活至少 9 个非专属羁绊。"""
    chosen = _fill_nine(catalog, collab_keys, board7, _unlock_pool(catalog, 3))
    used_five = False
    if len(chosen) == 9 and nonunique_active_count(catalog, _counts(catalog, chosen, collab_keys)) < 9:
        rebuilt = _fill_nine_scratch(catalog, collab_keys, board7, _unlock_pool(catalog, 3))
        if nonunique_active_count(catalog, _counts(catalog, rebuilt, collab_keys)) > nonunique_active_count(
            catalog, _counts(catalog, chosen, collab_keys)
        ):
            chosen = rebuilt
    if (
        len(chosen) != 9
        or nonunique_active_count(catalog, _counts(catalog, chosen, collab_keys)) < 9
        or not _nine_ok(catalog, chosen, collab_keys, board7)
    ):
        chosen = _fill_nine(catalog, collab_keys, board7, _unlock_pool(catalog, 4))
        if len(chosen) == 9 and nonunique_active_count(catalog, _counts(catalog, chosen, collab_keys)) < 9:
            rebuilt = _fill_nine_scratch(catalog, collab_keys, board7, _unlock_pool(catalog, 4))
            if nonunique_active_count(catalog, _counts(catalog, rebuilt, collab_keys)) > nonunique_active_count(
                catalog, _counts(catalog, chosen, collab_keys)
            ):
                chosen = rebuilt
    if (
        len(chosen) != 9
        or nonunique_active_count(catalog, _counts(catalog, chosen, collab_keys)) < 9
        or not _nine_ok(catalog, chosen, collab_keys, board7)
    ):
        chosen = _fill_nine(catalog, collab_keys, board7, _unlock_pool(catalog, 5))
        if len(chosen) == 9 and nonunique_active_count(catalog, _counts(catalog, chosen, collab_keys)) < 9:
            rebuilt = _fill_nine_scratch(catalog, collab_keys, board7, _unlock_pool(catalog, 5))
            if nonunique_active_count(catalog, _counts(catalog, rebuilt, collab_keys)) > nonunique_active_count(
                catalog, _counts(catalog, chosen, collab_keys)
            ):
                chosen = rebuilt
        used_five = any(unit.price >= 5 for unit in chosen)
    return PlannedBoard(kind="smeech", title="9 人口解锁史密奇", unit_keys=_keys(chosen), note="")


def _ten_pool(
    catalog: Catalog,
    collab_keys: set[str],
    board7: list[Unit],
    board9: list[Unit],
    custom: bool,
) -> list[Unit]:
    prior = [(board7, 7, False), (board9, 9, False)]
    pool = []
    for unit in catalog.units.values():
        if unit.key in {SONA_KEY, SMEECH_KEY}:
            pool.append(unit)
            continue
        if unit.key == RAKAN_KEY:
            continue
        if unlocked_by_boards(catalog, unit, prior, collab_keys):
            pool.append(unit)
    if custom:
        return _ordered(pool, key=lambda unit: (-unit.price, -_power(unit), unit.key))
    return _ordered(pool, key=lambda unit: (unit.needs_unlock(), -_power(unit), unit.key))


def _trait_fill_rank(catalog: Catalog, unit: Unit, chosen: list[Unit], collab_keys: set[str]) -> tuple:
    """优先补还没开的坦度和增伤羁绊。"""
    counts = _counts(catalog, chosen, collab_keys, True)
    tank_help = 0
    amp_help = 0
    for name in unit.traits:
        have = counts.get(name, 0)
        if name in TRY_TRAITS:
            need = catalog.traits[name].min_count if name in catalog.traits else 2
            if have < need:
                tank_help += 2 if have + 1 >= need else 1
        if name in AMP_TRAITS:
            need = catalog.traits[name].min_count if name in catalog.traits else 2
            if have < need:
                amp_help += 2 if have + 1 >= need else 1
    if unit.key in collab_keys and _collab_count(chosen, collab_keys) < 3:
        amp_help += 2
    return (tank_help, amp_help, _power(unit), unit.key)


def _seed_ten(
    catalog: Catalog,
    group: CollabGroup,
    collab_keys: set[str],
    pool: list[Unit],
    custom: bool,
) -> list[Unit]:
    chosen = [catalog.units[SONA_KEY], catalog.units[SMEECH_KEY]]
    allowed = {unit.key for unit in pool}
    collab_units = [
        catalog.units[key]
        for key in group.keys
        if key in catalog.units and key in allowed and key not in {SONA_KEY, SMEECH_KEY}
    ]
    while _collab_count(chosen, collab_keys) < 3 and collab_units:
        collab_units.sort(key=lambda unit: _trait_fill_rank(catalog, unit, chosen, collab_keys), reverse=True)
        pick = collab_units.pop(0)
        if any(have.key == pick.key for have in chosen):
            continue
        chosen.append(pick)
    while len(chosen) < 10:
        candidates = [unit for unit in pool if all(have.key != unit.key for have in chosen)]
        if not candidates:
            break
        candidates.sort(
            key=lambda unit: (
                _trait_fill_rank(catalog, unit, chosen, collab_keys),
                1 if unit.price == 5 and (unit.key in collab_keys or USEFUL_FIVE_TRAITS.intersection(unit.traits)) else 0,
                unit.price if custom else 0,
            ),
            reverse=True,
        )
        chosen.append(candidates[0])
    return chosen


def _ten_two_swap(catalog: Catalog, chosen: list[Unit], pool: list[Unit], locked: set[str], guard, objective) -> list[Unit]:
    """单换凑不齐坦度时，再试同时换两个人。"""
    if len(chosen) != 10:
        return chosen
    best = list(chosen)
    best_value = objective(best) if guard(best) else -1e18
    open_slots = [index for index, unit in enumerate(best) if unit.key not in locked]
    for left in range(len(open_slots)):
        for right in range(left + 1, len(open_slots)):
            i = open_slots[left]
            j = open_slots[right]
            for a in pool:
                if any(unit.key == a.key for unit in best):
                    continue
                for b in pool:
                    if a.key == b.key or any(unit.key == b.key for unit in best):
                        continue
                    trial = list(best)
                    trial[i] = a
                    trial[j] = b
                    if not guard(trial):
                        continue
                    value = objective(trial)
                    if value > best_value + 1e-6:
                        best = trial
                        best_value = value
    return best


def _build_endgame(
    catalog: Catalog,
    group: CollabGroup,
    collab_keys: set[str],
    custom: bool,
    board7: list[Unit],
    board9: list[Unit],
) -> PlannedBoard:
    pool = _ten_pool(catalog, collab_keys, board7, board9, custom)
    chosen = _seed_ten(catalog, group, collab_keys, pool, custom)

    def base_ok(units: list[Unit]) -> bool:
        return _ten_ok(catalog, units, collab_keys, board7, board9) and _collab_count(units, collab_keys) >= 3

    def tank_ok(units: list[Unit]) -> bool:
        stars = default_stars(units, True)
        return base_ok(units) and tank_trait_count(catalog, units, stars, collab_keys) >= 2

    def objective(units: list[Unit]) -> float:
        return ten_pop_search_value(catalog, units, default_stars(units, True), collab_keys, custom=custom)

    locked = {SONA_KEY, SMEECH_KEY}
    climbed = _hill_climb(catalog, chosen, pool, locked, collab_keys, objective, tank_ok)
    if tank_ok(climbed):
        chosen = climbed
    else:
        repaired = _ten_two_swap(catalog, climbed if len(climbed) == 10 else chosen, pool, locked, tank_ok, objective)
        if tank_ok(repaired):
            chosen = repaired
        else:
            fallback = _hill_climb(catalog, chosen, pool, locked, collab_keys, objective, base_ok)
            chosen = fallback if base_ok(fallback) else chosen
    title = "10 人口自定义" if custom else "10 人口推荐"
    note = _rakan_replace_note(catalog, chosen, collab_keys)
    return PlannedBoard(kind="custom" if custom else "endgame", title=title, unit_keys=_keys(chosen), note=note)


def _rakan_replace_note(catalog: Catalog, units: list[Unit], collab_keys: set[str]) -> str:
    """10 人口不上洛，但给出尽量保住羁绊的替换建议。"""
    rakan = catalog.units.get(RAKAN_KEY)
    if rakan is None or any(unit.key == RAKAN_KEY for unit in units):
        return ""
    stars = default_stars(units, True)
    base_traits = {name for name, _style in activated_traits(catalog, board_traits(catalog, units, collab_keys, stars))}
    best_name = ""
    best_rank = None
    for index, old in enumerate(units):
        if old.key in {SONA_KEY, SMEECH_KEY}:
            continue
        trial = list(units)
        trial[index] = rakan
        trial_stars = default_stars(trial, True)
        trial_traits = {name for name, _style in activated_traits(catalog, board_traits(catalog, trial, collab_keys, trial_stars))}
        kept = len(base_traits & trial_traits)
        lost = len(base_traits - trial_traits)
        tank = tank_trait_count(catalog, trial, trial_stars, collab_keys)
        collab = _collab_count(trial, collab_keys)
        amp = amp_trait_weight(catalog, trial, trial_stars, collab_keys)
        rank = (kept, -lost, 1 if tank >= 2 else 0, 1 if collab >= 3 else 0, tank, collab, amp, -old.price, old.key)
        if best_rank is None or rank > best_rank:
            best_rank = rank
            best_name = old.name
    if not best_name:
        return ""
    return f"洛可以替换 {best_name}"


def _prefer_late_units(
    catalog: Catalog,
    board: list[Unit],
    wanted: list[Unit],
    pool: list[Unit],
    locked: set[str],
    collab_keys: set[str],
    guard,
    objective,
) -> list[Unit]:
    """10 人口用到的牌，7/9 能带就尽量带上。"""
    current = list(board)
    wanted_keys = [unit.key for unit in wanted]
    pool_keys = {unit.key for unit in pool}
    for unit in wanted:
        if unit.key in locked or unit.key not in pool_keys:
            continue
        if any(have.key == unit.key for have in current):
            continue
        best = None
        best_value = objective(current) if guard(current) else -1e18
        for index, old in enumerate(current):
            if old.key in locked or old.key in wanted_keys:
                continue
            trial = list(current)
            trial[index] = unit
            if not guard(trial):
                continue
            value = objective(trial)
            if best is None or value > best_value + 1e-6:
                best = trial
                best_value = value
        if best is not None:
            current = best
    return current if guard(current) else board


def _seven_unlock_wanted(board9: list[Unit]) -> list[Unit]:
    """9 人口用到的 1–3 费解锁卡，7 人口过渡尽量先上场。"""
    return [unit for unit in board9 if unit.needs_unlock() and unit.price <= 3]


def _prefer_unlock_on_seven(
    catalog: Catalog,
    group: CollabGroup,
    collab_keys: set[str],
    board7: list[Unit],
    wanted: list[Unit],
) -> list[Unit]:
    """把 9 人口需要的解锁卡换进 7 人口；单换不够时再补一张解锁条件牌。"""
    pool = _transition_pool(catalog)
    collab_units = [catalog.units[key] for key in group.keys if key in catalog.units and catalog.units[key].price <= 3]
    wanted_keys = {unit.key for unit in wanted}

    def guard(units: list[Unit]) -> bool:
        return (
            len(units) == 7
            and all(unit.price <= 3 and unit.key not in {SONA_KEY, SMEECH_KEY, RAKAN_KEY} for unit in units)
            and _collab_count(units, collab_keys) >= min(3, len(collab_units))
            and _transition_ok(catalog, units, collab_keys)
        )

    def objective(units: list[Unit]) -> float:
        stars = default_stars(units, False)
        scored = score_board(catalog, units, stars, collab_keys)
        have_wanted = sum(1 for unit in units if unit.key in wanted_keys)
        extra_locked = sum(1 for unit in units if unit.needs_unlock() and unit.key not in wanted_keys)
        return (
            search_value(scored, units, custom=False, catalog=catalog, stars=stars, collab_keys=collab_keys)
            + have_wanted * 200000
            - extra_locked * 25000
            + _strong_bonus(catalog, units, 40000)
        )

    current = _prefer_late_units(catalog, board7, wanted, pool, set(), collab_keys, guard, objective)
    for unit in wanted:
        if any(have.key == unit.key for have in current):
            continue
        best = None
        best_value = objective(current) if guard(current) else -1e18
        open_slots = [index for index, old in enumerate(current) if old.key not in wanted_keys]
        for left in range(len(open_slots)):
            for right in range(left + 1, len(open_slots)):
                i = open_slots[left]
                j = open_slots[right]
                for helper in pool:
                    if helper.key == unit.key or any(have.key == helper.key for have in current):
                        continue
                    trial = list(current)
                    trial[i] = unit
                    trial[j] = helper
                    if not guard(trial):
                        continue
                    value = objective(trial)
                    if best is None or value > best_value + 1e-6:
                        best = trial
                        best_value = value
        if best is not None:
            current = best
    return current if guard(current) else board7


def _align_unlock_transition(
    catalog: Catalog,
    group: CollabGroup,
    collab_keys: set[str],
    board7: list[Unit],
    board9: list[Unit],
) -> tuple[list[Unit], list[Unit]]:
    """9 人口若要用解锁卡，先改 7 人口，再按新的 7 人口重算 9 人口。"""
    for _ in range(3):
        wanted = _seven_unlock_wanted(board9)
        if not wanted:
            return board7, board9
        new7 = _prefer_unlock_on_seven(catalog, group, collab_keys, board7, wanted)
        if [unit.key for unit in new7] == [unit.key for unit in board7]:
            return board7, board9
        board7 = new7
        smeech = _build_smeech(catalog, collab_keys, board7)
        board9 = _units_of(catalog, smeech.unit_keys)
    return board7, board9


def plan_group(catalog: Catalog, group: CollabGroup) -> list[PlannedBoard]:
    collab_keys = catalog.collab_keys(group)
    transition = _build_transition(catalog, group, collab_keys)
    board7 = _units_of(catalog, transition.unit_keys)
    smeech = _build_smeech(catalog, collab_keys, board7)
    board9 = _units_of(catalog, smeech.unit_keys)
    board7, board9 = _align_unlock_transition(catalog, group, collab_keys, board7, board9)
    transition = PlannedBoard(kind=transition.kind, title=transition.title, unit_keys=_keys(board7), note=transition.note)
    smeech = PlannedBoard(kind=smeech.kind, title=smeech.title, unit_keys=_keys(board9), note=smeech.note)
    endgame = _build_endgame(catalog, group, collab_keys, custom=False, board7=board7, board9=board9)
    custom = _build_endgame(catalog, group, collab_keys, custom=True, board7=board7, board9=board9)
    wanted = []
    seen = set()
    for key in endgame.unit_keys + custom.unit_keys:
        if key in {SONA_KEY, SMEECH_KEY} or key in seen or key not in catalog.units:
            continue
        seen.add(key)
        wanted.append(catalog.units[key])

    def guard7(units: list[Unit]) -> bool:
        collab_units = [catalog.units[key] for key in group.keys if key in catalog.units and catalog.units[key].price <= 3]
        return (
            len(units) == 7
            and all(unit.price <= 3 and unit.key not in {SONA_KEY, SMEECH_KEY, RAKAN_KEY} for unit in units)
            and _collab_count(units, collab_keys) >= min(3, len(collab_units))
            and _transition_ok(catalog, units, collab_keys)
        )

    def objective7(units: list[Unit]) -> float:
        stars = default_stars(units, False)
        scored = score_board(catalog, units, stars, collab_keys)
        locked_units = sum(1 for unit in units if unit.needs_unlock())
        keep_late = sum(1 for unit in units if unit.key in seen)
        return (
            search_value(scored, units, custom=False, catalog=catalog, stars=stars, collab_keys=collab_keys)
            - locked_units * 25000
            + keep_late * 3000
            + _strong_bonus(catalog, units, 40000)
        )

    locked7 = {unit.key for unit in board7 if unit.needs_unlock() and any(unit.key == other.key for other in board9)}
    new7 = _prefer_late_units(
        catalog,
        board7,
        [unit for unit in wanted if unit.price <= 3],
        _transition_pool(catalog),
        locked7,
        collab_keys,
        guard7,
        objective7,
    )
    if [unit.key for unit in new7] != [unit.key for unit in board7]:
        board7 = new7
        smeech = _build_smeech(catalog, collab_keys, board7)
        board9 = _units_of(catalog, smeech.unit_keys)
        board7, board9 = _align_unlock_transition(catalog, group, collab_keys, board7, board9)
        transition = PlannedBoard(kind=transition.kind, title=transition.title, unit_keys=_keys(board7), note=transition.note)
        smeech = PlannedBoard(kind=smeech.kind, title=smeech.title, unit_keys=_keys(board9), note=smeech.note)

    def guard9(units: list[Unit]) -> bool:
        return _nine_ok(catalog, units, collab_keys, board7) and nonunique_active_count(
            catalog, _counts(catalog, units, collab_keys)
        ) >= 9

    def objective9(units: list[Unit]) -> float:
        keep_late = sum(1 for unit in units if unit.key in seen)
        return _nine_objective(catalog, units, collab_keys, board7, 5000, keep_late)

    if any(unit.price >= 5 for unit in board9):
        nine_max = 5
    elif any(unit.price >= 4 for unit in board9):
        nine_max = 4
    else:
        nine_max = 3
    nine_pool = _unlock_pool(catalog, nine_max)
    new9 = _prefer_late_units(catalog, board9, wanted, nine_pool, set(), collab_keys, guard9, objective9)
    if [unit.key for unit in new9] != [unit.key for unit in board9] and guard9(new9):
        board9 = new9
        board7, board9 = _align_unlock_transition(catalog, group, collab_keys, board7, board9)
        transition = PlannedBoard(kind=transition.kind, title=transition.title, unit_keys=_keys(board7), note=transition.note)
        smeech = PlannedBoard(kind=smeech.kind, title=smeech.title, unit_keys=_keys(board9), note=smeech.note)

    endgame = _build_endgame(catalog, group, collab_keys, custom=False, board7=board7, board9=board9)
    custom = _build_endgame(catalog, group, collab_keys, custom=True, board7=board7, board9=board9)
    return [transition, smeech, endgame, custom]
