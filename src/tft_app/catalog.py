"""读取本地弈子、羁绊和合奏 40 套。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from tft_app.paths import bundled_data_dir, user_data_dir

SONA_KEY = "DA_Sona19"
SMEECH_KEY = "DA_Smeech19"
RAKAN_KEY = "DA_Rakan19"
COLLAB_TRAIT = "合奏"
HEARTSTEEL_TRAIT = "心之钢"
RNB_TRAIT = "R&B"
KDA_TRAIT = "K/DA"
# 1 人就能激活、且解锁史密奇时计入的非专属羁绊。
ONE_UNIT_TRAITS = (HEARTSTEEL_TRAIT, RNB_TRAIT)
TRY_TRAITS = ("主宰", "护卫", "主唱")
AMP_TRAITS = ("经纪人", "编舞师", "爵士乐")
SOFT_TRAITS = ("心之钢",)
ALGO_VERSION = 12
TIER_SCORE = {"S": 3, "A": 2, "B": 1}
MALZAHAR_KEY = "DA_Malzahar19"
BARON_KEY = "DA_BaronNashor19"


@dataclass
class Unit:
    chess_id: int
    key: str
    tft_code: str
    name: str
    price: int
    role: str
    role_key: str
    attack_speed: float
    armor: float
    magic_resist: float
    attack_by_star: list[float]
    health_by_star: list[float]
    traits: tuple[str, ...]
    nickname: str = ""
    pinyin: str = ""
    aliases: tuple[str, ...] = ()
    unlock_desc: str = ""

    def needs_unlock(self) -> bool:
        return bool(self.unlock_desc.strip())

    def matches(self, keyword: str) -> bool:
        text = keyword.strip().lower()
        if not text:
            return True
        haystack = " ".join((self.name, self.nickname, self.pinyin, *self.aliases)).lower()
        return text in haystack


@dataclass
class TraitInfo:
    name: str
    min_count: int
    unique: bool
    key: str = ""


@dataclass
class Item:
    equip_id: int
    key: str
    name: str
    item_type: str
    type_name: str
    trait: str = ""


@dataclass(frozen=True)
class ArtifactSlot:
    """神器页固定棋盘上的一格。"""

    row: int
    col: int
    unit_key: str
    stars: int
    items: tuple[int, ...]


@dataclass
class CollabGroup:
    id: int
    names: list[str]
    keys: list[str]


@dataclass
class PresetLineup:
    id: str
    name: str
    code: str
    keys: list[str]


@dataclass
class Catalog:
    units: dict[str, Unit]
    by_code: dict[str, Unit]
    by_name: dict[str, list[Unit]]
    traits: dict[str, TraitInfo]
    groups: list[CollabGroup]
    version_text: str
    data_dir: Path
    warnings: list[str] = field(default_factory=list)
    strong_low_cost: dict[str, int] = field(default_factory=dict)
    strong_low_cost_stamp: str = ""
    presets: list[PresetLineup] = field(default_factory=list)
    bundled_presets: list[PresetLineup] = field(default_factory=list)
    items: dict[int, Item] = field(default_factory=dict)
    artifact_board: tuple[ArtifactSlot, ...] = ()

    def unit(self, key: str) -> Unit | None:
        return self.units.get(key)

    def group(self, group_id: int) -> CollabGroup | None:
        for item in self.groups:
            if item.id == group_id:
                return item
        return None

    def collab_keys(self, group: CollabGroup) -> set[str]:
        """这一局真正挂上合奏的弈子，含娑娜。"""
        return set(group.keys) | {SONA_KEY}

    def picker_units(self) -> list[Unit]:
        """头像墙显示全部弈子。"""
        return sorted(self.units.values(), key=lambda unit: (unit.price, unit.name, unit.key))

    def all_collab_keys(self) -> set[str]:
        """40 套合奏名单里的弈子，不含娑娜。"""
        keys: set[str] = set()
        for group in self.groups:
            keys.update(group.keys)
        return keys

    def emblem_items(self) -> list[Item]:
        """本地资料里的转职纹章，按装备编号排列。"""
        rows = [item for item in self.items.values() if item.type_name == "转职纹章" and item.trait]
        return sorted(rows, key=lambda item: (item.equip_id, item.name))

    def match_groups(self, selected_keys: list[str]) -> list[CollabGroup]:
        """一套组合必须包含全部已选弈子。"""
        needed = set(selected_keys)
        return [group for group in self.groups if needed.issubset(set(group.keys))]

    def picker_keys_from_codes(self, tft_codes: list[str]) -> tuple[list[str], list[str]]:
        """从阵容码编号里挑出头像墙上的弈子，其余记为忽略项。"""
        picker = {unit.key for unit in self.picker_units()}
        selected: list[str] = []
        ignored: list[str] = []
        seen_selected: set[str] = set()
        seen_ignored: set[str] = set()
        for raw in tft_codes:
            code = raw.lower()
            # 云顶阵容码用 000 填空位，不是弈子。
            if code == "000":
                continue
            unit = self.by_code.get(code)
            if unit is None:
                label = code
            elif unit.key in picker:
                if unit.key not in seen_selected:
                    selected.append(unit.key)
                    seen_selected.add(unit.key)
                continue
            else:
                label = unit.name
            if label not in seen_ignored:
                ignored.append(label)
                seen_ignored.add(label)
        return selected, ignored


def _read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _active_data_dir() -> Path:
    """用户更新过的 units.json 优先，合奏名单仍以安装包为准。"""
    override = user_data_dir() / "units.json"
    if override.exists():
        return user_data_dir()
    return bundled_data_dir()


def _star_list(values: list, fallback: float) -> list[float]:
    numbers = [float(item) for item in values[:3]]
    while len(numbers) < 3:
        numbers.append(numbers[-1] if numbers else fallback)
    return numbers


def _load_units(path: Path) -> tuple[dict[str, Unit], dict[str, Unit], dict[str, list[Unit]], str]:
    payload = _read_json(path)
    meta = payload.get("meta") or {}
    version = str(meta.get("database_update_time") or meta.get("fetched_at") or "本地数据")
    official = meta.get("official_version")
    if official:
        version = f"{official} · {version}"
    units: dict[str, Unit] = {}
    by_code: dict[str, Unit] = {}
    by_name: dict[str, list[Unit]] = {}
    for raw in payload.get("units") or []:
        traits = []
        for bucket in ("races", "jobs"):
            for trait in raw.get(bucket) or []:
                name = trait.get("name")
                if name and name not in traits:
                    traits.append(name)
        aliases = []
        for item in raw.get("other_names") or []:
            if item:
                aliases.append(str(item))
        if raw.get("show_name"):
            aliases.append(str(raw["show_name"]))
        if raw.get("title"):
            aliases.append(str(raw["title"]))
        unit = Unit(
            chess_id=int(raw["chess_id"]),
            key=str(raw["key"]),
            tft_code=str(raw.get("tft_code") or ""),
            name=str(raw.get("display_name") or raw["key"]),
            price=int(raw.get("price") or 0),
            role=str(raw.get("role") or ""),
            role_key=str(raw.get("role_key") or ""),
            attack_speed=float(raw.get("attack_speed") or 0.6),
            armor=float(raw.get("armor") or 0),
            magic_resist=float(raw.get("magic_resist") or 0),
            attack_by_star=_star_list(raw.get("attack_by_star") or [], 0),
            health_by_star=_star_list(raw.get("health_by_star") or [], 1),
            traits=tuple(traits),
            nickname=str(raw.get("nickname") or ""),
            pinyin=str(raw.get("name_pinyin") or ""),
            aliases=tuple(aliases),
            unlock_desc=str(raw.get("unlock_desc") or ""),
        )
        units[unit.key] = unit
        if unit.tft_code:
            by_code[unit.tft_code.lower()] = unit
        by_name.setdefault(unit.name, []).append(unit)
    return units, by_code, by_name, version


def _load_items(path: Path) -> dict[int, Item]:
    payload = _read_json(path)
    items: dict[int, Item] = {}
    for raw in payload.get("items") or []:
        equip_id = int(raw["equip_id"])
        trait = raw.get("trait") or {}
        items[equip_id] = Item(
            equip_id=equip_id,
            key=str(raw.get("key") or ""),
            name=str(raw.get("name") or raw.get("key") or str(equip_id)),
            item_type=str(raw.get("type") or ""),
            type_name=str(raw.get("type_name") or ""),
            trait=str(trait.get("name") or "") if isinstance(trait, dict) else "",
        )
    return items


def _load_traits(path: Path) -> dict[str, TraitInfo]:
    payload = _read_json(path)
    traits: dict[str, TraitInfo] = {}
    for raw in payload.get("traits") or []:
        levels = raw.get("levels") or []
        min_count = int(levels[0]["count"]) if levels else 1
        unit_count = len(raw.get("units") or [])
        name = str(raw.get("name") or "")
        # 合奏在资料里只挂了娑娜，对局里会发给一整组，不能当成专属羁绊。
        unique = unit_count <= 1 and name != COLLAB_TRAIT
        traits[name] = TraitInfo(name=name, min_count=min_count, unique=unique, key=str(raw.get("key") or ""))
    return traits


def _find_unit_by_label(label: str, units: dict[str, Unit]) -> Unit | None:
    text = label.strip()
    if not text:
        return None
    matched = []
    for unit in units.values():
        names = {unit.name, unit.nickname, *unit.aliases}
        if text in names:
            matched.append(unit)
    if len(matched) == 1:
        return matched[0]
    return None


def _load_strong_low_cost(units: dict[str, Unit]) -> tuple[dict[str, int], str, list[str]]:
    path = bundled_data_dir() / "strong_low_cost.json"
    if not path.exists():
        return {}, "", []
    payload = _read_json(path)
    ranks: dict[str, int] = {}
    warnings = []
    for tier, names in (payload.get("tiers") or {}).items():
        score = TIER_SCORE.get(str(tier).upper(), 0)
        if score <= 0:
            continue
        for name in names or []:
            unit = _find_unit_by_label(str(name), units)
            if unit is None:
                warnings.append(f"低费强势卡「{name}」无法唯一对应弈子")
                continue
            ranks[unit.key] = max(ranks.get(unit.key, 0), score)
    stamp = json.dumps(payload.get("tiers") or {}, ensure_ascii=False, sort_keys=True)
    return ranks, stamp, warnings


def _resolve_group(raw: dict, by_name: dict[str, list[Unit]]) -> tuple[CollabGroup | None, list[str]]:
    warnings = []
    keys = []
    for name in raw.get("names") or []:
        found = by_name.get(name) or []
        if len(found) != 1:
            warnings.append(f"合奏组 {raw.get('id')} 的「{name}」无法唯一对应弈子")
            return None, warnings
        keys.append(found[0].key)
    return CollabGroup(id=int(raw["id"]), names=list(raw["names"]), keys=keys), warnings


def _load_artifact_board(
    units: dict[str, Unit],
    items: dict[int, Item],
) -> tuple[tuple[ArtifactSlot, ...], list[str]]:
    """读取神器页固定棋盘。空格子不写进 JSON。"""
    path = bundled_data_dir() / "artifact_board.json"
    warnings: list[str] = []
    if not path.exists():
        warnings.append("缺少神器棋盘 artifact_board.json")
        return (), warnings
    payload = _read_json(path)
    slots: list[ArtifactSlot] = []
    seen: set[tuple[int, int]] = set()
    for raw in payload.get("slots") or []:
        row = int(raw["row"])
        col = int(raw["col"])
        unit_key = str(raw.get("unit_key") or "")
        stars = int(raw.get("stars") or 1)
        equip_ids = tuple(int(item["equip_id"]) for item in raw.get("items") or [])
        if (row, col) in seen:
            warnings.append(f"神器棋盘重复格子 {row},{col}")
            continue
        seen.add((row, col))
        unit = units.get(unit_key)
        if unit is None:
            warnings.append(f"神器棋盘缺少弈子 {unit_key}")
        elif raw.get("name") and str(raw["name"]) != unit.name:
            warnings.append(f"神器棋盘弈子名不一致 {unit_key}")
        for raw_item, equip_id in zip(raw.get("items") or [], equip_ids):
            item = items.get(equip_id)
            if item is None:
                warnings.append(f"神器棋盘缺少装备 {equip_id}")
            elif raw_item.get("name") and str(raw_item["name"]) != item.name:
                warnings.append(f"神器棋盘装备名不一致 {equip_id}")
        slots.append(ArtifactSlot(row, col, unit_key, stars, equip_ids))
    return tuple(slots), warnings


def load_catalog() -> Catalog:
    data_dir = _active_data_dir()
    units_path = data_dir / "units.json"
    traits_path = data_dir / "traits.json"
    if not traits_path.exists():
        traits_path = bundled_data_dir() / "traits.json"
    items_path = data_dir / "items.json"
    if not items_path.exists():
        items_path = bundled_data_dir() / "items.json"
    units, by_code, by_name, version = _load_units(units_path)
    traits = _load_traits(traits_path)
    items = _load_items(items_path) if items_path.exists() else {}
    groups = []
    warnings = []
    collab_path = bundled_data_dir() / "collab_groups.json"
    payload = _read_json(collab_path)
    for raw in payload.get("groups") or []:
        group, group_warnings = _resolve_group(raw, by_name)
        warnings.extend(group_warnings)
        if group:
            groups.append(group)
    if SONA_KEY not in units or SMEECH_KEY not in units:
        warnings.append("缺少娑娜或史密奇，终局无法固定这两张牌")
    strong_low_cost, strong_stamp, strong_warnings = _load_strong_low_cost(units)
    warnings.extend(strong_warnings)
    presets, preset_warnings = _load_presets(by_code)
    warnings.extend(preset_warnings)
    if not items:
        warnings.append("缺少装备资料 items.json")
    artifact_board, artifact_warnings = _load_artifact_board(units, items)
    warnings.extend(artifact_warnings)
    return Catalog(
        units=units,
        by_code=by_code,
        by_name=by_name,
        traits=traits,
        groups=groups,
        version_text=version,
        data_dir=data_dir,
        warnings=warnings,
        strong_low_cost=strong_low_cost,
        strong_low_cost_stamp=strong_stamp,
        presets=list(presets),
        bundled_presets=list(presets),
        items=items,
        artifact_board=artifact_board,
    )


def resolve_preset_lineup(by_code: dict[str, Unit], preset_id: str, name: str, code: str) -> tuple[PresetLineup | None, str]:
    """把名称和阵容码解析成预设。000 空位忽略。"""
    from tft_app.codes import decode_code

    try:
        codes = decode_code(code)
    except ValueError as exc:
        return None, str(exc)
    keys: list[str] = []
    for item in codes:
        if item == "000":
            continue
        unit = by_code.get(item)
        if unit is None:
            return None, f"阵容码里有编号 {item} 对不上当前数据"
        if unit.key not in keys:
            keys.append(unit.key)
    if not keys:
        return None, "阵容码里没有可用弈子"
    return PresetLineup(id=preset_id, name=name, code=code, keys=keys), ""


def _load_presets(by_code: dict[str, Unit]) -> tuple[list[PresetLineup], list[str]]:
    """预设终局始终读安装包里的阵容码。"""
    path = bundled_data_dir() / "preset_lineups.json"
    if not path.exists():
        return [], ["缺少预设阵容 preset_lineups.json"]
    payload = _read_json(path)
    presets: list[PresetLineup] = []
    warnings: list[str] = []
    for raw in payload.get("presets") or []:
        name = str(raw.get("name") or "")
        code = str(raw.get("code") or "")
        preset, warning = resolve_preset_lineup(by_code, str(raw.get("id") or name), name, code)
        if preset is None:
            warnings.append(f"预设「{name}」{warning}")
            continue
        presets.append(preset)
    return presets, warnings

