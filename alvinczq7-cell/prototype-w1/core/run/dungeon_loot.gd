class_name DungeonLoot
extends RefCounted
## 肉鸽掉落、深度系数、房间消耗与 W1 保底结算（纯规则，无 UI 引用）。
## 依据：docs/10-design/W1数值清单.md 第六节。


static func get_room_entry_stamina_cost(dungeon_cfg: Dictionary) -> int:
	var rules: Dictionary = dungeon_cfg.get("rules", {})
	var mode: String = str(rules.get("room_entry_stamina_cost_mode", "with_cost_3"))
	var opts: Dictionary = rules.get("room_entry_stamina_cost_options", {})
	return int(opts.get(mode, 0))


static func get_depth_multiplier(layer_1based: int, dungeon_cfg: Dictionary) -> float:
	var tiers: Array = dungeon_cfg.get("depth_multipliers", [])
	for tier in tiers:
		if tier is Dictionary:
			var lo: int = int(tier.get("min_layer", 1))
			var hi: int = int(tier.get("max_layer", 999))
			if layer_1based >= lo and layer_1based <= hi:
				return float(tier.get("multiplier", 1.0))
	return 1.0


static func roll_node_drop(
	node_type: String,
	layer_1based: int,
	dungeon_cfg: Dictionary,
	rng: RandomNumberGenerator = null
) -> Dictionary:
	var gen: RandomNumberGenerator = rng
	if gen == null:
		gen = RandomNumberGenerator.new()
		gen.randomize()

	var drops: Dictionary = dungeon_cfg.get("node_drops", {})
	var entry: Dictionary = drops.get(node_type, {})
	var mult: float = get_depth_multiplier(layer_1based, dungeon_cfg)

	var meat: int = 0
	var seasoning: int = 0
	var special_item: int = 0
	var run_gold: int = 0
	var empty_event: bool = false

	if node_type == "event":
		var empty_chance: float = float(entry.get("empty_chance", 0.20))
		if gen.randf() < empty_chance:
			empty_event = true
		else:
			var m_base: int = gen.randi_range(int(entry.get("meat_min", 10)), int(entry.get("meat_max", 15)))
			var s_base: int = gen.randi_range(int(entry.get("seasoning_min", 0)), int(entry.get("seasoning_max", 5)))
			meat = int(round(float(m_base) * mult))
			seasoning = int(round(float(s_base) * mult))
			run_gold = gen.randi_range(int(entry.get("run_gold_min", 0)), int(entry.get("run_gold_max", 25)))
	else:
		meat = int(round(float(int(entry.get("meat", 0))) * mult))
		seasoning = int(round(float(int(entry.get("seasoning", 0))) * mult))
		special_item = int(entry.get("guaranteed_special_item", 0))
		var chance: float = float(entry.get("special_item_chance", 0.0))
		if chance > 0.0 and gen.randf() < chance:
			special_item += 1
		var g_min: int = int(entry.get("run_gold_min", 0))
		var g_max: int = int(entry.get("run_gold_max", 0))
		if g_max > 0:
			run_gold = gen.randi_range(g_min, g_max)

	return {
		"node_type": node_type,
		"layer": layer_1based,
		"depth_multiplier": mult,
		"meat": meat,
		"seasoning": seasoning,
		"special_item": special_item,
		"run_gold": run_gold,
		"empty_event": empty_event,
	}


static func add_drop_to_run(run: RunState, drop: Dictionary) -> void:
	run.loot["meat"] = int(run.loot.get("meat", 0)) + int(drop.get("meat", 0))
	run.loot["seasoning"] = int(run.loot.get("seasoning", 0)) + int(drop.get("seasoning", 0))
	run.loot["special_item"] = int(run.loot.get("special_item", 0)) + int(drop.get("special_item", 0))
	run.run_gold += int(drop.get("run_gold", 0))


static func resolve_quick_event(
	run: RunState,
	layer_1based: int,
	dungeon_cfg: Dictionary,
	rng: RandomNumberGenerator = null
) -> Dictionary:
	var gen: RandomNumberGenerator = rng
	if gen == null:
		gen = RandomNumberGenerator.new()
		gen.randomize()

	var base_drop: Dictionary = roll_node_drop("event", layer_1based, dungeon_cfg, gen)
	add_drop_to_run(run, base_drop)

	var events: Array = dungeon_cfg.get("quick_events", [])
	var picked_name: String = "林间偶遇"
	var picked_summary: String = "搜寻了周围的补给"
	var bonus_meat: int = 0
	var hp_delta: int = 0
	var stamina_delta: int = 0
	var gold_delta: int = 0

	if not events.is_empty():
		var ev: Dictionary = events[gen.randi_range(0, events.size() - 1)]
		picked_name = str(ev.get("name", picked_name))
		picked_summary = str(ev.get("summary", picked_summary))
		hp_delta = int(ev.get("hp_delta", 0))
		stamina_delta = int(ev.get("stamina_delta", 0))
		gold_delta = int(ev.get("run_gold_delta", 0))
		bonus_meat = int(ev.get("bonus_meat", 0))

		if gold_delta < 0 and run.run_gold < abs(gold_delta):
			gold_delta = 0
		run.run_gold = maxi(0, run.run_gold + gold_delta)
		run.hp = clampi(run.hp + hp_delta, 1, run.max_hp)
		run.stamina = maxi(0, run.stamina + stamina_delta)
		if bonus_meat > 0:
			run.loot["meat"] = int(run.loot.get("meat", 0)) + bonus_meat

	return {
		"event_name": picked_name,
		"summary": picked_summary,
		"drop": base_drop,
		"bonus_meat": bonus_meat,
		"hp_delta": hp_delta,
		"stamina_delta": stamina_delta,
		"gold_delta": gold_delta,
	}


static func finalize_run_to_cellar(
	demo: DemoState,
	run: RunState,
	dungeon_cfg: Dictionary,
	died: bool,
	reason_text: String = "撤离回店"
) -> Dictionary:
	var rules: Dictionary = dungeon_cfg.get("rules", {})
	var raw_meat: int = int(run.loot.get("meat", 0))
	var raw_seasoning: int = int(run.loot.get("seasoning", 0))
	var raw_special: int = int(run.loot.get("special_item", 0))

	var carried_meat: int = raw_meat
	var carried_seasoning: int = raw_seasoning
	var carried_special: int = raw_special

	var lost_on_death: bool = false
	if died and bool(rules.get("death_loses_loot", true)):
		carried_meat = 0
		carried_seasoning = 0
		carried_special = 0
		lost_on_death = true

	var floor_applied: bool = false
	var floor_bonus: int = 0
	var meat_floor: int = int(rules.get("w1_meat_floor", 154))
	var can_apply_floor: bool = (demo.week == 1) and (not died or bool(rules.get("w1_floor_applies_on_death", true)))
	if can_apply_floor and carried_meat < meat_floor:
		floor_bonus = meat_floor - carried_meat
		carried_meat = meat_floor
		floor_applied = true

	# 写入地窖（肉遵守 500 上限）
	var current_meat: int = int(demo.ingredient.get("meat", 0))
	var meat_space: int = maxi(0, demo.meat_capacity - current_meat)
	var added_meat: int = mini(carried_meat, meat_space)
	var overflow_meat: int = maxi(0, carried_meat - added_meat)

	demo.ingredient["meat"] = current_meat + added_meat
	demo.ingredient["seasoning"] = int(demo.ingredient.get("seasoning", 0)) + carried_seasoning
	demo.ingredient["special_item"] = int(demo.ingredient.get("special_item", 0)) + carried_special

	if not demo.run_completed_this_week:
		demo.action_point = maxi(0, demo.action_point - 1)
		demo.run_completed_this_week = true
	if demo.day <= 0:
		demo.day = 1

	run.in_run = false
	run.in_battle = false
	run.run_finished = true
	run.end_reason = reason_text
	run.loot = {"meat": 0, "seasoning": 0, "special_item": 0}

	var summary: Dictionary = {
		"died": died,
		"reason": reason_text,
		"layers_cleared": run.current_layer,
		"raw_meat": raw_meat,
		"lost_on_death": lost_on_death,
		"floor_applied": floor_applied,
		"floor_bonus": floor_bonus,
		"added_meat": added_meat,
		"overflow_meat": overflow_meat,
		"added_seasoning": carried_seasoning,
		"added_special_item": carried_special,
	}
	run.last_summary = summary.duplicate(true)
	return summary
