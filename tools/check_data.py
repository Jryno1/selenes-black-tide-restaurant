#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M1 配置表一致性与算例自动检查脚本（仅使用 Python 标准库）。

用法（在仓库根目录执行）：
    python tools/check_data.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

# 防止 Windows 老式控制台 GBK 编码报错
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "src" / "data"
README_PATH = DATA_DIR / "README.md"

EXPECTED_FILES = [
    "w1_initial.json",
    "ingredients.json",
    "recipes.json",
    "demo_rules.json",
    "cards_char1.json",
    "enemies_map1.json",
    "dungeon.json",
]

VALID_RARITIES = {"common", "uncommon", "rare"}
VALID_README_STATUSES = {"已定", "提案", "演示", "未定"}
SHARED_EVENTS = {"forest_sprite", "lake", "bbq_stall", "mad_tea_party", "goddess", "giant_shadow"}


class Checker:
    def __init__(self) -> None:
        self.passed = 0
        self.errors: list[str] = []

    def check(self, cond: bool, message: StringLike) -> None:
        if cond:
            self.passed += 1
        else:
            self.errors.append(f"FAIL: {message}")

    def check_eq(self, actual: Any, expected: Any, message: str) -> None:
        if actual == expected:
            self.passed += 1
        else:
            self.errors.append(f"FAIL: {message}（期望 {expected!r}，实际 {actual!r}）")


StringLike = str


def load_json_strict(path: Path, checker: Checker) -> dict[str, Any]:
    """严格读取 JSON，捕获同一对象内的重复 key。"""
    if not path.exists():
        checker.check(False, f"配置表缺失: {path.relative_to(REPO_ROOT)}")
        return {}

    def _no_dup_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError(f"JSON 对象存在重复键: {k!r}")
            obj[k] = v
        return obj

    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw, object_pairs_hook=_no_dup_pairs)
    except Exception as exc:
        checker.check(False, f"解析失败 {path.name}: {exc}")
        return {}

    checker.check(isinstance(data, dict), f"{path.name} 根节点必须为 JSON 对象")
    return data if isinstance(data, dict) else {}


def check_id_map(
    table_name: str,
    section_name: str,
    mapping: dict[str, Any],
    checker: Checker,
) -> set[str]:
    ids: set[str] = set()
    checker.check(isinstance(mapping, dict) and len(mapping) > 0, f"{table_name}.{section_name} 非空")
    for key, entry in mapping.items():
        checker.check(isinstance(entry, dict), f"{table_name}.{section_name}.{key} 为对象")
        if not isinstance(entry, dict):
            continue
        eid = entry.get("id")
        checker.check_eq(eid, key, f"{table_name}.{section_name}.{key} 的键与内部 id 一致")
        checker.check(eid not in ids, f"{table_name}.{section_name} 不存在重复 id: {eid}")
        if isinstance(eid, str):
            ids.add(eid)
    return ids


def depth_multiplier_for_layer(layer: int, tiers: list[dict[str, Any]]) -> float:
    for tier in tiers:
        lo = int(tier["min_layer"])
        hi = tier.get("max_layer")
        if layer >= lo and (hi is None or layer <= int(hi)):
            return float(tier["multiplier"])
    raise ValueError(f"第 {layer} 层未命中任何深度系数档位")


def split_md_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def is_md_separator(cells: list[str]) -> bool:
    return bool(cells) and all(c and set(c) <= {"-", ":", " "} for c in cells)


def parse_readme_tables(path: Path) -> tuple[list[tuple[int, str, str]], set[str], set[str]]:
    """解析 README.md 中的状态列与效果指令表。

    返回:
        (status_rows, card_op_names, enemy_intent_names)
        - status_rows: [(行号, 字段路径, 状态值), ...]
        - card_op_names: 8.1 卡牌效果指令表中的指令名集合
        - enemy_intent_names: 8.2 敌人意图指令表中的指令名集合
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    status_rows: list[tuple[int, str, str]] = []
    card_ops: set[str] = set()
    enemy_intents: set[str] = set()

    current_h3 = ""
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if stripped.startswith("### "):
            current_h3 = stripped[4:].strip()
            i += 1
            continue
        if stripped.startswith("## "):
            current_h3 = ""
            i += 1
            continue

        if stripped.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|"):
            headers = split_md_row(lines[i])
            sep_cells = split_md_row(lines[i + 1])
            if is_md_separator(sep_cells):
                status_idx = headers.index("状态") if "状态" in headers else None
                cmd_idx = headers.index("指令名") if "指令名" in headers else None
                j = i + 2
                while j < len(lines) and lines[j].strip().startswith("|"):
                    cells = split_md_row(lines[j])
                    if status_idx is not None and len(cells) > status_idx:
                        field_name = cells[0] if cells else ""
                        status_rows.append((j + 1, field_name, cells[status_idx]))
                    if cmd_idx is not None and len(cells) > cmd_idx:
                        cmd = cells[cmd_idx].strip().strip("`")
                        if "卡牌效果指令" in current_h3:
                            card_ops.add(cmd)
                        elif "敌人意图指令" in current_h3:
                            enemy_intents.add(cmd)
                    j += 1
                i = j
                continue
        i += 1

    return status_rows, card_ops, enemy_intents


def collect_enemy_intent_ops(intent: list[Any], out: set[str]) -> None:
    if not isinstance(intent, list) or not intent:
        return
    op = intent[0]
    if isinstance(op, str):
        out.add(op)
    if op == "multi" and len(intent) > 1 and isinstance(intent[1], list):
        for sub in intent[1]:
            collect_enemy_intent_ops(sub, out)


def main() -> int:
    checker = Checker()

    print("========================================")
    print(" M1 配置表自动校验 (tools/check_data.py)")
    print("========================================")

    # 1. 加载全部 7 张 JSON 并检查重复 key
    tables: dict[str, dict[str, Any]] = {}
    for fname in EXPECTED_FILES:
        tables[fname] = load_json_strict(DATA_DIR / fname, checker)

    if checker.errors:
        for err in checker.errors:
            print(" ", err, file=sys.stderr)
        return 1

    w1 = tables["w1_initial.json"]
    ing_tbl = tables["ingredients.json"]
    rec_tbl = tables["recipes.json"]
    demo_tbl = tables["demo_rules.json"]
    cards_tbl = tables["cards_char1.json"]
    enemies_tbl = tables["enemies_map1.json"]
    dungeon_tbl = tables["dungeon.json"]

    # 2. 检查实体 ID 唯一性与键一致
    pool_ids = check_id_map("ingredients.json", "cellar_pools", ing_tbl["cellar_pools"], checker)
    ing_ids = check_id_map("ingredients.json", "ingredients", ing_tbl["ingredients"], checker)
    recipe_ids = check_id_map("recipes.json", "recipes", rec_tbl["recipes"], checker)
    card_ids = check_id_map("cards_char1.json", "cards", cards_tbl["cards"], checker)
    enemy_ids = check_id_map("enemies_map1.json", "enemies", enemies_tbl["enemies"], checker)
    relic_ids = check_id_map("dungeon.json", "event_relics", dungeon_tbl["event_relics"], checker)
    event_ids = check_id_map("dungeon.json", "events", dungeon_tbl["events"], checker)

    # 列表型条目 ID 唯一性：staff 与 event.choices
    staff_ids: set[str] = set()
    for member in w1["kitchen"]["staff"]:
        sid = member["id"]
        checker.check(sid not in staff_ids, f"w1_initial.kitchen.staff 无重复 id: {sid}")
        staff_ids.add(sid)

    for ev_id, ev in dungeon_tbl["events"].items():
        choice_ids: set[str] = set()
        for ch in ev["choices"]:
            cid = ch["id"]
            checker.check(cid not in choice_ids, f"dungeon.events.{ev_id}.choices 无重复 id: {cid}")
            choice_ids.add(cid)

    # 3. 跨表引用完整性与审核红线检查
    # 3.1 ingredients.json
    for iid, entry in ing_tbl["ingredients"].items():
        pool = entry.get("cellar_pool")
        if pool is not None:
            checker.check(pool in pool_ids, f"ingredients.{iid}.cellar_pool 引用有效: {pool}")

    # 3.2 recipes.json：不建 dish_c，配方食材均存在
    checker.check("dish_c" not in recipe_ids, "recipes.json 暂不建未定的 dish_c 空条目")
    for rid, recipe in rec_tbl["recipes"].items():
        for req_ing, qty in recipe["ingredients"].items():
            checker.check(req_ing in ing_ids, f"recipes.{rid} 引用有效食材: {req_ing}")
            checker.check(isinstance(qty, int) and qty > 0, f"recipes.{rid}.{req_ing} 数量为正整数")

    # 3.3 w1_initial.json 引用与自洽
    checker.check_eq(w1["gold"], 3000, "w1_initial.gold 为 3000￥（系统-经营供给.md 157 行）")
    checker.check(
        "daily_demo_cost" not in w1["action_point"],
        "w1_initial.action_point 不重复存 daily_demo_cost（统一放在 demo_rules.json）",
    )
    checker.check(
        "harvest_cycle_weeks" not in w1["garden"],
        "w1_initial.garden 不重复存 harvest_cycle_weeks（统一放在 ingredients.json）",
    )
    checker.check_eq(
        w1["restaurant"]["table_count"] * w1["restaurant"]["seats_per_table"],
        w1["restaurant"]["seat_count"],
        "seat_count == table_count × seats_per_table (30)",
    )
    checker.check_eq(
        sum(w1["garden"]["initial_crop"].values()),
        w1["garden"]["plot_count"],
        "开局菜园作物之和 == 种植位总数 (300)",
    )
    for crop_id in w1["garden"]["initial_crop"]:
        checker.check(crop_id in ing_ids, f"w1_initial.garden.initial_crop 引用有效食材: {crop_id}")
    for stock_id in w1["cellar"]["initial_stock"]:
        checker.check(stock_id in ing_ids, f"w1_initial.cellar.initial_stock 引用有效食材: {stock_id}")
    for rid in w1["unlocked_recipes"]:
        checker.check(rid in recipe_ids, f"w1_initial.unlocked_recipes 引用有效菜谱: {rid}")
    checker.check_eq(
        w1["dungeon_run"]["character_id"],
        cards_tbl["character"]["id"],
        "w1_initial.dungeon_run.character_id 与 cards_char1.character.id 一致",
    )

    # 3.4 demo_rules.json
    checker.check(demo_tbl["kitchen"]["daily_action_point_cost"] is None, "demo_rules.kitchen.daily_action_point_cost 未定必须为 null")
    checker.check(
        demo_tbl["special_order"]["example_recipe_id"] in recipe_ids,
        "demo_rules.special_order.example_recipe_id 存在于 recipes.json",
    )
    dist_sum = sum(float(x["probability"]) for x in demo_tbl["special_order"]["daily_count_distribution"])
    checker.check(abs(dist_sum - 1.0) < 1e-9, f"特殊单每日数量分布概率之和应为 1.0（实际 {dist_sum}）")

    # 3.5 cards_char1.json（对照 game.py 53177b2）
    checker.check_eq(len(cards_tbl["character"]["deck"]), 9, "角色 1 初始卡组共 9 张")
    for cid in cards_tbl["character"]["deck"]:
        checker.check(cid in card_ids, f"初始卡组引用有效卡牌: {cid}")
    checker.check_eq(len(card_ids), 23, "角色 1 卡库应含 23 种（3 初始 + 19 奖励池 + 1 事件卡）")
    reward_pool_cards = [c for c in cards_tbl["cards"].values() if c["in_reward_pool"]]
    checker.check_eq(len(reward_pool_cards), 19, "角色 1 奖励池卡牌应为 19 种")
    for cid, c in cards_tbl["cards"].items():
        checker.check(c["rarity"] in VALID_RARITIES, f"cards.{cid}.rarity 属于 common/uncommon/rare")
    checker.check_eq(set(cards_tbl["shop"]["card_prices"].keys()), VALID_RARITIES, "商店卡价覆盖 common/uncommon/rare")
    checker.check("stamina_pack_price" not in cards_tbl["shop"], "商店表不包含已确认删除的体力包")

    # 3.6 enemies_map1.json（对照 game.py 53177b2）
    checker.check("loop_scaling" not in enemies_tbl, "敌人表不包含已确认删除的每圈成长规则")
    wave_ids = set(enemies_tbl["waves"].keys())
    for wid, members in enemies_tbl["waves"].items():
        checker.check(len(members) > 0, f"waves.{wid} 非空")
        for eid in members:
            checker.check(eid in enemy_ids, f"waves.{wid} 引用有效敌人: {eid}")
    for node_type, pool in enemies_tbl["node_encounter_pools"].items():
        checker.check(len(pool) > 0, f"node_encounter_pools.{node_type} 非空")
        for ref in pool:
            checker.check(ref in enemy_ids or ref in wave_ids, f"遭遇池 {node_type} 引用有效敌人或波次: {ref}")
    slime = enemies_tbl["slime_rules"]
    checker.check(slime["medium_enemy_id"] in enemy_ids, "slime_rules.medium_enemy_id 有效")
    checker.check(slime["split_enemy_id"] in enemy_ids, "slime_rules.split_enemy_id 有效")

    # 3.7 dungeon.json
    checker.check("w1_meat_guarantee" in dungeon_tbl, "dungeon.json 使用术语 w1_meat_guarantee")
    checker.check("w1_meat_floor" not in dungeon_tbl, "dungeon.json 不使用旧名 w1_meat_floor")
    checker.check_eq(dungeon_tbl["w1_meat_guarantee"]["min_meat"], 154, "W1 保底肉量为 154")
    elite_loot = dungeon_tbl["node_loot"]["elite"]
    checker.check_eq(elite_loot["special_item"], 0, "精英掉落不擅自将 30% 稀有合并到 special_item")
    checker.check_eq(elite_loot["rare_drop_chance"], 0.30, "精英保留 30% 稀有掉落概率")
    checker.check(elite_loot["rare_drop_item_id"] is None, "精英 30% 稀有具体物品未定应为 null")
    checker.check_eq(len(event_ids), 7, "角色 1 可遇问号事件共 7 条（6 通用 + 1 专属）")
    for ev_id, ev in dungeon_tbl["events"].items():
        if ev_id in SHARED_EVENTS:
            checker.check_eq(
                ev["owner_characters"],
                ["char_1", "char_2", "char_3"],
                f"通用事件 {ev_id} 归属为 char_1/char_2/char_3",
            )
        elif ev_id == "beast_corpse":
            checker.check_eq(
                ev["owner_characters"],
                ["char_1"],
                "角色 1 专属事件 beast_corpse 归属仅为 char_1",
            )
        for ch in ev["choices"]:
            eff = ch["effects"]
            if "add_card" in eff:
                checker.check(eff["add_card"] in card_ids, f"事件 {ev_id}.{ch['id']} 引用有效卡牌: {eff['add_card']}")
            if "add_relic" in eff:
                checker.check(eff["add_relic"] in relic_ids, f"事件 {ev_id}.{ch['id']} 引用有效遗物: {eff['add_relic']}")
            if "meat" in eff:
                checker.check("meat" in ing_ids, f"事件 {ev_id}.{ch['id']} 引用有效食材 meat")

    # 3.8 README.md 状态列规范与效果指令表覆盖校验
    checker.check(README_PATH.exists(), "src/data/README.md 存在")
    if README_PATH.exists():
        status_rows, doc_card_ops, doc_enemy_intents = parse_readme_tables(README_PATH)
        checker.check(len(status_rows) > 0, "README.md 解析到字段说明表状态列")
        for line_no, field_name, status_val in status_rows:
            checker.check(
                status_val in VALID_README_STATUSES,
                f"README.md 第 {line_no} 行 ({field_name}) 状态值合法: {status_val!r}",
            )

        json_card_ops: set[str] = set()
        for cid, card in cards_tbl["cards"].items():
            for op in card["ops"]:
                checker.check(isinstance(op, list) and len(op) > 0 and isinstance(op[0], str), f"cards.{cid} 指令格式有效")
                if isinstance(op, list) and op and isinstance(op[0], str):
                    json_card_ops.add(op[0])

        json_enemy_intents: set[str] = set()
        for eid, enemy in enemies_tbl["enemies"].items():
            for intent in enemy["intents"]:
                collect_enemy_intent_ops(intent, json_enemy_intents)

        checker.check(len(doc_card_ops) > 0, "README.md 效果指令表包含卡牌效果指令")
        checker.check(len(doc_enemy_intents) > 0, "README.md 效果指令表包含敌人意图指令")
        for op in sorted(json_card_ops):
            checker.check(op in doc_card_ops, f"卡牌效果指令 {op!r} 已登记在 README.md 效果指令表")
        for op in sorted(json_enemy_intents):
            checker.check(op in doc_enemy_intents, f"敌人意图指令 {op!r} 已登记在 README.md 效果指令表")

    # 4. 文档 4 组算例硬核验算（全部直接由 JSON 数据算得）
    # 算例 1：W1 日产能 = 960 min
    stove_slot = int(w1["kitchen"]["stove_slot"])
    max_per_stove = int(demo_tbl["kitchen"]["max_chefs_per_stove_slot"])
    minutes_per_hour = int(demo_tbl["kitchen"]["minutes_per_hour"])
    chefs = [m for m in w1["kitchen"]["staff"] if m["role"] == "chef"][: stove_slot * max_per_stove]
    daily_capacity = int(round(sum(float(c["staff_multiplier"]) * float(c["business_hours"]) for c in chefs) * minutes_per_hour))
    checker.check_eq(daily_capacity, 960, "算例 1：W1 日产能应为 960 min")

    # 算例 2：W1 来客数 = 9 人
    guests = float(w1["restaurant"]["seat_count"]) * float(w1["reputation"]) / float(demo_tbl["guest_demand"]["guest_formula_divisor"])
    checker.check(abs(guests - 9.0) < 1e-9, f"算例 2：W1 来客数应为 9 人（实际 {guests}）")

    # 算例 3：W1 每日需求 = 22 份
    raw_demand = guests * float(demo_tbl["guest_demand"]["dishes_per_guest_expected"])
    daily_demand = math.floor(raw_demand) if demo_tbl["guest_demand"]["demand_rounding"] == "floor" else round(raw_demand)
    checker.check_eq(daily_demand, 22, "算例 3：W1 每日需求应为 22 份")

    # 算例 4：旧直线路线（弱 弱 弱 三 强 精 Boss，第 1～7 层）= 180 肉 / 56 调料
    line = dungeon_tbl["legacy_straight_line_reference"]
    tiers = dungeon_tbl["depth_multiplier"]
    node_loot = dungeon_tbl["node_loot"]
    total_meat = 0
    total_seasoning = 0
    for idx, node_type in enumerate(line, start=1):
        checker.check(node_type in node_loot, f"旧直线第 {idx} 层节点 {node_type} 存在于 node_loot")
        mult = depth_multiplier_for_layer(idx, tiers)
        total_meat += int(round(float(node_loot[node_type]["meat"]) * mult))
        total_seasoning += int(round(float(node_loot[node_type]["seasoning"]) * mult))
    checker.check_eq(total_meat, 180, "算例 4a：旧直线 7 层掉落总肉应为 180")
    checker.check_eq(total_seasoning, 56, "算例 4b：旧直线 7 层掉落总调料应为 56")

    print(f"  [算例 1] W1 日产能      = {daily_capacity} min（文档基准: 960 min）")
    print(f"  [算例 2] W1 来客数      = {guests:g} 人（文档基准: 9 人）")
    print(f"  [算例 3] W1 每日需求    = {daily_demand} 份（文档基准: 22 份）")
    print(f"  [算例 4] 旧直线 7 层掉落 = {total_meat} 肉 / {total_seasoning} 调料（文档基准: 180 肉 / 56 调料）")
    print("----------------------------------------")
    print(f" 检查结果 -> 通过: {checker.passed}, 失败: {len(checker.errors)}")
    print("========================================")

    if checker.errors:
        for err in checker.errors:
            print(" ", err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
