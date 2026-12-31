"""按当前星级、裸装估算有效生命、DPS 和综合分。

综合分 = 队伍 DPS × 存活秒数。存活秒数 = 队伍有效生命 / 600，上限 45 秒。
这是本地公式，不联网，也不追求和 TFTraits 网页上的每个数字一致。
"""

from __future__ import annotations

from dataclasses import dataclass

from tft_app.catalog import (
    AMP_TRAITS,
    COLLAB_TRAIT,
    HEARTSTEEL_TRAIT,
    KDA_TRAIT,
    SOFT_TRAITS,
    SONA_KEY,
    TRY_TRAITS,
    Catalog,
    Unit,
)

INCOMING_DPS = 600.0
MAX_SECONDS = 45.0

# 定位决定技能大概占多少输出。坦克仍有少量伤害。
_ROLE_FACTOR = {
    "ADCarry": 2.4,
    "APCarry": 2.4,
    "ADCaster": 2.2,
    "APCaster": 2.2,
    "ADReaper": 2.3,
    "APReaper": 2.3,
    "ADSpecialist": 2.0,
    "APSpecialist": 2.0,
    "HybridSpecialist": 2.0,
    "ADFighter": 1.8,
    "APFighter": 1.8,
    "ADTank": 0.7,
    "APTank": 0.7,
}


@dataclass
class Score:
    total: float
    dps: float
    effective_health: float
    seconds: float
    active_traits: list[str]
    guest_label: str = ""


def star_index(star: int) -> int:
    return max(0, min(2, int(star) - 1))


def unit_effective_health(unit: Unit, star: int) -> float:
    health = unit.health_by_star[star_index(star)]
    physical = 100.0 / (100.0 + max(0.0, unit.armor))
    magic = 100.0 / (100.0 + max(0.0, unit.magic_resist))
    taken = 0.5 * physical + 0.5 * magic
    if taken <= 0:
        return health
    return health / taken


def unit_dps(unit: Unit, star: int) -> float:
    attack = unit.attack_by_star[star_index(star)]
    factor = _ROLE_FACTOR.get(unit.role_key, 1.2)
    price_factor = 1.0 + 0.08 * max(0, unit.price - 1)
    return attack * max(0.2, unit.attack_speed) * factor * price_factor


def default_star(unit: Unit, ten_pop: bool) -> int:
    """KDA 弈子默认 2 星；娑娜默认 1 星。ten_pop 保留给调用方区分人口。"""
    if unit.key != SONA_KEY and KDA_TRAIT in unit.traits:
        return 2
    return 1


def default_stars(units: list[Unit], ten_pop: bool) -> dict[str, int]:
    return {unit.key: default_star(unit, ten_pop) for unit in units}


def sona_guest_trait(units: list[Unit]) -> str:
    """娑娜一次只客串一个羁绊。有心之钢且有其他 K/DA 时客串 K/DA，否则客串心之钢。"""
    if not any(unit.key == SONA_KEY for unit in units):
        return ""
    others = [unit for unit in units if unit.key != SONA_KEY]
    has_heartsteel = any(HEARTSTEEL_TRAIT in unit.traits for unit in others)
    has_kda = any(KDA_TRAIT in unit.traits for unit in others)
    if has_heartsteel and has_kda:
        return KDA_TRAIT
    return HEARTSTEEL_TRAIT


def trait_label(name: str) -> str:
    return "KDA" if name == KDA_TRAIT else name


def guest_label(units: list[Unit]) -> str:
    trait = sona_guest_trait(units)
    if not trait:
        return ""
    return f"客串 {trait_label(trait)}"


def board_traits(
    catalog: Catalog,
    units: list[Unit],
    collab_keys: set[str],
    stars: dict[str, int] | None = None,
    emblems: dict[str, int] | None = None,
) -> dict[str, int]:
    counts: dict[str, int] = {}
    star_map = stars or {}
    guest = sona_guest_trait(units)
    for unit in units:
        names = list(unit.traits)
        if unit.key in collab_keys and COLLAB_TRAIT not in names:
            names.append(COLLAB_TRAIT)
        if unit.key == SONA_KEY and guest and guest not in names:
            names.append(guest)
        star = int(star_map.get(unit.key, 1) or 1)
        for name in names:
            # K/DA 按星级计数，其余羁绊按人数计数。
            add = star if name == KDA_TRAIT else 1
            counts[name] = counts.get(name, 0) + add
    # 转职纹章按个数直接加到对应羁绊上，K/DA 也按 +1 计。
    for name, add in (emblems or {}).items():
        extra = int(add or 0)
        if extra > 0:
            counts[name] = counts.get(name, 0) + extra
    return counts


def activated_traits(catalog: Catalog, counts: dict[str, int]) -> list[tuple[str, int]]:
    active = []
    for name, count in counts.items():
        info = catalog.traits.get(name)
        minimum = info.min_count if info else 1
        if count >= minimum:
            style = 1
            active.append((name, style))
    active.sort(key=lambda item: item[0])
    return active


def nonunique_active_count(catalog: Catalog, counts: dict[str, int]) -> int:
    total = 0
    for name, _style in activated_traits(catalog, counts):
        info = catalog.traits.get(name)
        if info is None or not info.unique:
            total += 1
    return total


def nonunique_active_names(catalog: Catalog, counts: dict[str, int]) -> list[str]:
    """解锁史密奇时计入的非专属羁绊。心之钢、R&B 一人激活也算。"""
    names = []
    for name, _style in activated_traits(catalog, counts):
        info = catalog.traits.get(name)
        if info is None or not info.unique:
            names.append(name)
    return names


def unique_active_names(catalog: Catalog, counts: dict[str, int]) -> list[str]:
    names = []
    for name, _style in activated_traits(catalog, counts):
        info = catalog.traits.get(name)
        if info is not None and info.unique:
            names.append(name)
    return names


def format_trait_count(name: str, count: int) -> str:
    return f"({count}){trait_label(name)}"


def active_trait_labels(catalog: Catalog, counts: dict[str, int]) -> list[str]:
    """已激活的非专属羁绊，写成 (2)主唱 这种格式。"""
    labels = []
    for name in nonunique_active_names(catalog, counts):
        labels.append(format_trait_count(name, counts.get(name, 0)))
    return labels


def inactive_trait_labels(catalog: Catalog, counts: dict[str, int]) -> list[str]:
    """场上有人但还没达到激活门槛的非专属羁绊。"""
    labels = []
    for name, count in sorted(counts.items()):
        info = catalog.traits.get(name)
        if info is not None and info.unique:
            continue
        need = info.min_count if info else 1
        if 0 < count < need:
            labels.append(format_trait_count(name, count))
    return labels


def _trait_factor(catalog: Catalog, counts: dict[str, int]) -> float:
    bonus = 0.0
    for name, _style in activated_traits(catalog, counts):
        info = catalog.traits.get(name)
        if info and info.unique:
            continue
        bonus += 0.05
    return 1.0 + bonus


def score_board(
    catalog: Catalog,
    units: list[Unit],
    stars: dict[str, int],
    collab_keys: set[str],
    emblems: dict[str, int] | None = None,
) -> Score:
    counts = board_traits(catalog, units, collab_keys, stars, emblems)
    factor = _trait_factor(catalog, counts)
    dps = 0.0
    health = 0.0
    for unit in units:
        star = stars.get(unit.key, 1)
        dps += unit_dps(unit, star)
        health += unit_effective_health(unit, star)
    dps *= factor
    health *= factor
    seconds = min(MAX_SECONDS, health / INCOMING_DPS) if INCOMING_DPS else 0.0
    names = [name for name, _style in activated_traits(catalog, counts)]
    return Score(
        total=dps * seconds,
        dps=dps,
        effective_health=health,
        seconds=seconds,
        active_traits=names,
        guest_label=guest_label(units),
    )


def try_trait_bonus(catalog: Catalog, units: list[Unit], stars: dict[str, int], collab_keys: set[str]) -> float:
    """主宰、护卫、主唱按接近激活给进度分，激活后再加一档。激活不了也不否决阵容。"""
    counts = board_traits(catalog, units, collab_keys, stars)
    bonus = 0.0
    for name in TRY_TRAITS:
        need = catalog.traits[name].min_count if name in catalog.traits else 2
        have = counts.get(name, 0)
        if have >= need:
            bonus += 25000.0
        else:
            bonus += 12000.0 * have / max(1, need)
    return bonus


def tank_trait_count(catalog: Catalog, units: list[Unit], stars: dict[str, int], collab_keys: set[str]) -> int:
    """10 人口已激活的主宰、护卫、主唱数量。"""
    counts = board_traits(catalog, units, collab_keys, stars)
    total = 0
    for name in TRY_TRAITS:
        need = catalog.traits[name].min_count if name in catalog.traits else 2
        if counts.get(name, 0) >= need:
            total += 1
    return total


def amp_trait_weight(catalog: Catalog, units: list[Unit], stars: dict[str, int], collab_keys: set[str]) -> float:
    """合奏 3 算 0.5，经纪人、编舞师、爵士乐开到 2 各算 1。"""
    counts = board_traits(catalog, units, collab_keys, stars)
    collab_need = catalog.traits[COLLAB_TRAIT].min_count if COLLAB_TRAIT in catalog.traits else 3
    collab_have = counts.get(COLLAB_TRAIT, 0)
    weight = 0.5 if collab_have >= collab_need else 0.5 * collab_have / max(1, collab_need)
    for name in AMP_TRAITS:
        need = catalog.traits[name].min_count if name in catalog.traits else 2
        have = counts.get(name, 0)
        if have >= need:
            weight += 1.0
        else:
            weight += 0.45 * have / max(1, need)
    return weight


# 10 人口值得上的 5 费：能开高权重羁绊，或提供减伤、回蓝、法强、治疗。
USEFUL_FIVE_TRAITS = {
    "主宰",
    "护卫",
    "主唱",
    "经纪人",
    "编舞师",
    "爵士乐",
    "R&B",
    "节奏大师",
    "灵罗吉他",
    "迪斯科",
    "天才",
    "法师",
    "唱片大亨",
    "心之钢",
    "K/DA",
    "真实伤害",
}


def useful_five_bonus(units: list[Unit], collab_keys: set[str]) -> float:
    """有用的 5 费加分；本组合奏 5 费再加一档。"""
    others = [unit for unit in units if unit.key != SONA_KEY]
    has_heartsteel = any(HEARTSTEEL_TRAIT in unit.traits for unit in others)
    bonus = 0.0
    for unit in units:
        if unit.price != 5:
            continue
        traits = set(unit.traits)
        if not has_heartsteel:
            traits.discard(KDA_TRAIT)
        useful = unit.key in collab_keys or bool(USEFUL_FIVE_TRAITS.intersection(traits))
        if not useful:
            continue
        bonus += 50000.0
        if unit.key in collab_keys:
            bonus += 30000.0
    return bonus


def kda_board_adjust(units: list[Unit]) -> float:
    """没有心之钢时可不带 K/DA；有心之钢时一张其他 K/DA 就够。"""
    others = [unit for unit in units if unit.key != SONA_KEY]
    has_heartsteel = any(HEARTSTEEL_TRAIT in unit.traits for unit in others)
    kda_count = sum(1 for unit in others if KDA_TRAIT in unit.traits)
    if not has_heartsteel:
        return -45000.0 * kda_count
    if kda_count <= 1:
        return 0.0
    return -40000.0 * (kda_count - 1)


def ten_pop_search_value(
    catalog: Catalog,
    units: list[Unit],
    stars: dict[str, int],
    collab_keys: set[str],
    custom: bool = False,
) -> float:
    """10 人口搜索分：先保坦度，再抬娑娜增伤权重。界面仍显示战斗综合分。"""
    scored = score_board(catalog, units, stars, collab_keys)
    tank = tank_trait_count(catalog, units, stars, collab_keys)
    amp = amp_trait_weight(catalog, units, stars, collab_keys)
    # 坦度至少 2 个是硬条件；第 3 个只作软偏好，避免压过有用的 5 费。
    if tank >= 2:
        value = scored.total + 600000.0 + max(0, tank - 2) * 20000.0
    else:
        value = scored.total + tank * 300000.0
    value += amp * 180000.0 + try_trait_bonus(catalog, units, stars, collab_keys)
    value += useful_five_bonus(units, collab_keys)
    value += kda_board_adjust(units)
    if not custom:
        return value
    costs = {5: 0, 4: 0, 3: 0}
    for unit in units:
        if unit.price in costs:
            costs[unit.price] += 1
    trait_names = set(scored.active_traits)
    soft = sum(1 for name in SOFT_TRAITS if name in trait_names)
    return value + costs[5] * 20000 + costs[4] * 6000 + costs[3] * 1500 + soft * 4000


def search_value(
    score: Score,
    units: list[Unit],
    custom: bool = False,
    catalog: Catalog | None = None,
    stars: dict[str, int] | None = None,
    collab_keys: set[str] | None = None,
) -> float:
    """搜索分。界面仍显示战斗综合分。"""
    if catalog is not None and stars is not None and collab_keys is not None:
        value = score.total + try_trait_bonus(catalog, units, stars, collab_keys)
    else:
        names = set(score.active_traits)
        value = score.total + sum(25000.0 for name in TRY_TRAITS if name in names)
    if not custom:
        return value
    costs = {5: 0, 4: 0, 3: 0}
    for unit in units:
        if unit.price in costs:
            costs[unit.price] += 1
    trait_names = set(score.active_traits)
    soft = sum(1 for name in SOFT_TRAITS if name in trait_names)
    return value + costs[5] * 20000 + costs[4] * 6000 + costs[3] * 1500 + soft * 4000


def custom_search_value(score: Score, units: list[Unit]) -> float:
    """兼容旧调用：自定义终局搜索分。"""
    return search_value(score, units, custom=True)
