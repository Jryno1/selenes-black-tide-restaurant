extends Node
## 带完整 Autoload 环境的集成测试入口场景。
## 运行方式：
##   godot_console --headless --path alvinczq7-cell/prototype-w1 res://tests/test_runner.tscn

const RunnerScript: Script = preload("res://tests/test_runner.gd")


func _ready() -> void:
	# 当本节点作为 current_scene 启动时，挂载一个常驻副本到 /root，
	# 防止 SceneRouter.go_to() 调用 change_scene_to_file() 销毁当前场景时中断测试流程。
	if get_tree().current_scene == self:
		var runner: Node = RunnerScript.new()
		runner.name = "HeadlessTestWorker"
		get_tree().root.call_deferred("add_child", runner)
		return
	call_deferred("_run")


func _run() -> void:
	var suite: TestSkeleton = TestSkeleton.new()
	var result: Dictionary = suite.run_all(true)
	var passed: int = int(result.get("passed", 0))
	var failed: int = int(result.get("failed", 0))

	var demo_suite: TestDemoRules = TestDemoRules.new()
	var demo_res: Dictionary = demo_suite.run_all()
	passed += int(demo_res.get("passed", 0))
	failed += int(demo_res.get("failed", 0))

	var run_suite: TestRunRules = TestRunRules.new()
	var run_res: Dictionary = run_suite.run_all()
	passed += int(run_res.get("passed", 0))
	failed += int(run_res.get("failed", 0))

	print("========================================")
	print(" prototype-w1 完整环境集成测试")
	print("========================================")
	print("[TestSkeleton + TestDemoRules + TestRunRules + SceneInstantiate] 通过: %d, 失败: %d" % [passed, failed])
	for msg in result.get("failures", []):
		printerr("  ", msg)
	for msg in demo_res.get("failures", []):
		printerr("  ", msg)
	for msg in run_res.get("failures", []):
		printerr("  ", msg)

	# 验证运行时通过 SceneRouter 遍历全部 5 个核心场景
	var route_ok: bool = true
	var route_sequence: Array[String] = [
		SceneRouter.KEY_DUNGEON_MAP,
		SceneRouter.KEY_DUNGEON_BATTLE,
		SceneRouter.KEY_RESTAURANT_HUB,
		SceneRouter.KEY_WEEK_SUMMARY,
		SceneRouter.KEY_TITLE,
	]
	for key in route_sequence:
		var err: Error = SceneRouter.go_to(key)
		if err != OK:
			printerr("  FAIL: SceneRouter.go_to(%s) 返回错误码 %d" % [key, err])
			route_ok = false
			failed += 1
		else:
			passed += 1
			await get_tree().process_frame
			await get_tree().process_frame

	print("[SceneRouter 场景遍历] 结果: %s（累计通过: %d, 失败: %d）" % [
		"PASS" if route_ok else "FAIL",
		passed,
		failed,
	])

	# 完整 W1 端到端周循环 + 中途存档恢复仿真
	var e2e_res: Dictionary = _run_w1_e2e_simulation()
	passed += int(e2e_res["passed"])
	failed += int(e2e_res["failed"])
	print("[W1 端到端周循环与存档恢复] 通过: %d, 失败: %d" % [int(e2e_res["passed"]), int(e2e_res["failed"])])
	for msg in e2e_res["failures"]:
		printerr("  ", msg)

	print("========================================")
	get_tree().quit(0 if failed == 0 else 1)


func _run_w1_e2e_simulation() -> Dictionary:
	var p: int = 0
	var fails: Array[String] = []
	var test_save: String = "user://prototype_w1_e2e_save.json"
	SaveManager.delete_save(test_save)

	var init_cfg: Dictionary = DataLoader.get_w1_initial()
	var demo_cfg: Dictionary = DataLoader.get_demo_config()
	var cards_cfg: Dictionary = DataLoader.get_cards_char1()
	var enemies_cfg: Dictionary = DataLoader.get_enemies_map1()
	var dungeon_cfg: Dictionary = DataLoader.get_dungeon_config()

	# 1. 开局初始化
	GameState.reset_new_game(init_cfg, cards_cfg)
	GameState.run.in_run = true
	var rng: RandomNumberGenerator = RandomNumberGenerator.new()
	rng.seed = 2026
	GameState.run.map_rows = DungeonMapGen.generate_block(0, dungeon_cfg, rng)
	if GameState.run.map_rows.size() == 7:
		p += 1
	else:
		fails.append("E2E: 地图层数不为 7")

	# 2. 打赢 1 场弱怪战斗拿掉落
	var engine: CombatEngine = CombatEngine.new()
	engine.setup(GameState.run, cards_cfg, enemies_cfg, rng)
	engine.start_battle("weak", 0, 0, "enemy_1")
	var guard: int = 0
	while engine.battle_status == "ongoing" and guard < 40:
		guard += 1
		var played_any: bool = false
		for i in range(engine.hand.size()):
			var check: Dictionary = engine.can_play_card(i)
			if bool(check["ok"]):
				engine.play_card(i, 0)
				played_any = true
				break
		if not played_any:
			engine.end_player_turn()
	if engine.battle_status == "win":
		p += 1
		var drop: Dictionary = DungeonLoot.roll_node_drop("weak", 1, dungeon_cfg, rng)
		DungeonLoot.add_drop_to_run(GameState.run, drop)
	else:
		fails.append("E2E: 首战应能获胜，实际 %s" % engine.battle_status)

	# 3. 撤离回店并校验 W1 保底 154 肉入窖
	var run_sum: Dictionary = DungeonLoot.finalize_run_to_cellar(GameState.demo, GameState.run, dungeon_cfg, false, "E2E撤离")
	if int(GameState.demo.ingredient["meat"]) >= 154 and bool(run_sum["floor_applied"]):
		p += 1
	else:
		fails.append("E2E: W1 保底入窖未生效")

	# 4. 收获菜园 300 菜
	var h_res: Dictionary = DemoRules.harvest_garden(GameState.demo)
	if bool(h_res["harvested"]) and GameState.demo.get_total_veg() == 300:
		p += 1
	else:
		fails.append("E2E: 菜园收获失败")

	# 5. 第 1~4 天营业后存档再读档
	for d in range(1, 5):
		GameState.demo.day = d
		var make_a: int = mini(22, int(GameState.demo.ingredient["veg_a"]))
		var r: Dictionary = DemoRules.settle_day(GameState.demo, {"dish_a": make_a}, demo_cfg, rng, 22, 22.5)
		if bool(r["ok"]):
			p += 1
		else:
			fails.append("E2E: 第 %d 天日结失败" % d)

	GameState.current_scene_key = SceneRouter.KEY_RESTAURANT_HUB
	var save_err: Error = SaveManager.save_current_game(test_save)
	if save_err == OK:
		p += 1
	else:
		fails.append("E2E: 中途存档失败")

	var gold_at_day4: int = GameState.demo.gold
	GameState.reset_new_game(init_cfg, cards_cfg)
	var loaded: bool = SaveManager.load_current_game(test_save)
	if loaded and GameState.demo.day == 4 and GameState.demo.gold == gold_at_day4:
		p += 1
	else:
		fails.append("E2E: 中途读档状态未还原")

	# 6. 续跑第 5~7 天（第 7 天余 18 蔬菜 A + 4 份菜 B 补齐 22 份）
	for d in range(5, 8):
		GameState.demo.day = d
		var veg_a_left: int = int(GameState.demo.ingredient["veg_a"])
		var make_a: int = mini(22, mini(veg_a_left, int(GameState.demo.ingredient["meat"])))
		var need_b: int = maxi(0, 22 - make_a)
		var make_b: int = mini(need_b, mini(int(GameState.demo.ingredient["meat"]) - make_a, mini(int(GameState.demo.ingredient["veg_b"]), int(GameState.demo.ingredient["seasoning"]))))
		var r: Dictionary = DemoRules.settle_day(GameState.demo, {"dish_a": make_a, "dish_b": make_b}, demo_cfg, rng, 22, 22.5)
		if bool(r["ok"]):
			p += 1
		else:
			fails.append("E2E: 第 %d 天日结失败" % d)

	# 7. 周结算扣周薪 2000￥
	var w_res: Dictionary = DemoRules.settle_week(GameState.demo)
	if int(w_res["days_completed"]) == 7 and int(w_res["weekly_wage"]) == 2000 and int(w_res["net_profit"]) > 10000:
		p += 1
	else:
		fails.append("E2E: 周结算结果异常: %s" % str(w_res))

	SaveManager.delete_save(test_save)
	return {"passed": p, "failed": fails.size(), "failures": fails}
