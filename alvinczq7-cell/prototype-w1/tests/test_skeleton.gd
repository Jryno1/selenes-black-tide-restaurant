class_name TestSkeleton
extends RefCounted
## 第 1 步（工程骨架）自动化自检测试。
## 覆盖：配置表加载、DemoState/RunState 纯规则模型与序列化、存档读写、Endesga 64+5 色板与主题合规、场景路由与资源完整性。

const DataLoaderScript: Script = preload("res://flow/data_loader.gd")
const GameStateScript: Script = preload("res://flow/game_state.gd")
const SaveManagerScript: Script = preload("res://flow/save_manager.gd")
const SceneRouterScript: Script = preload("res://flow/scene_router.gd")

var failures: Array[String] = []
var passed: int = 0


func run_all(load_scenes_with_autoloads: bool = false) -> Dictionary:
	failures.clear()
	passed = 0

	_test_w1_initial_config()
	_test_all_data_configs()
	_test_core_state_roundtrip()
	_test_game_state_and_save_manager()
	_test_palette_and_theme_compliance()
	_test_scenes_exist_and_loadable(load_scenes_with_autoloads)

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


func _test_w1_initial_config() -> void:
	var cfg: Dictionary = DataLoaderScript.read_json_file("res://data/w1_initial.json")
	_assert_true(not cfg.is_empty(), "w1_initial.json 可成功读取")

	var demo: DemoState = DemoState.new()
	var run: RunState = RunState.new()
	demo.apply_initial_config(cfg)
	run.apply_initial_config(cfg)

	_assert_eq(demo.gold, 3000, "W1 初始资金应为 3000")
	_assert_eq(demo.reputation, 30.0, "W1 初始风评应为 30.0")
	_assert_eq(demo.action_point, 14, "W1 初始行动力应为 14")
	_assert_eq(demo.floor, 1, "W1 初始楼层应为 1")
	_assert_eq(demo.seat_count, 30, "W1 初始座位数应为 30")
	_assert_eq(demo.stove_slot, 1, "W1 初始灶位数应为 1")
	_assert_eq(demo.get_total_weekly_wage(), 2000, "W1 厨师长周薪应为 2000")
	_assert_eq(demo.meat_capacity, 500, "地窖肉池容量应为 500")
	_assert_eq(demo.veg_capacity, 500, "地窖菜池容量应为 500")
	_assert_eq(int(demo.garden_crop.get("veg_a", 0)), 150, "菜园开局蔬菜 A 应为 150")
	_assert_eq(int(demo.garden_crop.get("veg_b", 0)), 100, "菜园开局蔬菜 B 应为 100")
	_assert_eq(int(demo.garden_crop.get("veg_c", 0)), 50, "菜园开局蔬菜 C 应为 50")
	_assert_eq(run.max_stamina, 130, "W1 肉鸽初始体力应默认为 130")
	_assert_eq(run.stamina, 130, "W1 肉鸽当前体力应默认为 130")
	_assert_eq(run.max_hp, 50, "角色 1 初始血量应为 50")
	_assert_eq(run.run_gold, 50, "肉鸽局内初始金币应为 50")


func _test_all_data_configs() -> void:
	var demo_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/demo_config.json")
	_assert_true(not demo_cfg.is_empty(), "demo_config.json 可解析")
	var recipes: Dictionary = demo_cfg.get("recipes", {})
	_assert_eq(int((recipes.get("dish_a", {}) as Dictionary).get("cook_minutes", 0)), 30, "dish_a 耗时 30min")
	_assert_eq(int((recipes.get("dish_a", {}) as Dictionary).get("price", 0)), 100, "dish_a 售价 100")
	_assert_eq(int((recipes.get("dish_b", {}) as Dictionary).get("cook_minutes", 0)), 50, "dish_b 耗时 50min")
	_assert_eq(int((recipes.get("dish_b", {}) as Dictionary).get("price", 0)), 300, "dish_b 售价 300")
	var rep_rules: Dictionary = demo_cfg.get("reputation_rules", {})
	_assert_eq(float(rep_rules.get("k", 0.0)), 1.5, "风评涨速 k = 1.5")
	_assert_eq(float(rep_rules.get("s0", 0.0)), 0.9, "风评及格线 s0 = 0.9")

	var cards_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/cards_char1.json")
	_assert_true(not cards_cfg.is_empty(), "cards_char1.json 可解析")
	var starter: Array = (cards_cfg.get("character", {}) as Dictionary).get("starter_deck", [])
	_assert_eq(starter.size(), 9, "角色 1 初始卡组应为 9 张（4 打击 + 4 防御 + 1 重击）")
	var cards_dict: Dictionary = cards_cfg.get("cards", {})
	_assert_true(cards_dict.size() >= 22, "角色 1 完整卡库应至少含 22 张卡")
	for cid in starter:
		_assert_true(cards_dict.has(str(cid)), "初始卡存在于卡库: %s" % str(cid))

	var enemies_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/enemies_map1.json")
	_assert_true(not enemies_cfg.is_empty(), "enemies_map1.json 可解析")
	var enemies_dict: Dictionary = enemies_cfg.get("enemies", {})
	_assert_eq(int((enemies_dict.get("enemy_1", {}) as Dictionary).get("hp", 0)), 50, "敌怪 1 血量 50")
	_assert_eq(int((enemies_dict.get("elite_1", {}) as Dictionary).get("hp", 0)), 92, "精英 1 血量 92")
	_assert_eq(int((enemies_dict.get("boss_treant", {}) as Dictionary).get("hp", 0)), 280, "大树精血量 280")

	var dungeon_cfg: Dictionary = DataLoaderScript.read_json_file("res://data/dungeon_config.json")
	_assert_true(not dungeon_cfg.is_empty(), "dungeon_config.json 可解析")
	var drops: Dictionary = dungeon_cfg.get("node_drops", {})
	_assert_eq(int((drops.get("weak", {}) as Dictionary).get("meat", 0)), 15, "弱怪基础掉肉 15")
	_assert_eq(int((drops.get("boss", {}) as Dictionary).get("meat", 0)), 55, "Boss 基础掉肉 55")
	_assert_eq(int((dungeon_cfg.get("rules", {}) as Dictionary).get("w1_meat_floor", 0)), 154, "W1 保底肉 154")


func _test_core_state_roundtrip() -> void:
	var cfg: Dictionary = DataLoaderScript.read_json_file("res://data/w1_initial.json")
	var demo: DemoState = DemoState.new()
	demo.apply_initial_config(cfg)
	demo.day = 3
	demo.gold = 5200
	demo.reputation = 31.25
	demo.ingredient["meat"] = 160
	demo.ingredient["veg_a"] = 120
	demo.daily_plan["dish_a"] = 22

	var restored_demo: DemoState = DemoState.new()
	restored_demo.from_dict(demo.to_dict())
	_assert_eq(restored_demo.day, 3, "DemoState 序列化恢复 day")
	_assert_eq(restored_demo.gold, 5200, "DemoState 序列化恢复 gold")
	_assert_eq(restored_demo.reputation, 31.25, "DemoState 序列化恢复 reputation")
	_assert_eq(int(restored_demo.ingredient.get("meat", 0)), 160, "DemoState 序列化恢复肉库存")
	_assert_eq(int(restored_demo.daily_plan.get("dish_a", 0)), 22, "DemoState 序列化恢复计划单")

	var run: RunState = RunState.new()
	run.apply_initial_config(cfg)
	run.in_run = true
	run.current_layer = 4
	run.stamina = 72
	run.hp = 38
	run.block = 8
	run.strength = 2
	run.loot["meat"] = 85

	var restored_run: RunState = RunState.new()
	restored_run.from_dict(run.to_dict())
	_assert_eq(restored_run.in_run, true, "RunState 序列化恢复 in_run")
	_assert_eq(restored_run.current_layer, 4, "RunState 序列化恢复 current_layer")
	_assert_eq(restored_run.stamina, 72, "RunState 序列化恢复 stamina")
	_assert_eq(restored_run.hp, 38, "RunState 序列化恢复 hp")
	_assert_eq(restored_run.block, 8, "RunState 序列化恢复 block")
	_assert_eq(restored_run.strength, 2, "RunState 序列化恢复 strength")
	_assert_eq(int(restored_run.loot.get("meat", 0)), 85, "RunState 序列化恢复掉落肉")


func _test_game_state_and_save_manager() -> void:
	var test_path: String = "user://prototype_w1_test_save.json"
	SaveManagerScript.remove_save(test_path)

	var cfg: Dictionary = DataLoaderScript.read_json_file("res://data/w1_initial.json")
	var gs: Node = GameStateScript.new()
	gs.reset_new_game(cfg)
	gs.current_scene_key = SceneRouterScript.KEY_RESTAURANT_HUB
	gs.set_phase(GameStateScript.PHASE_DAILY_DEMO)
	gs.demo.day = 2
	gs.demo.gold = 4400
	gs.run.stamina = 95

	var write_err: Error = SaveManagerScript.write_save_dict(gs.to_dict(), test_path)
	_assert_eq(write_err, OK, "SaveManager 写入测试存档成功")
	_assert_true(SaveManagerScript.save_exists(test_path), "SaveManager 检测到测试存档存在")

	var loaded_dict: Dictionary = SaveManagerScript.read_save_dict(test_path)
	var gs2: Node = GameStateScript.new()
	var ok: bool = gs2.from_dict(loaded_dict)
	_assert_true(ok, "GameState 从存档恢复成功")
	_assert_eq(gs2.current_scene_key, SceneRouterScript.KEY_RESTAURANT_HUB, "存档恢复场景键")
	_assert_eq(gs2.phase, GameStateScript.PHASE_DAILY_DEMO, "存档恢复阶段")
	_assert_eq(gs2.demo.day, 2, "存档恢复 day")
	_assert_eq(gs2.demo.gold, 4400, "存档恢复 gold")
	_assert_eq(gs2.run.stamina, 95, "存档恢复 stamina")

	SaveManagerScript.remove_save(test_path)
	_assert_true(not SaveManagerScript.save_exists(test_path), "测试存档清理完成")
	gs.free()
	gs2.free()


func _test_palette_and_theme_compliance() -> void:
	_assert_eq(Palette.ALLOWED_HEX.size(), 69, "主色板应包含精确 69 色")
	_assert_eq(Palette.HP_HEX, "ea323c", "血量语义色锁死 ea323c")
	_assert_eq(Palette.STAMINA_HEX, "5ac54f", "体力语义色锁死 5ac54f")
	_assert_eq(Palette.RARITY_COMMON_HEX, "c7cfdd", "普通品质色锁死 c7cfdd")
	_assert_eq(Palette.RARITY_BLUE_HEX, "657392", "蓝色品质色锁死 657392")
	_assert_eq(Palette.RARITY_PURPLE_HEX, "93388f", "紫色品质色锁死 93388f")
	_assert_eq(Palette.RARITY_ORANGE_HEX, "ffa214", "橙色品质色锁死 ffa214")

	var named: Dictionary = Palette.get_ui_named_hexes()
	for name_key in named.keys():
		var hex_val: String = str(named[name_key])
		_assert_true(Palette.is_valid_hex(hex_val), "Palette.%s (#%s) 属于主色板" % [name_key, hex_val])

	var theme_res: Resource = ResourceLoader.load("res://ui/theme/default_theme.tres")
	_assert_true(theme_res is Theme, "default_theme.tres 可加载为 Theme")
	if not (theme_res is Theme):
		return
	var theme: Theme = theme_res as Theme
	_assert_true(theme.default_font_size >= 12, "默认字号不小于 12px")

	for type_name in theme.get_type_list():
		for font_size_name in theme.get_font_size_list(type_name):
			var fs: int = theme.get_font_size(font_size_name, type_name)
			_assert_true(fs >= 12, "主题字号 %s/%s (%dpx) 不小于 12px" % [type_name, font_size_name, fs])
		for color_name in theme.get_color_list(type_name):
			var c: Color = theme.get_color(color_name, type_name)
			var hex_c: String = c.to_html(false).to_lower()
			_assert_true(Palette.is_valid_hex(hex_c), "主题颜色 %s/%s (#%s) 属于主色板" % [type_name, color_name, hex_c])
		for style_name in theme.get_stylebox_list(type_name):
			var sb: StyleBox = theme.get_stylebox(style_name, type_name)
			if sb is StyleBoxFlat:
				var flat: StyleBoxFlat = sb as StyleBoxFlat
				if flat.draw_center:
					var bg_hex: String = flat.bg_color.to_html(false).to_lower()
					_assert_true(Palette.is_valid_hex(bg_hex), "样式底色 %s/%s (#%s) 属于主色板" % [type_name, style_name, bg_hex])
				if flat.border_width_left > 0 or flat.border_width_top > 0 or flat.border_width_right > 0 or flat.border_width_bottom > 0:
					var bd_hex: String = flat.border_color.to_html(false).to_lower()
					_assert_true(Palette.is_valid_hex(bd_hex), "样式边框 %s/%s (#%s) 属于主色板" % [type_name, style_name, bd_hex])


func _test_scenes_exist_and_loadable(load_scenes_with_autoloads: bool) -> void:
	var keys: Array[String] = SceneRouterScript.get_all_scene_keys()
	_assert_true(keys.size() >= 5, "SceneRouter 至少登记 5 个骨架场景")
	for key in keys:
		var scene_path: String = SceneRouterScript.get_scene_path(key)
		_assert_true(FileAccess.file_exists(scene_path), "场景文件存在: %s" % scene_path)
		if load_scenes_with_autoloads:
			var packed: Resource = ResourceLoader.load(scene_path)
			_assert_true(packed is PackedScene, "场景可加载为 PackedScene: %s" % scene_path)
			if packed is PackedScene:
				var inst: Node = (packed as PackedScene).instantiate()
				_assert_true(inst != null, "场景可成功实例化: %s" % scene_path)
				if inst != null:
					inst.free()
