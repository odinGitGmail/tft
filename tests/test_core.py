"""不启动界面，检查合奏解析、阵容码和四块推荐。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tft_app.catalog import BARON_KEY, HEARTSTEEL_TRAIT, KDA_TRAIT, MALZAHAR_KEY, RAKAN_KEY, RNB_TRAIT, SMEECH_KEY, SONA_KEY, load_catalog, resolve_preset_lineup
from tft_app.paths import resource_dir
from tft_app.state import apply_preset_overlay, delete_preset_record, move_preset_order, new_user_preset, prepend_preset_order
from tft_app.codes import decode_code, encode_codes
from tft_app.score import activated_traits, amp_trait_weight, board_traits, default_stars, guest_label, nonunique_active_count, nonunique_active_names, score_board, sona_guest_trait, tank_trait_count
from tft_app.preset import plan_preset, transition_sizes
from tft_app.smeech_unlock import UnlockQuery, find_unlock_lineups, required_blocked_reason, unlock_pool
from tft_app.solver import plan_group
from tft_app.unlock import can_unlock, unlocked_by_boards


def main() -> None:
    catalog = load_catalog()
    nunu = catalog.by_name["努努和威朗普"][0]
    assert nunu.role == "魔法专家"
    assert nunu.price == 5
    assert "迪斯科" in nunu.traits and "主唱" in nunu.traits
    evelynn = catalog.by_name["伊芙琳"][0]
    assert evelynn.needs_unlock()
    taric = catalog.by_name["塔里克"][0]
    assert not taric.needs_unlock()
    assert len(catalog.groups) == 40, catalog.warnings
    assert not catalog.warnings, catalog.warnings
    assert len(catalog.items) == 156
    dawncore = catalog.items[20044]
    assert dawncore.name == "黎明核心" and dawncore.item_type == "aoen"
    board = catalog.artifact_board
    qiyana_slot = next(slot for slot in board if slot.unit_key == "DA_Qiyana19")
    evelynn_slot = next(slot for slot in board if slot.unit_key == "DA_Evelynn19")
    draven_slot = next(slot for slot in board if slot.unit_key == "DA_Draven19")
    assert evelynn_slot.row == qiyana_slot.row and evelynn_slot.col == qiyana_slot.col + 1
    assert evelynn_slot.items == (20044,)
    assert draven_slot.items[0] == 30012
    assert catalog.items[30012].name == "密银黎明"
    assert len(board) == 16
    for slot in board:
        assert slot.unit_key in catalog.units
        assert (resource_dir() / "units" / f"{catalog.units[slot.unit_key].chess_id}.jpg").exists()
        for equip_id in slot.items:
            assert equip_id in catalog.items
            assert (resource_dir() / "items" / f"{equip_id}.png").exists()
    group = catalog.group(1)
    assert group is not None
    boards = {board.kind: board for board in plan_group(catalog, group)}
    assert set(boards) == {"transition", "smeech", "endgame", "custom"}
    transition = boards["transition"].unit_keys
    assert len(transition) == 7
    assert SONA_KEY not in transition and SMEECH_KEY not in transition
    assert all(catalog.units[key].price <= 3 for key in transition)
    smeech = boards["smeech"].unit_keys
    assert len(smeech) == 9 and SMEECH_KEY not in smeech and SONA_KEY not in smeech
    assert all(catalog.units[key].price <= 5 for key in smeech)
    for kind in ("endgame", "custom"):
        keys = boards[kind].unit_keys
        assert len(keys) == 10
        assert SONA_KEY in keys and SMEECH_KEY in keys
    jax = catalog.by_name["贾克斯"][0]
    code = encode_codes([jax.tft_code, catalog.units[SONA_KEY].tft_code])
    assert code.startswith("02") and code.endswith("TFTSet19")
    assert len(code) == 40
    assert decode_code(code) == sorted([jax.tft_code.lower(), "42c"]) + ["000"] * 8
    nine = encode_codes(["3f8", "403", "40b", "415", "41c", "428", "42d", "439", "447"])
    assert nine == "023f840340b41541c42842d439447000TFTSet19"
    assert [item for item in decode_code("023f840340b41541c42842d439447TFTSet19") if item != "000"] == [
        "3f8",
        "403",
        "40b",
        "415",
        "41c",
        "428",
        "42d",
        "439",
        "447",
    ]
    picker = catalog.picker_units()
    assert len(picker) == len(catalog.units)
    assert any(unit.key == SONA_KEY for unit in picker)
    assert any(unit.key == SMEECH_KEY for unit in picker)
    group1_codes = [catalog.units[key].tft_code for key in group.keys]
    import_code = encode_codes(group1_codes + [jax.tft_code, catalog.units[SONA_KEY].tft_code, "fff"])
    imported, ignored = catalog.picker_keys_from_codes(decode_code(import_code))
    assert set(imported) == set(group.keys) | {jax.key, SONA_KEY}
    assert ignored == ["fff"]
    few, _ignored_few = catalog.picker_keys_from_codes(decode_code(encode_codes(group1_codes[:2] + [catalog.units[SONA_KEY].tft_code])))
    assert set(few) == set(group.keys[:2]) | {SONA_KEY}
    padded = "02428445423433422000000000000000TFTSet19"
    padded_keys, padded_ignored = catalog.picker_keys_from_codes(decode_code(padded))
    padded_names = [catalog.units[key].name for key in padded_keys]
    assert padded_names == ["瑟提", "佐伊", "烈娜塔·戈拉斯克", "提伯斯", "芮尔"]
    assert padded_ignored == []
    assert len(catalog.match_groups(padded_keys)) == 1
    assert catalog.match_groups(padded_keys)[0].id == 22
    picker_keys = [unit.key for unit in picker]
    unique = None
    multi = None
    none = None
    for i in range(len(picker_keys)):
        for j in range(i + 1, len(picker_keys)):
            for k in range(j + 1, len(picker_keys)):
                selected = [picker_keys[i], picker_keys[j], picker_keys[k]]
                matched = catalog.match_groups(selected)
                if unique is None and len(matched) == 1:
                    unique = selected
                elif multi is None and len(matched) > 1:
                    multi = selected
                elif none is None and len(matched) == 0:
                    none = selected
                if unique and multi and none:
                    break
            if unique and multi and none:
                break
        if unique and multi and none:
            break
    assert unique and multi and none
    # 娑娜客串：没心之钢就客串心之钢；有心之钢且有其他 K/DA 才客串 K/DA。
    sona = catalog.units[SONA_KEY]
    heart = next(unit for unit in catalog.units.values() if HEARTSTEEL_TRAIT in unit.traits and unit.key != SONA_KEY)
    kda = next(unit for unit in catalog.units.values() if KDA_TRAIT in unit.traits and unit.key != SONA_KEY)
    other = next(unit for unit in catalog.units.values() if unit.key not in {SONA_KEY, heart.key, kda.key})
    assert sona_guest_trait([sona, other]) == HEARTSTEEL_TRAIT
    assert sona_guest_trait([sona, heart]) == HEARTSTEEL_TRAIT
    assert sona_guest_trait([sona, heart, kda]) == KDA_TRAIT
    assert guest_label([sona, heart, kda]) == "客串 KDA"
    stars = default_stars([sona, kda], True)
    assert stars[kda.key] == 2 and stars[sona.key] == 1
    early_stars = default_stars([kda], False)
    assert early_stars[kda.key] == 2
    scored = score_board(catalog, [sona, heart, kda], stars, {SONA_KEY})
    assert "K/DA" in scored.active_traits
    assert catalog.strong_low_cost
    assert catalog.units[catalog.by_name["纳尔"][0].key].name == "纳尔"
    assert catalog.strong_low_cost.get(catalog.by_name["纳尔"][0].key) == 3
    assert catalog.strong_low_cost.get(catalog.by_name["赛娜"][0].key) == 2
    sett = catalog.by_name["瑟提"][0]
    mel = catalog.by_name["梅尔"][0]
    rell = catalog.by_name["芮尔"][0]
    sett_names = nonunique_active_names(catalog, board_traits(catalog, [sett], set(), default_stars([sett], False)))
    mel_names = nonunique_active_names(catalog, board_traits(catalog, [mel], set(), default_stars([mel], False)))
    rell_names = nonunique_active_names(catalog, board_traits(catalog, [rell], set(), default_stars([rell], False)))
    assert HEARTSTEEL_TRAIT in sett_names
    assert RNB_TRAIT in mel_names
    assert RNB_TRAIT in rell_names
    assert "节奏大师" not in rell_names
    jiu = catalog.by_name["古拉加斯"][0]
    assert jiu.matches("酒桶") and jiu.matches("gulajiasi")
    print("ok", {kind: len(board.unit_keys) for kind, board in boards.items()})
    print(boards["smeech"].note)
    print("picker", len(picker), "unique", len(catalog.match_groups(unique)), "multi", len(catalog.match_groups(multi)))
    print("guest", boards["endgame"].note)
    group6 = catalog.group(6)
    board6 = {board.kind: board for board in plan_group(catalog, group6)}
    names6 = [catalog.units[key].name for key in board6["transition"].unit_keys]
    assert "纳什男爵" not in names6 and "洛" not in names6 and "蔚" not in names6
    print("group6 transition", names6)
    group22 = catalog.group(22)
    boards22 = {board.kind: board for board in plan_group(catalog, group22)}
    board7 = [catalog.units[key] for key in boards22["transition"].unit_keys]
    board9 = [catalog.units[key] for key in boards22["smeech"].unit_keys]
    collab22 = catalog.collab_keys(group22)
    assert len(board9) == 9
    assert sum(1 for unit in board9 if unit.key in {item.key for item in board7}) >= 3
    prior = [(board7, 7, False), (board9, 9, False)]
    for kind in ("endgame", "custom"):
        keys = boards22[kind].unit_keys
        assert SONA_KEY in keys and SMEECH_KEY in keys
        if BARON_KEY in keys:
            assert MALZAHAR_KEY in boards22["transition"].unit_keys or MALZAHAR_KEY in boards22["smeech"].unit_keys
        for key in keys:
            unit = catalog.units[key]
            if unit.key in {SONA_KEY, SMEECH_KEY}:
                continue
            assert unlocked_by_boards(catalog, unit, prior, collab22), unit.name
    assert catalog.units[BARON_KEY].needs_unlock()
    assert catalog.by_name["锤石"][0].needs_unlock()
    assert not catalog.by_name["约里克"][0].needs_unlock()
    group31 = catalog.group(31)
    boards31 = {board.kind: board for board in plan_group(catalog, group31)}
    names31_7 = [catalog.units[key].name for key in boards31["transition"].unit_keys]
    names31_9 = [catalog.units[key].name for key in boards31["smeech"].unit_keys]
    print("group31 7", names31_7)
    print("group31 9", names31_9)
    print("group22 7", [unit.name + str(unit.price) for unit in board7])
    print("group22 9", [catalog.units[key].name + str(catalog.units[key].price) for key in boards22["smeech"].unit_keys])
    print("group22 9 traits", nonunique_active_names(catalog, board_traits(catalog, board9, collab22, default_stars(board9, False))))
    print("group22 10", [catalog.units[key].name for key in boards22["endgame"].unit_keys])
    print("group22 custom", [catalog.units[key].name for key in boards22["custom"].unit_keys])
    rell = catalog.by_name["芮尔"][0]
    assert rell.price == 5 and not rell.needs_unlock()
    assert rell.key in boards22["endgame"].unit_keys or rell.key in boards22["custom"].unit_keys
    weak = []
    for group in catalog.groups:
        planned = {board.kind: board for board in plan_group(catalog, group)}
        collab_keys = catalog.collab_keys(group)
        if any(catalog.units[key].price >= 4 for key in planned["transition"].unit_keys):
            weak.append((group.id, "transition-4cost", planned["transition"].unit_keys))
        if planned["transition"].note or planned["smeech"].note:
            weak.append((group.id, "rule-note", planned["transition"].note, planned["smeech"].note))
        nine_units = [catalog.units[key] for key in planned["smeech"].unit_keys]
        nine_names = nonunique_active_names(catalog, board_traits(catalog, nine_units, collab_keys, default_stars(nine_units, False)))
        if len(nine_names) < 9:
            weak.append((group.id, "nine-traits", nine_names, planned["smeech"].unit_keys))
        seven_keys = set(planned["transition"].unit_keys)
        seven_units = [catalog.units[key] for key in planned["transition"].unit_keys]
        for unit in nine_units:
            if not unit.needs_unlock() or unit.price > 3 or unit.key in seven_keys:
                continue
            # 9 人口用到的 1-3 费解锁卡，7 人口能上场就应过渡带上。
            trial_ok = False
            pool7 = [item for item in catalog.units.values() if item.key not in {SONA_KEY, SMEECH_KEY, RAKAN_KEY} and item.price <= 3]
            for index, _old in enumerate(seven_units):
                trial = list(seven_units)
                trial[index] = unit
                collab_need = min(3, sum(1 for key in group.keys if key in catalog.units and catalog.units[key].price <= 3))
                if sum(1 for item in trial if item.key in collab_keys) < collab_need:
                    continue
                if all((not item.needs_unlock()) or unlocked_by_boards(catalog, item, [(trial, 7, False)], collab_keys) for item in trial):
                    trial_ok = True
                    break
            if not trial_ok:
                for i in range(len(seven_units)):
                    for j in range(i + 1, len(seven_units)):
                        for helper in pool7:
                            if helper.key == unit.key or any(item.key == helper.key for item in seven_units):
                                continue
                            trial = list(seven_units)
                            trial[i] = unit
                            trial[j] = helper
                            collab_need = min(3, sum(1 for key in group.keys if key in catalog.units and catalog.units[key].price <= 3))
                            if sum(1 for item in trial if item.key in collab_keys) < collab_need:
                                continue
                            if all((not item.needs_unlock()) or unlocked_by_boards(catalog, item, [(trial, 7, False)], collab_keys) for item in trial):
                                trial_ok = True
                                break
                        if trial_ok:
                            break
                    if trial_ok:
                        break
            if trial_ok:
                weak.append((group.id, "seven-unlock", unit.name, [item.name for item in seven_units], [item.name for item in nine_units]))
        for kind in ("endgame", "custom"):
            units = [catalog.units[key] for key in planned[kind].unit_keys]
            stars = default_stars(units, True)
            tanks = tank_trait_count(catalog, units, stars, collab_keys)
            collab = sum(1 for unit in units if unit.key in collab_keys)
            if tanks < 2 or collab < 3 or RAKAN_KEY in planned[kind].unit_keys:
                weak.append((group.id, kind, tanks, collab, amp_trait_weight(catalog, units, stars, collab_keys)))
            if not planned[kind].note.startswith("洛可以替换 "):
                weak.append((group.id, kind, "rakan-note", planned[kind].note))
            prior = [
                ([catalog.units[key] for key in planned["transition"].unit_keys], 7, False),
                ([catalog.units[key] for key in planned["smeech"].unit_keys], 9, False),
            ]
            for unit in units:
                if unit.key in {SONA_KEY, SMEECH_KEY}:
                    continue
                if unit.needs_unlock() and not unlocked_by_boards(catalog, unit, prior, collab_keys):
                    weak.append((group.id, kind, "unlock", unit.name))
    assert not weak, weak
    print("40 groups 10-pop tank>=2 and collab>=3")
    assert len(catalog.presets) == 14
    assert [preset.name for preset in catalog.presets] == [
        "心之钢",
        "jax",
        "金克斯",
        "狐狸",
        "锤石",
        "vn+男枪",
        "4国风",
        "琪亚娜",
        "高能流行",
        "KDA",
        "兔牛",
        "转职五杀",
        "卡莎+德莱文",
        "赌佐伊",
    ]
    for preset in catalog.presets:
        planned = plan_preset(catalog, preset.keys)
        boards = {board.kind: board for board in planned}
        assert boards["final"].unit_keys == preset.keys
        sizes = transition_sizes(len(preset.keys))
        assert [f"pop{size}" in boards for size in sizes] == [True] * len(sizes)
        if len(preset.keys) < 10:
            assert "pop9" not in boards
        previous = []
        for size in sizes:
            keys = boards[f"pop{size}"].unit_keys
            units = [catalog.units[key] for key in keys]
            assert len(keys) == size
            assert len(set(keys)) == size
            assert set(previous).issubset(set(keys))
            assert all(can_unlock(catalog, unit, units, set(), size, False) for unit in units)
            if size == 5:
                assert all(unit.price < 5 for unit in units), [unit.name for unit in units]
            previous = keys
        print(preset.name, len(preset.keys), {kind: [catalog.units[key].name for key in board.unit_keys] for kind, board in boards.items() if kind != "final"})
    print("14 presets reverse transitions ok")
    kda = next(preset for preset in catalog.bundled_presets if preset.id == "kda")
    resolved, warning = resolve_preset_lineup(catalog.by_code, "user-test", "自建KDA", kda.code)
    assert resolved is not None and not warning
    assert resolved.keys == kda.keys
    bad, bad_warning = resolve_preset_lineup(catalog.by_code, "user-bad", "坏码", "not-a-code")
    assert bad is None and bad_warning
    empty, empty_warning = resolve_preset_lineup(catalog.by_code, "user-empty", "空位", "020000000000TFTSet19")
    assert empty is None and empty_warning
    state = {"user_presets": [], "deleted_preset_ids": []}
    apply_preset_overlay(catalog, state)
    assert len(catalog.presets) == 14
    delete_preset_record(state, catalog, "kda")
    apply_preset_overlay(catalog, state)
    assert all(preset.id != "kda" for preset in catalog.presets)
    assert len(catalog.presets) == 13
    record = new_user_preset("自建KDA", kda.code)
    state["user_presets"].insert(0, record)
    prepend_preset_order(state, catalog, record["id"])
    apply_preset_overlay(catalog, state)
    assert catalog.presets[0].name == "自建KDA"
    assert catalog.presets[0].keys == kda.keys
    move_preset_order(state, catalog, record["id"], catalog.presets[2].id)
    apply_preset_overlay(catalog, state)
    assert catalog.presets[2].id == record["id"]
    saved_order = list(state["preset_order"])
    apply_preset_overlay(catalog, {"user_presets": state["user_presets"], "deleted_preset_ids": state["deleted_preset_ids"], "preset_order": saved_order})
    assert [preset.id for preset in catalog.presets] == saved_order
    delete_preset_record(state, catalog, record["id"])
    apply_preset_overlay(catalog, state)
    assert all(preset.id != record["id"] for preset in catalog.presets)
    assert state["user_presets"] == []
    print("preset add, order and delete overlay ok")
    defaults = find_unlock_lineups(catalog)
    assert defaults and len(defaults) <= 40
    for lineup in defaults:
        units = [catalog.units[key] for key in lineup.unit_keys]
        assert SMEECH_KEY not in lineup.unit_keys
        assert all(unit.price <= 3 for unit in units)
        assert len(units) <= 9
        counts = board_traits(catalog, units, catalog.all_collab_keys(), default_stars(units, False))
        assert nonunique_active_count(catalog, counts) >= 9
        assert lineup.active_traits >= 9
        scored = score_board(catalog, units, default_stars(units, False), catalog.all_collab_keys())
        assert round(lineup.score) == round(scored.total)
        kda = any(name == KDA_TRAIT for name, _style in activated_traits(catalog, counts))
        assert lineup.kda is kda
    for left, right in zip(defaults, defaults[1:]):
        left_score = round(left.score)
        right_score = round(right.score)
        assert left_score > right_score or (left_score == right_score and (not left.kda or right.kda))
    sett = catalog.by_name["瑟提"][0]
    required = find_unlock_lineups(catalog, [sett.key])
    assert required
    assert all(sett.key in lineup.unit_keys for lineup in required)
    rell = catalog.by_name["芮尔"][0]
    assert required_blocked_reason(catalog, [rell.key])
    assert find_unlock_lineups(catalog, [rell.key]) == []
    emblems = catalog.emblem_items()
    assert len(emblems) == 22
    assert {item.trait for item in emblems} >= {"法师", "K/DA", "心之钢"}
    mage_counts = board_traits(catalog, [], set(), {}, {"法师": 2})
    assert mage_counts["法师"] == 2
    kda_unit = next(unit for unit in catalog.units.values() if KDA_TRAIT in unit.traits)
    kda_counts = board_traits(catalog, [kda_unit], set(), {kda_unit.key: 2}, {"K/DA": 1})
    assert kda_counts["K/DA"] == 3
    open_four = UnlockQuery(exclude_costs=frozenset({5, 7}))
    assert required_blocked_reason(catalog, [rell.key], open_four)
    four_cost = next(unit for unit in catalog.units.values() if unit.price == 4 and unit.key != SMEECH_KEY)
    assert required_blocked_reason(catalog, [four_cost.key])
    assert not required_blocked_reason(catalog, [four_cost.key], open_four)
    four_pool = unlock_pool(catalog, open_four)
    assert any(unit.price == 4 for unit in four_pool)
    assert all(unit.price != 5 and unit.price != 7 for unit in four_pool)
    locked = UnlockQuery(exclude_unlock=True)
    locked_pool = unlock_pool(catalog, locked)
    assert locked_pool
    assert all(not unit.needs_unlock() for unit in locked_pool)
    evelynn = catalog.by_name["伊芙琳"][0]
    assert required_blocked_reason(catalog, [evelynn.key], locked)
    stacked = UnlockQuery(emblems={"法师": 2, "心之钢": 1})
    stacked_lineups = find_unlock_lineups(catalog, [], stacked)
    assert stacked_lineups
    for lineup in stacked_lineups:
        units = [catalog.units[key] for key in lineup.unit_keys]
        counts = board_traits(catalog, units, catalog.all_collab_keys(), default_stars(units, False), stacked.emblems)
        assert counts.get("法师", 0) >= 2
        assert counts.get("心之钢", 0) >= 1
        assert nonunique_active_count(catalog, counts) >= 9
        scored = score_board(catalog, units, default_stars(units, False), catalog.all_collab_keys(), stacked.emblems)
        assert round(lineup.score) == round(scored.total)
    print("smeech unlock search ok", len(defaults), len(required), len(stacked_lineups))


if __name__ == "__main__":
    main()
