"""保存程序推荐和用户自己录入的阵容。"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from tft_app.catalog import ALGO_VERSION, Catalog, CollabGroup, resolve_preset_lineup
from tft_app.paths import state_path


def _empty() -> dict:
    return {
        "schema": 1,
        "algo_version": ALGO_VERSION,
        "groups": {},
        "user_lineups": [],
        "user_presets": [],
        "deleted_preset_ids": [],
        "preset_order": [],
    }


def load_state() -> dict:
    path = state_path()
    if not path.exists():
        return _empty()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _empty()
    if not isinstance(payload, dict):
        return _empty()
    payload.setdefault("groups", {})
    payload.setdefault("user_lineups", [])
    payload.setdefault("user_presets", [])
    payload.setdefault("deleted_preset_ids", [])
    payload.setdefault("preset_order", [])
    if int(payload.get("algo_version") or 0) != ALGO_VERSION:
        # 算法改了，旧的程序推荐作废；用户自录阵容保留。
        payload["groups"] = {}
        payload["algo_version"] = ALGO_VERSION
    return payload


def save_state(payload: dict) -> None:
    payload["algo_version"] = ALGO_VERSION
    path = state_path()
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def group_record(state: dict, group_id: int) -> dict | None:
    return state.get("groups", {}).get(str(group_id))


def board_still_valid(catalog: Catalog, group: CollabGroup, record: dict) -> bool:
    """合奏成员变了，或棋盘上的弈子不在当前数据里，程序推荐就失效。"""
    if list(record.get("member_keys") or []) != list(group.keys):
        return False
    boards = record.get("boards") or {}
    expected = {"transition": 7, "smeech": 9, "endgame": 10, "custom": 10}
    for kind, size in expected.items():
        board = boards.get(kind) or {}
        keys = board.get("unit_keys") or []
        if len(keys) != size:
            return False
        for key in keys:
            if key not in catalog.units:
                return False
    return True


def apply_strong_low_cost_stamp(catalog: Catalog, state: dict) -> bool:
    """低费强势卡名单变了，程序推荐全部重算；用户阵容保留。"""
    stamp = catalog.strong_low_cost_stamp
    if state.get("strong_low_cost_stamp") == stamp:
        return False
    state["groups"] = {}
    state["strong_low_cost_stamp"] = stamp
    return True


def drop_invalid_program_records(catalog: Catalog, state: dict) -> list[int]:
    """只删除失效的程序推荐。用户阵容原样保留。"""
    removed = []
    groups = state.setdefault("groups", {})
    for group in catalog.groups:
        record = groups.get(str(group.id))
        if record and not board_still_valid(catalog, group, record):
            del groups[str(group.id)]
            removed.append(group.id)
    return removed


def save_group_boards(state: dict, group: CollabGroup, boards: list[dict]) -> None:
    state.setdefault("groups", {})[str(group.id)] = {
        "member_keys": list(group.keys),
        "boards": {board["kind"]: board for board in boards},
    }


def new_user_lineup(group_id: int, title: str, code: str) -> dict:
    return {
        "id": uuid.uuid4().hex,
        "group_id": group_id,
        "title": title,
        "code": code.strip(),
        "stars": {},
    }


def user_lineups_for(state: dict, group_id: int) -> list[dict]:
    return [item for item in state.get("user_lineups") or [] if int(item.get("group_id") or 0) == group_id]


def find_user_lineup(state: dict, lineup_id: str) -> dict | None:
    for item in state.get("user_lineups") or []:
        if item.get("id") == lineup_id:
            return item
    return None


def new_user_preset(name: str, code: str) -> dict:
    return {"id": f"user-{uuid.uuid4().hex}", "name": name.strip(), "code": code.strip()}


def apply_preset_overlay(catalog: Catalog, state: dict) -> None:
    """内置预设可被用户删除；用户导入的预设按保存顺序排列。记录本身不自动清除。"""
    deleted = {str(item) for item in state.get("deleted_preset_ids") or []}
    visible = [preset for preset in catalog.bundled_presets if preset.id not in deleted]
    for raw in state.get("user_presets") or []:
        preset, warning = resolve_preset_lineup(
            catalog.by_code,
            str(raw.get("id") or ""),
            str(raw.get("name") or ""),
            str(raw.get("code") or ""),
        )
        if preset is None:
            catalog.warnings.append(f"导入阵容「{raw.get('name') or ''}」{warning}")
            continue
        visible.append(preset)
    order = [str(item) for item in state.get("preset_order") or []]
    if order:
        by_id = {preset.id: preset for preset in visible}
        ordered = [by_id[preset_id] for preset_id in order if preset_id in by_id]
        extras = [preset for preset in visible if preset.id not in set(order)]
        visible = extras + ordered
    catalog.presets = visible


def save_preset_order(state: dict, preset_ids: list[str]) -> None:
    state["preset_order"] = [str(preset_id) for preset_id in preset_ids]


def prepend_preset_order(state: dict, catalog: Catalog, preset_id: str) -> None:
    """新导入的阵容排到当前列表最前面。"""
    ids = [preset_id] + [preset.id for preset in catalog.presets if preset.id != preset_id]
    save_preset_order(state, ids)


def move_preset_order(state: dict, catalog: Catalog, source_id: str, target_id: str) -> None:
    """把一套阵容拖到另一套原来的位置。"""
    ids = [preset.id for preset in catalog.presets]
    if source_id not in ids or target_id not in ids or source_id == target_id:
        return
    target_index = ids.index(target_id)
    ids.remove(source_id)
    ids.insert(target_index, source_id)
    save_preset_order(state, ids)


def delete_preset_record(state: dict, catalog: Catalog, preset_id: str) -> None:
    """删除一套预设。内置记入已删名单，用户导入的从记录里去掉。"""
    bundled_ids = {preset.id for preset in catalog.bundled_presets}
    if preset_id in bundled_ids:
        deleted = state.setdefault("deleted_preset_ids", [])
        if preset_id not in deleted:
            deleted.append(preset_id)
    else:
        state["user_presets"] = [item for item in state.get("user_presets") or [] if item.get("id") != preset_id]
    state["preset_order"] = [item for item in state.get("preset_order") or [] if item != preset_id]
