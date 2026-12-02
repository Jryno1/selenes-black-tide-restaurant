class_name DemoRules
extends RefCounted
## 经营规则层纯计算模块（不引用任何 UI 节点或 SceneTree）。
## 规则依据：docs/10-design/系统-经营供给.md 与 docs/10-design/W1数值清单.md。


static func calc_daily_capacity_minutes(demo: DemoState, demo_cfg: Dictionary) -> int:
	var kitchen_cfg: Dictionary = demo_cfg.get("kitchen", {})
	var minutes_per_hour: int = int(kitchen_cfg.get("minutes_per_hour", 60))
	var chefs_counted: int = 0
	var weighted_hours: float = 0.0
	for member in demo.staff:
		if chefs_counted >= demo.stove_slot:
			break
		if str(member.get("role", "")) != "chef":
			continue
		var mul: float = float(member.get("staff_multiplier", 1.0))
		var hrs: float = float(member.get("business_hours", 0))
		weighted_hours += mul * hrs
		chefs_counted += 1
	return int(round(weighted_hours * float(minutes_per_hour)))


static func estimate_daily_demand(demo: DemoState, demo_cfg: Dictionary) -> Dictionary:
	var rules: Dictionary = demo_cfg.get("reputation_rules", {})
	var divisor: float = float(rules.get("guest_divisor", 100.0))
	var raw_guests: float = float(demo.seat_count) * demo.reputation / divisor
	var guests: float = minf(float(demo.seat_count), maxf(0.0, raw_guests))
	var min_ratio: float = float(rules.get("dishes_per_guest_min", 2.0))
	var max_ratio: float = float(rules.get("dishes_per_guest_max", 3.0))
	var exp_ratio: float = float(rules.get("dishes_per_guest_expected", 2.5))
	var expected_raw: float = guests * exp_ratio
	return {
		"guests": guests,
		"min_demand": int(floor(guests * min_ratio)),
		"max_demand": int(floor(guests * max_ratio)),
		"expected_demand": int(floor(expected_raw)),
		"expected_demand_raw": expected_raw,
	}


static func roll_daily_demand(
	demo: DemoState,
	demo_cfg: Dictionary,
	rng: RandomNumberGenerator = null
) -> Dictionary:
	var est: Dictionary = estimate_daily_demand(demo, demo_cfg)
	var rules: Dictionary = demo_cfg.get("reputation_rules", {})
	var mode: String = str(rules.get("demand_mode", "random_2_to_3"))
	var guests: float = float(est["guests"])
	if mode == "fixed_2_5_floor":
		return {
			"guests": guests,
			"demand": int(est["expected_demand"]),
			"raw_demand": float(est["expected_demand_raw"]),
			"ratio": float(rules.get("dishes_per_guest_expected", 2.5)),
		}
	var generator: RandomNumberGenerator = rng
	if generator == null:
		generator = RandomNumberGenerator.new()
		generator.randomize()
	var min_ratio: float = float(rules.get("dishes_per_guest_min", 2.0))
	var max_ratio: float = float(rules.get("dishes_per_guest_max", 3.0))
	var ratio: float = generator.randf_range(min_ratio, max_ratio)
	var raw_demand: float = guests * ratio
	return {
		"guests": guests,
		"demand": int(floor(raw_demand)),
		"raw_demand": raw_demand,
		"ratio": ratio,
	}


static func validate_daily_plan(
	demo: DemoState,
	plan: Dictionary,
	demo_cfg: Dictionary
) -> Dictionary:
	var recipes: Dictionary = demo_cfg.get("recipes", {})
	var capacity_minutes: int = calc_daily_capacity_minutes(demo, demo_cfg)
	var used_minutes: int = 0
	var total_dishes: int = 0
	var projected_max_revenue: int = 0
	var required: Dictionary = {}
	var errors: Array[String] = []

	for raw_id in plan.keys():
		var dish_id: String = str(raw_id)
		var count: int = int(plan[raw_id])
		if count < 0:
			errors.append("菜品 %s 的份数不能为负" % dish_id)
			continue
		if count == 0:
			continue
		if not recipes.has(dish_id):
			errors.append("未知菜谱: %s" % dish_id)
			continue
		var recipe: Dictionary = recipes[dish_id]
		used_minutes += int(recipe.get("cook_minutes", 0)) * count
		total_dishes += count
		projected_max_revenue += int(recipe.get("price", 0)) * count
		var ing_map: Dictionary = recipe.get("ingredients", {})
		for ing_key in ing_map.keys():
			var key_str: String = str(ing_key)
			required[key_str] = int(required.get(key_str, 0)) + int(ing_map[ing_key]) * count

	var over_capacity: bool = used_minutes > capacity_minutes
	if over_capacity:
		errors.append("超出厨房日产能（需要 %d min / 上限 %d min）" % [used_minutes, capacity_minutes])

	var shortages: Dictionary = {}
	for ing_key in required.keys():
		var need: int = int(required[ing_key])
		var have: int = int(demo.ingredient.get(ing_key, 0))
		if need > have:
			shortages[ing_key] = need - have
			errors.append("食材不足：%s 需要 %d，当前仅有 %d" % [_ingredient_label(ing_key), need, have])

	return {
		"valid": errors.is_empty(),
		"total_dishes": total_dishes,
		"used_minutes": used_minutes,
		"capacity_minutes": capacity_minutes,
		"idle_minutes": maxi(0, capacity_minutes - used_minutes),
		"over_capacity": over_capacity,
		"required_ingredients": required,
		"shortages": shortages,
		"projected_max_revenue": projected_max_revenue,
		"errors": errors,
	}


static func harvest_garden(demo: DemoState) -> Dictionary:
	if demo.garden_harvested:
		return {
			"harvested": false,
			"added": {"veg_a": 0, "veg_b": 0, "veg_c": 0},
			"overflow": 0,
			"message": "本批魔法菜园已收获完毕",
		}
	var added: Dictionary = {"veg_a": 0, "veg_b": 0, "veg_c": 0}
	var overflow: int = 0
	var remaining_space: int = maxi(0, demo.veg_capacity - demo.get_total_veg())
	for veg_key in ["veg_a", "veg_b", "veg_c"]:
		var amount: int = int(demo.garden_crop.get(veg_key, 0))
		var take: int = mini(amount, remaining_space)
		demo.ingredient[veg_key] = int(demo.ingredient.get(veg_key, 0)) + take
		added[veg_key] = take
		remaining_space -= take
		overflow += maxi(0, amount - take)
		demo.garden_crop[veg_key] = 0
	demo.garden_harvested = true
	return {
		"harvested": true,
		"added": added,
		"overflow": overflow,
		"message": "收获入库：蔬菜 A +%d / B +%d / C +%d" % [
			int(added["veg_a"]),
			int(added["veg_b"]),
			int(added["veg_c"]),
		],
	}


static func settle_day(
	demo: DemoState,
	plan: Dictionary,
	demo_cfg: Dictionary,
	rng: RandomNumberGenerator = null,
	forced_demand: int = -1,
	forced_raw_demand: float = -1.0
) -> Dictionary:
	var check: Dictionary = validate_daily_plan(demo, plan, demo_cfg)
	if not bool(check["valid"]):
		return {
			"ok": false,
			"errors": check["errors"],
		}

	var recipes: Dictionary = demo_cfg.get("recipes", {})
	var rules: Dictionary = demo_cfg.get("reputation_rules", {})
	var kitchen_cfg: Dictionary = demo_cfg.get("kitchen", {})

	# 1. 扣除计划单对应食材
	var required: Dictionary = check["required_ingredients"]
	for ing_key in required.keys():
		var k_str: String = str(ing_key)
		demo.ingredient[k_str] = maxi(0, int(demo.ingredient.get(k_str, 0)) - int(required[ing_key]))

	# 2. 确定当日需求份数
	var rolled: Dictionary = roll_daily_demand(demo, demo_cfg, rng)
	var demand: int = forced_demand if forced_demand >= 0 else int(rolled["demand"])
	var raw_demand: float = forced_raw_demand if forced_raw_demand >= 0.0 else float(rolled["raw_demand"])
	var guests: float = float(rolled["guests"])

	# 3. 计算实际售出与收入（若多种菜品溢出，按单价从高到低优先售出）
	var planned_total: int = int(check["total_dishes"])
	var served_total: int = mini(planned_total, demand)
	var wasted_total: int = maxi(0, planned_total - demand)

	var dish_entries: Array[Dictionary] = []
	for raw_id in plan.keys():
		var dish_id: String = str(raw_id)
		var qty: int = int(plan[raw_id])
		if qty <= 0 or not recipes.has(dish_id):
			continue
		var r: Dictionary = recipes[dish_id]
		dish_entries.append({
			"id": dish_id,
			"count": qty,
			"price": int(r.get("price", 0)),
		})
	dish_entries.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return int(a["price"]) > int(b["price"])
	)

	var remain_to_serve: int = served_total
	var revenue: int = 0
	var sold_breakdown: Dictionary = {}
	for entry in dish_entries:
		var sold: int = mini(int(entry["count"]), remain_to_serve)
		sold_breakdown[str(entry["id"])] = sold
		revenue += sold * int(entry["price"])
		remain_to_serve -= sold

	# 4. 计算满足率与风评变动
	var denom_mode: String = str(rules.get("satisfaction_denominator_mode", "int_demand"))
	var denom: float = raw_demand if denom_mode == "raw_float_demand" else float(demand)
	var satisfaction: float = 1.0 if denom <= 0.0 else minf(float(served_total) / denom, 1.0)
	var k_val: float = float(rules.get("k", 1.5))
	var s0_val: float = float(rules.get("s0", 0.9))
	var delta_reputation: float = k_val * (satisfaction - s0_val)
	var death_triggered: bool = false
	if bool(rules.get("midnight_death_check_enabled", false)) and served_total > 0:
		var death_rng: RandomNumberGenerator = rng
		if death_rng == null:
			death_rng = RandomNumberGenerator.new()
			death_rng.randomize()
		if death_rng.randf() < float(rules.get("midnight_death_chance", 0.05)):
			death_triggered = true
			delta_reputation += float(rules.get("midnight_death_reputation_penalty", -0.3))

	var rep_before: float = demo.reputation
	var min_rep: float = float(rules.get("min_reputation", 0.0))
	var max_rep: float = float(rules.get("max_reputation", 100.0))
	demo.reputation = clampf(rep_before + delta_reputation, min_rep, max_rep)

	# 5. 更新资金、行动力与日报
	demo.gold += revenue
	demo.week_income += revenue
	var ap_cost: int = int(kitchen_cfg.get("daily_action_point_cost", 2))
	demo.action_point = maxi(0, demo.action_point - ap_cost)
	demo.daily_plan = plan.duplicate(true)

	var report: Dictionary = {
		"ok": true,
		"day": demo.day,
		"guests": guests,
		"demand": demand,
		"raw_demand": raw_demand,
		"planned_total": planned_total,
		"served_total": served_total,
		"wasted_total": wasted_total,
		"used_minutes": int(check["used_minutes"]),
		"capacity_minutes": int(check["capacity_minutes"]),
		"idle_minutes": int(check["idle_minutes"]),
		"revenue": revenue,
		"sold_breakdown": sold_breakdown,
		"satisfaction": satisfaction,
		"reputation_before": rep_before,
		"delta_reputation": delta_reputation,
		"reputation_after": demo.reputation,
		"death_triggered": death_triggered,
	}
	demo.day_logs.append(report.duplicate(true))
	return report


static func build_auto_daily_plan(demo: DemoState, demo_cfg: Dictionary) -> Dictionary:
	var est: Dictionary = estimate_daily_demand(demo, demo_cfg)
	var target: int = int(est["expected_demand"])
	var remaining_need: int = target
	var capacity_minutes: int = calc_daily_capacity_minutes(demo, demo_cfg)
	var remaining_minutes: int = capacity_minutes
	var available: Dictionary = demo.ingredient.duplicate(true)
	var recipes: Dictionary = demo_cfg.get("recipes", {})

	var plan: Dictionary = {}
	var planned_total: int = 0
	for dish_id in demo.menu:
		plan[dish_id] = 0
		if remaining_need <= 0 or not recipes.has(dish_id):
			continue
		var recipe: Dictionary = recipes[dish_id]
		var cook_min: int = int(recipe.get("cook_minutes", 0))
		var max_count: int = remaining_need
		if cook_min > 0:
			max_count = mini(max_count, remaining_minutes / cook_min)

		var ing_map: Dictionary = recipe.get("ingredients", {})
		for raw_key in ing_map.keys():
			var ing_key: String = str(raw_key)
			var per_dish: int = int(ing_map[raw_key])
			if per_dish <= 0:
				continue
			var have: int = int(available.get(ing_key, 0))
			max_count = mini(max_count, have / per_dish)

		max_count = maxi(0, max_count)
		if max_count <= 0:
			continue

		plan[dish_id] = max_count
		planned_total += max_count
		remaining_need -= max_count
		remaining_minutes -= max_count * cook_min
		for raw_key in ing_map.keys():
			var ing_key: String = str(raw_key)
			var per_dish: int = int(ing_map[raw_key])
			if per_dish <= 0:
				continue
			available[ing_key] = maxi(0, int(available.get(ing_key, 0)) - max_count * per_dish)

	return {
		"plan": plan,
		"target_demand": target,
		"planned_total": planned_total,
		"used_minutes": capacity_minutes - remaining_minutes,
	}


static func settle_week(demo: DemoState) -> Dictionary:
	var wage: int = demo.get_total_weekly_wage()
	if not demo.week_settled:
		demo.gold -= wage
		demo.week_expense += wage
		demo.week_settled = true
	return {
		"week": demo.week,
		"week_income": demo.week_income,
		"week_expense": demo.week_expense,
		"weekly_wage": wage,
		"net_profit": demo.week_income - demo.week_expense,
		"gold_after": demo.gold,
		"reputation_after": demo.reputation,
		"days_completed": demo.day_logs.size(),
	}


static func _ingredient_label(ing_key: String) -> String:
	match ing_key:
		"meat":
			return "肉"
		"seasoning":
			return "调料"
		"veg_a":
			return "蔬菜 A"
		"veg_b":
			return "蔬菜 B"
		"veg_c":
			return "蔬菜 C"
		_:
			return ing_key
