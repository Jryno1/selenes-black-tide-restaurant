class_name TestDemoRules
extends RefCounted
## 经营规则层自动测试：对数 docs/10-design/W1数值清单.md 与 系统-经营供给.md。

const DataLoaderScript: Script = preload("res://flow/data_loader.gd")

var failures: Array[String] = []
var passed: int = 0


func run_all() -> Dictionary:
	failures.clear()
	passed = 0

	_test_w1_and_w2_capacity()
	_test_w1_demand_and_garden_harvest()
	_test_plan_validation()
	_test_auto_daily_plan()
	_test_reputation_verification_table()
	_test_w1_full_week_ledger()

	return {
		"passed": passed,
		"failed": failures.size(),
		"failures": failures.duplicate(),
	}


func _assert_true(cond: bool, message: String) -> void:
	if cond:
		passed += 1
	else:
		failures.append("FAIL: %s" % message)


func _assert_eq(actual: Variant, expected: Variant, message: String) -> void:
	if actual == expected:
		passed += 1
	else:
		failures.append("FAIL: %s（期望 %s，实际 %s）" % [message, str(expected), str(actual)])


func _assert_approx(actual: float, expected: float, eps: float, message: String) -> void:
	if absf(actual - expected) <= eps:
		passed += 1
	else:
		failures.append("FAIL: %s（期望 %.4f ± %.4f，实际 %.4f）" % [message, expected, eps, actual])


func _make_w1_demo() -> DemoState:
	var init_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/w1_initial.json")
	var demo: DemoState = DemoState.new()
	demo.apply_initial_config(init_cfg)
	demo.day = 1
	return demo


func _test_w1_and_w2_capacity() -> void:
	var demo_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/demo_config.json")
	var demo: DemoState = _make_w1_demo()

	# W1 算例：1 灶 × 厨师长（×2, 8h）= 960 min
	var cap_w1: int = DemoRules.calc_daily_capacity_minutes(demo, demo_cfg)
	_assert_eq(cap_w1, 960, "W1 日产能应严格为 960 min")

	# 一灶一人验证：再加一名厨师但不扩灶台，产能仍为 960 min
	demo.staff.append({
		"id": "chef_2",
		"name": "新雇员",
		"role": "chef",
		"staff_multiplier": 1.5,
		"business_hours": 8,
		"weekly_wage": 1500,
	})
	_assert_eq(DemoRules.calc_daily_capacity_minutes(demo, demo_cfg), 960, "一灶一人上限截断应维持 960 min")

	# W2 算例：2 灶，厨师长 ×2 + 新雇员 ×1.5，各 8h -> (16 + 12) * 60 = 1680 min（走加法非连乘）
	demo.stove_slot = 2
	_assert_eq(DemoRules.calc_daily_capacity_minutes(demo, demo_cfg), 1680, "W2 两灶加法产能应为 1680 min")


func _test_w1_demand_and_garden_harvest() -> void:
	var demo_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/demo_config.json")
	var demo: DemoState = _make_w1_demo()

	var est: Dictionary = DemoRules.estimate_daily_demand(demo, demo_cfg)
	_assert_approx(float(est["guests"]), 9.0, 0.001, "W1 初始来客数应为 9.0 人")
	_assert_eq(int(est["expected_demand"]), 22, "W1 每日预期需求应为 22 份（floor(9 * 2.5)）")
	_assert_eq(int(est["min_demand"]), 18, "W1 每日最低需求应为 18 份")
	_assert_eq(int(est["max_demand"]), 27, "W1 每日最高需求应为 27 份")

	# 菜园一键收获
	var h1: Dictionary = DemoRules.harvest_garden(demo)
	_assert_true(bool(h1["harvested"]), "首次菜园收获应成功")
	_assert_eq(int(demo.ingredient["veg_a"]), 150, "收获后蔬菜 A 应为 150")
	_assert_eq(int(demo.ingredient["veg_b"]), 100, "收获后蔬菜 B 应为 100")
	_assert_eq(int(demo.ingredient["veg_c"]), 50, "收获后蔬菜 C 应为 50")
	_assert_eq(demo.get_total_veg(), 300, "收获后地窖总蔬菜应为 300")

	var h2: Dictionary = DemoRules.harvest_garden(demo)
	_assert_true(not bool(h2["harvested"]), "菜园不可重复收获")


func _test_plan_validation() -> void:
	var demo_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/demo_config.json")
	var demo: DemoState = _make_w1_demo()
	DemoRules.harvest_garden(demo)
	demo.ingredient["meat"] = 160
	demo.ingredient["seasoning"] = 10

	# 合法计划：22 份菜 A = 660min，闲置 300min
	var ok_check: Dictionary = DemoRules.validate_daily_plan(demo, {"dish_a": 22, "dish_b": 0}, demo_cfg)
	_assert_true(bool(ok_check["valid"]), "22 份菜 A 应通过校验")
	_assert_eq(int(ok_check["used_minutes"]), 660, "22 份菜 A 耗时应为 660 min")
	_assert_eq(int(ok_check["idle_minutes"]), 300, "22 份菜 A 闲置应为 300 min")

	# 超产能：33 份菜 A = 990min > 960min
	var over_cap: Dictionary = DemoRules.validate_daily_plan(demo, {"dish_a": 33}, demo_cfg)
	_assert_true(not bool(over_cap["valid"]), "33 份菜 A 应因超产能被拦下")
	_assert_true(bool(over_cap["over_capacity"]), "over_capacity 应为 true")

	# 缺调料：11 份菜 B 需 11 调料（仅有 10）
	var short_ing: Dictionary = DemoRules.validate_daily_plan(demo, {"dish_b": 11}, demo_cfg)
	_assert_true(not bool(short_ing["valid"]), "调料不足时计划单应被拦下")
	_assert_eq(int((short_ing["shortages"] as Dictionary).get("seasoning", 0)), 1, "应精准报出缺 1 份调料")


func _test_auto_daily_plan() -> void:
	var demo_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/demo_config.json")

	# 1. W1 第 7 天常见场景：肉 22、蔬菜 A 仅剩 18、蔬菜 B 100、调料 20 -> 自动配 18 菜 A + 4 菜 B = 22 份
	var demo1: DemoState = _make_w1_demo()
	demo1.ingredient["meat"] = 22
	demo1.ingredient["veg_a"] = 18
	demo1.ingredient["veg_b"] = 100
	demo1.ingredient["seasoning"] = 20
	var res1: Dictionary = DemoRules.build_auto_daily_plan(demo1, demo_cfg)
	var plan1: Dictionary = res1["plan"]
	_assert_eq(int(res1["target_demand"]), 22, "W1 自动配菜目标需求应为 22")
	_assert_eq(int(plan1["dish_a"]), 18, "蔬菜 A 仅 18 时应配 18 份菜 A")
	_assert_eq(int(plan1["dish_b"]), 4, "余下 4 份应自动由菜 B 补齐")
	_assert_eq(int(res1["used_minutes"]), 18 * 30 + 4 * 50, "总耗时应为 740 min")
	var valid1: Dictionary = DemoRules.validate_daily_plan(demo1, plan1, demo_cfg)
	_assert_true(bool(valid1["valid"]), "自动生成的计划单必须通过校验")

	# 2. 多单位用量配方校验：绝不能假设每样食材只消耗 1 份
	var custom_cfg: Dictionary = demo_cfg.duplicate(true)
	custom_cfg["recipes"] = {
		"dish_a": {
			"id": "dish_a",
			"cook_minutes": 30,
			"price": 100,
			"ingredients": {"meat": 2, "veg_a": 3},
		},
		"dish_b": {
			"id": "dish_b",
			"cook_minutes": 50,
			"price": 300,
			"ingredients": {"meat": 2, "veg_b": 2},
		},
	}
	var demo2: DemoState = _make_w1_demo()
	demo2.ingredient["meat"] = 10
	demo2.ingredient["veg_a"] = 11
	demo2.ingredient["veg_b"] = 10
	# dish_a 受 veg_a 限制：11 / 3 = 3 份，耗肉 6（剩肉 4）、耗 veg_a 9（剩 2）
	# dish_b 受剩余肉限制：4 / 2 = 2 份（veg_b 10 / 2 = 5 够用）
	var res2: Dictionary = DemoRules.build_auto_daily_plan(demo2, custom_cfg)
	var plan2: Dictionary = res2["plan"]
	_assert_eq(int(plan2["dish_a"]), 3, "多单位配方 dish_a(肉2+菜A3) 在 10肉/11菜A 下应配 3 份")
	_assert_eq(int(plan2["dish_b"]), 2, "扣除 6 肉后剩 4 肉，dish_b(肉2+菜B2) 应配 2 份")
	_assert_eq(int(res2["planned_total"]), 5, "多单位配方总配菜应为 5 份")
	var valid2: Dictionary = DemoRules.validate_daily_plan(demo2, plan2, custom_cfg)
	_assert_true(bool(valid2["valid"]), "多单位配方自动配菜必须通过校验")


func _test_reputation_verification_table() -> void:
	var demo_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/demo_config.json")

	# 1. 产能不足（供 32 / 需 60）：s = 32/60 ≈ 0.5333，Δ风评 = 1.5*(32/60 - 0.9) = -0.55
	var d1: DemoState = _make_w1_demo()
	d1.ingredient["meat"] = 100
	d1.ingredient["veg_a"] = 100
	var r1: Dictionary = DemoRules.settle_day(d1, {"dish_a": 32}, demo_cfg, null, 60, 60.0)
	_assert_true(bool(r1["ok"]), "算例1 应结算成功")
	_assert_approx(float(r1["satisfaction"]), 32.0 / 60.0, 0.0001, "供 32/需 60 满足率")
	_assert_approx(float(r1["delta_reputation"]), -0.55, 0.001, "供 32/需 60 风评变动 -0.55")

	# 2. 刚好及格（供 54 / 需 60）：需要足够产能，临时给 2 灶（3 灶 = 2544min 放得下 60~80 份）
	var d2: DemoState = _make_w1_demo()
	d2.stove_slot = 3
	d2.staff.append({"id": "c2", "role": "chef", "staff_multiplier": 2.0, "business_hours": 8, "weekly_wage": 0})
	d2.staff.append({"id": "c3", "role": "chef", "staff_multiplier": 2.0, "business_hours": 8, "weekly_wage": 0})
	d2.ingredient["meat"] = 200
	d2.ingredient["veg_a"] = 200
	var r2: Dictionary = DemoRules.settle_day(d2, {"dish_a": 54}, demo_cfg, null, 60, 60.0)
	_assert_approx(float(r2["satisfaction"]), 0.90, 0.0001, "供 54/需 60 满足率 = 0.90")
	_assert_approx(float(r2["delta_reputation"]), 0.0, 0.0001, "供 54/需 60 风评不动 = 0.0")

	# 3. 满座喂饱（供 60 / 需 60）：s = 1.0, Δ风评 = +0.15
	d2.reputation = 30.0
	var r3: Dictionary = DemoRules.settle_day(d2, {"dish_a": 60}, demo_cfg, null, 60, 60.0)
	_assert_approx(float(r3["satisfaction"]), 1.0, 0.0001, "供 60/需 60 满足率 = 1.0")
	_assert_approx(float(r3["delta_reputation"]), 0.15, 0.0001, "供 60/需 60 风评 +0.15")

	# 4. 多做（供 80 / 需 60）：s 封顶 1.0, Δ风评 = +0.15，收入只算 60 份（6000￥），多做 20 份浪费
	d2.reputation = 30.0
	d2.ingredient["meat"] = 200
	d2.ingredient["veg_a"] = 200
	var r4: Dictionary = DemoRules.settle_day(d2, {"dish_a": 80}, demo_cfg, null, 60, 60.0)
	_assert_eq(int(r4["served_total"]), 60, "多做时实际端出应封顶为需求 60")
	_assert_eq(int(r4["wasted_total"]), 20, "多做 20 份应计入剩菜浪费")
	_assert_eq(int(r4["revenue"]), 6000, "多做的 20 份不应产生收入，收入应为 6000")
	_assert_approx(float(r4["delta_reputation"]), 0.15, 0.0001, "多做时风评封顶 +0.15")

	# 5. 断粮（供 0 / 需 22）：s = 0.0, Δ风评 = -1.35
	var d5: DemoState = _make_w1_demo()
	var r5: Dictionary = DemoRules.settle_day(d5, {"dish_a": 0}, demo_cfg, null, 22, 22.5)
	_assert_approx(float(r5["delta_reputation"]), -1.35, 0.0001, "断粮一天风评应扣 -1.35")


func _test_w1_full_week_ledger() -> void:
	var demo_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/demo_config.json")
	var demo: DemoState = _make_w1_demo()
	demo.ingredient["meat"] = 170
	demo.ingredient["veg_a"] = 154

	for day_num in range(1, 8):
		demo.day = day_num
		var res: Dictionary = DemoRules.settle_day(demo, {"dish_a": 22}, demo_cfg, null, 22, 22.5)
		_assert_true(bool(res["ok"]), "W1 第 %d 天结算应成功" % day_num)
		_assert_eq(int(res["revenue"]), 2200, "W1 第 %d 天收入应为 2200" % day_num)

	var week_res: Dictionary = DemoRules.settle_week(demo)
	_assert_eq(int(week_res["week_income"]), 15400, "W1 一周总收入应为 15400")
	_assert_eq(int(week_res["weekly_wage"]), 2000, "W1 厨师长周薪应为 2000")
	_assert_eq(int(week_res["net_profit"]), 13400, "W1 周净利应为 13400")
	_assert_eq(int(week_res["gold_after"]), 16400, "3000 初始 + 13400 净利 = 16400")
	_assert_eq(int(demo.ingredient["meat"]), 16, "170 肉消耗 154 应剩 16")
	# 防重复扣薪
	var week_res_again: Dictionary = DemoRules.settle_week(demo)
	_assert_eq(int(week_res_again["gold_after"]), 16400, "重复调用 settle_week 不应二次扣薪")
