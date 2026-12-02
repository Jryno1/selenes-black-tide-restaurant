class_name TestRunRules
extends RefCounted
## 肉鸽规则层自动测试：纵式分叉地图、角色 1 战斗（四堆牌/体力/格挡/状态/能力/意图）、掉落深度系数与 W1 154 保底。

const DataLoaderScript: Script = preload("res://flow/data_loader.gd")

var failures: Array[String] = []
var passed: int = 0


func run_all() -> Dictionary:
	failures.clear()
	passed = 0

	_test_map_generation_invariants()
	_test_combat_damage_block_and_statuses()
	_test_combat_piles_powers_and_exhaust()
	_test_combat_stamina_retreat_and_boss_reward()
	_test_loot_depth_and_w1_floor()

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


func _make_run_state() -> RunState:
	var init_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/w1_initial.json")
	var cards_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/cards_char1.json")
	var run: RunState = RunState.new()
	run.apply_initial_config(init_cfg, cards_cfg)
	return run


func _test_map_generation_invariants() -> void:
	var d_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/dungeon_config.json")
	for seed_val in range(1, 21):
		var rng: RandomNumberGenerator = RandomNumberGenerator.new()
		rng.seed = seed_val
		var rows: Array = DungeonMapGen.generate_block(0, d_cfg, rng)
		_assert_eq(rows.size(), 7, "种子 %d: 每 Block 应为 7 层" % seed_val)

		var elite_count: int = 0
		var boss_count: int = 0
		for r in range(rows.size()):
			var row: Array = rows[r]
			_assert_true(row.size() >= 2 and row.size() <= 3, "种子 %d 第 %d 层节点数应在 2~3" % [seed_val, r + 1])
			var shop_in_row: int = 0
			for c in range(row.size()):
				var node: Dictionary = row[c]
				var t: String = str(node["type"])
				if t == "elite":
					elite_count += 1
				elif t == "boss":
					boss_count += 1
				elif t == "shop":
					shop_in_row += 1
				if r < rows.size() - 1:
					var next_cols: Array = node["next_cols"]
					_assert_true(not next_cols.is_empty(), "种子 %d 节点 (%d,%d) 不应无出边" % [seed_val, r, c])
					for raw_nc in next_cols:
						var nc: int = int(raw_nc)
						_assert_true(abs(nc - c) <= 1, "种子 %d 连边 (%d,%d)->%d 仅允许相邻列" % [seed_val, r, c, nc])
			if r == 0:
				_assert_eq(shop_in_row, 0, "种子 %d 第 1 层不出商店" % seed_val)
			_assert_true(shop_in_row <= 1, "种子 %d 同层最多 1 个商店" % seed_val)

		_assert_eq(elite_count, 1, "种子 %d 每 7 层必出 1 个精英" % seed_val)
		_assert_eq(boss_count, 1, "种子 %d 每 7 层必出 1 个 Boss" % seed_val)
		# 第 7 层必须包含 Boss 且可绕开
		var last_row: Array = rows[6]
		var last_has_boss: bool = false
		var last_has_non_boss: bool = false
		for n in last_row:
			if str((n as Dictionary)["type"]) == "boss":
				last_has_boss = true
			else:
				last_has_non_boss = true
		_assert_true(last_has_boss and last_has_non_boss, "种子 %d 第 7 层应有 Boss 且可绕开" % seed_val)
		_assert_true(DungeonMapGen.has_safe_bypass_path(rows), "种子 %d 必须存在绕开精英和 Boss 的完整相邻列路径" % seed_val)


func _test_combat_damage_block_and_statuses() -> void:
	var cards_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/cards_char1.json")
	var enemies_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/enemies_map1.json")
	var run: RunState = _make_run_state()
	var rng: RandomNumberGenerator = RandomNumberGenerator.new()
	rng.seed = 42

	var engine: CombatEngine = CombatEngine.new()
	engine.setup(run, cards_cfg, enemies_cfg, rng)
	engine.start_battle("weak", 0, 0, "enemy_1") # 敌怪 1: 50 HP, 首回合意图攻击 16

	_assert_eq(engine.hand.size(), 6, "角色 1 首回合应抽 6 张牌")
	_assert_eq(engine.draw_pile.size(), 3, "9 张起手卡抽 6 后抽牌堆应剩 3 张")

	# 精准构造手牌测试：力量 +2、怒气 +5、打击(6)、敏捷 +4、防御(5)、招架(8 + 反弹)
	engine.hand = ["workout", "enrage", "strike", "focus", "defend", "parry"]
	var stamina_before: int = run.stamina

	# 打出锻炼（2体）：力量 +2
	var r1: Dictionary = engine.play_card(0, 0)
	_assert_true(bool(r1["ok"]), "打出锻炼成功")
	_assert_eq(run.strength, 2, "力量应变为 2")
	_assert_eq(run.stamina, stamina_before - 2, "体力扣 2")

	# 打出激怒（1体）：怒气 +5
	engine.play_card(0, 0)
	_assert_eq(run.rage, 5, "怒气应变为 5")

	# 打出打击（1体）：6 + 力量2 + 怒气5 = 13 伤，且怒气清零
	engine.play_card(0, 0)
	_assert_eq(int(engine.enemies[0]["hp"]), 37, "敌怪 1 血量应从 50 扣 13 变为 37")
	_assert_eq(run.rage, 0, "攻击后怒气应清零")

	# 打出凝神（2体）：敏捷 +4
	engine.play_card(0, 0)
	_assert_eq(run.dexterity, 4, "敏捷应变为 4")

	# 打出防御（1体）：5 + 敏捷4 = 9 格挡，且敏捷清零
	engine.play_card(0, 0)
	_assert_eq(run.block, 9, "防御 + 敏捷应得 9 格挡")
	_assert_eq(run.dexterity, 0, "格挡后敏捷应清零")

	# 打出招架（2体）：+8 格挡（总 17），开启本回合反弹
	engine.play_card(0, 0)
	_assert_eq(run.block, 17, "总格挡应为 17")

	# 结束回合：敌怪 1 攻击 16 -> 全被 17 格挡吸收（0 掉血），招架反弹 16 伤 -> 敌怪 37 - 16 = 21
	var st: String = engine.end_player_turn()
	_assert_eq(st, "ongoing", "战斗继续进行")
	_assert_eq(run.hp, 50, "17 格挡应完全吸收敌怪 16 点攻击")
	_assert_eq(int(engine.enemies[0]["hp"]), 21, "招架应反弹 16 点伤害使敌怪剩 21 血")
	_assert_eq(run.block, 0, "下回合开始时格挡应清空")


func _test_combat_piles_powers_and_exhaust() -> void:
	var cards_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/cards_char1.json")
	var enemies_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/enemies_map1.json")
	var run: RunState = _make_run_state()
	run.deck.append("save_energy")
	run.deck.append("pierce_bleed")
	run.deck.append("double_cast")

	var rng: RandomNumberGenerator = RandomNumberGenerator.new()
	rng.seed = 7
	var engine: CombatEngine = CombatEngine.new()
	engine.setup(run, cards_cfg, enemies_cfg, rng)
	engine.start_battle("weak", 0, 0, "enemy_1")

	engine.hand = ["save_energy", "pierce_bleed", "double_cast", "heavy_strike"]
	# 打出省力（2体，能力牌进消耗堆）
	engine.play_card(0, 0)
	_assert_true(engine.exhaust_pile.has("save_energy"), "能力牌省力打出后应进入消耗堆")
	# 有省力后：3体卡刺伤变为 floor(3*0.75)=2体，4体卡重击变为 3体，1体卡变为 0体
	_assert_eq(engine.get_card_cost("pierce_bleed"), 2, "省力后 3 体卡应降至 2 体")
	_assert_eq(engine.get_card_cost("heavy_strike"), 3, "省力后 4 体卡应降至 3 体")
	_assert_eq(engine.get_card_cost("strike"), 0, "省力后 1 体卡应降至 0 体")

	# 打出刺伤（2体）
	engine.play_card(0, 0)
	_assert_true(engine.exhaust_pile.has("pierce_bleed"), "刺伤进入消耗堆")

	# 打出双重释放 -> 重击（20 伤触发 1 流血 -> 第二击 20+1=21 伤 -> 共 41 伤，敌怪 50->9）
	engine.play_card(0, 0)
	engine.play_card(0, 0)
	_assert_eq(int(engine.enemies[0]["hp"]), 9, "双重释放+重击+刺伤应对 50 血敌怪打剩 9 血")
	_assert_eq(int(engine.enemies[0]["bleed"]), 1, "第二击后敌怪仍应挂有 1 层流血")

	# 开新战斗时消耗堆应重置，deck 全部回到抽牌堆
	engine.start_battle("weak", 0, 0, "enemy_1")
	_assert_eq(engine.exhaust_pile.size(), 0, "新战斗开始时消耗堆应清空重置")
	_assert_eq(engine.draw_pile.size() + engine.hand.size(), run.deck.size(), "新战斗总牌数应等于完整卡组")


func _test_combat_stamina_retreat_and_boss_reward() -> void:
	var cards_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/cards_char1.json")
	var enemies_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/enemies_map1.json")
	var run: RunState = _make_run_state()
	run.stamina = 1

	var rng: RandomNumberGenerator = RandomNumberGenerator.new()
	rng.seed = 99
	var engine: CombatEngine = CombatEngine.new()
	engine.setup(run, cards_cfg, enemies_cfg, rng)
	engine.start_battle("weak", 0, 0, "enemy_1")

	engine.hand = ["strike"]
	var res: Dictionary = engine.play_card(0, 0)
	_assert_eq(run.stamina, 0, "打出 1 体牌后体力归零")
	_assert_eq(str(res["status"]), "retreat", "体力归零且敌人未清空应触发 retreat")

	# Boss 战利品必出金卡校验
	var boss_picks: Array[String] = CombatEngine.roll_reward_cards(cards_cfg, 6, true, rng)
	_assert_eq(boss_picks.size(), 3, "Boss 战利品应提供 3 张候选卡")
	var cards_dict: Dictionary = cards_cfg.get("cards", {})
	for cid in boss_picks:
		_assert_eq(str((cards_dict[cid] as Dictionary).get("rarity", "")), "gold", "Boss 战利品 %s 必为金卡" % cid)


func _test_loot_depth_and_w1_floor() -> void:
	var init_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/w1_initial.json")
	var d_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/dungeon_config.json")
	var rng: RandomNumberGenerator = RandomNumberGenerator.new()
	rng.seed = 123

	# 深度系数核对
	_assert_approx(DungeonLoot.get_depth_multiplier(1, d_cfg), 1.0, 0.001, "第 1 层系数 1.0")
	_assert_approx(DungeonLoot.get_depth_multiplier(7, d_cfg), 1.0, 0.001, "第 7 层系数 1.0")
	_assert_approx(DungeonLoot.get_depth_multiplier(8, d_cfg), 1.4, 0.001, "第 8 层系数 1.4")
	_assert_approx(DungeonLoot.get_depth_multiplier(15, d_cfg), 1.8, 0.001, "第 15 层系数 1.8")

	# 自洽校验：旧直线（弱 弱 弱 三 强 精 Boss）1~7 层累加 = 180 肉 / 56 调料
	var line: Array[String] = ["weak", "weak", "weak", "trio", "strong", "elite", "boss"]
	var sum_meat: int = 0
	var sum_seas: int = 0
	for i in range(line.size()):
		var drop: Dictionary = DungeonLoot.roll_node_drop(line[i], i + 1, d_cfg, rng)
		sum_meat += int(drop["meat"])
		sum_seas += int(drop["seasoning"])
	_assert_eq(sum_meat, 180, "1~7 层标准直线总掉肉应为 180")
	_assert_eq(sum_seas, 56, "1~7 层标准直线总掉调料应为 56")

	# 第 8 层强怪（25 * 1.4 = 35 肉）
	var deep_drop: Dictionary = DungeonLoot.roll_node_drop("strong", 8, d_cfg, rng)
	_assert_eq(int(deep_drop["meat"]), 35, "第 8 层强怪掉肉 25×1.4 = 35")

	# W1 保底：不足 154 补到 154
	var demo1: DemoState = DemoState.new()
	demo1.apply_initial_config(init_cfg)
	var run1: RunState = _make_run_state()
	run1.loot["meat"] = 80
	run1.loot["seasoning"] = 20
	var sum1: Dictionary = DungeonLoot.finalize_run_to_cellar(demo1, run1, d_cfg, false, "撤离")
	_assert_true(bool(sum1["floor_applied"]), "W1 带回 80 肉应触发保底")
	_assert_eq(int(sum1["floor_bonus"]), 74, "W1 保底应补 74 肉")
	_assert_eq(int(demo1.ingredient["meat"]), 154, "W1 保底入窖后肉应为 154")
	_assert_eq(int(demo1.ingredient["seasoning"]), 20, "调料原样入窖 20")
	_assert_eq(demo1.action_point, 13, "完成周初肉鸽后行动力应由 14 减至 13")

	# W1 超过 154 不触发保底
	var demo2: DemoState = DemoState.new()
	demo2.apply_initial_config(init_cfg)
	var run2: RunState = _make_run_state()
	run2.loot["meat"] = 175
	var sum2: Dictionary = DungeonLoot.finalize_run_to_cellar(demo2, run2, d_cfg, false, "撤离")
	_assert_true(not bool(sum2["floor_applied"]), "W1 带回 175 肉不应触发保底")
	_assert_eq(int(demo2.ingredient["meat"]), 175, "W1 带回 175 肉全部入窖")

	# W2 起取消保底
	var demo3: DemoState = DemoState.new()
	demo3.apply_initial_config(init_cfg)
	demo3.week = 2
	var run3: RunState = _make_run_state()
	run3.loot["meat"] = 80
	var sum3: Dictionary = DungeonLoot.finalize_run_to_cellar(demo3, run3, d_cfg, false, "撤离")
	_assert_true(not bool(sum3["floor_applied"]), "W2 不再享受保底")
	_assert_eq(int(demo3.ingredient["meat"]), 80, "W2 带回 80 肉应保持 80")
