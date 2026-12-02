extends Control
## 开局画面（骨架主场景）。
## 验证画布缩放、统一主题、GameState 初始化、场景切换与存档读取。

@onready var _start_button: Button = %StartButton
@onready var _load_button: Button = %LoadButton
@onready var _delete_save_button: Button = %DeleteSaveButton
@onready var _status_label: Label = %StatusLabel
@onready var _summary_label: Label = %SummaryLabel


func _ready() -> void:
	_start_button.pressed.connect(_on_start_pressed)
	_load_button.pressed.connect(_on_load_pressed)
	_delete_save_button.pressed.connect(_on_delete_save_pressed)
	_refresh_view()


func _refresh_view() -> void:
	var has_save_file: bool = SaveManager.has_save()
	_load_button.disabled = not has_save_file
	_delete_save_button.disabled = not has_save_file

	var init_cfg: Dictionary = DataLoader.get_w1_initial()
	var preview_demo: DemoState = DemoState.new()
	var preview_run: RunState = RunState.new()
	preview_demo.apply_initial_config(init_cfg)
	preview_run.apply_initial_config(init_cfg, DataLoader.get_cards_char1())
	var rules_cfg: Dictionary = init_cfg.get("rules", {})
	_summary_label.text = (
		"已加载配置表 data/w1_initial.json：\n"
		+ "· 初始资金 %d￥ ｜ 初始风评 %.1f ｜ 行动力 %d\n"
		+ "· 餐厅 %d 楼 %d 座（%d 桌×%d 座） ｜ 灶位 %d ｜ 厨师长周薪 %d￥\n"
		+ "· 肉鸽初始体力 %d ｜ 角色 1 初始生命 %d ｜ W1 保底肉 %d\n"
		+ "· 菜园待收 %d 格（蔬菜 A:%d / B:%d / C:%d） ｜ 地窖上限 肉%d / 菜%d"
	) % [
		preview_demo.gold,
		preview_demo.reputation,
		preview_demo.action_point,
		preview_demo.floor,
		preview_demo.seat_count,
		preview_demo.table_count,
		preview_demo.seats_per_table,
		preview_demo.stove_slot,
		preview_demo.get_total_weekly_wage(),
		preview_run.max_stamina,
		preview_run.max_hp,
		int(rules_cfg.get("w1_meat_floor", 154)),
		preview_demo.garden_plot_count,
		int(preview_demo.garden_crop.get("veg_a", 0)),
		int(preview_demo.garden_crop.get("veg_b", 0)),
		int(preview_demo.garden_crop.get("veg_c", 0)),
		preview_demo.meat_capacity,
		preview_demo.veg_capacity,
	]

	var viewport_size: Vector2i = get_viewport().get_visible_rect().size
	var save_hint: String = "检测到已有存档，可直接读取" if has_save_file else "当前无存档"
	_status_label.text = "画布基准：%dx%d（整数缩放，按 F11 切全屏） ｜ 存档状态：%s" % [
		viewport_size.x,
		viewport_size.y,
		save_hint,
	]


func _on_start_pressed() -> void:
	GameState.reset_new_game(DataLoader.get_w1_initial(), DataLoader.get_cards_char1())
	GameState.run.in_run = true
	GameState.notify_changed()
	SceneRouter.go_to(SceneRouter.KEY_DUNGEON_MAP)


func _on_load_pressed() -> void:
	if SaveManager.load_current_game():
		SceneRouter.resume_from_state()
	else:
		_status_label.text = "读取存档失败，请检查存档文件"
		_refresh_view()


func _on_delete_save_pressed() -> void:
	SaveManager.delete_save()
	_refresh_view()
	_status_label.text = "已清除本地测试存档"
