extends Control
## 餐厅日常经营主界面（灰盒可玩版）。
## 负责展示当日需求预测、魔法菜园收获、计划单填写与超限提示、以及当日结算面板。

@onready var _day_banner_label: Label = %DayBannerLabel
@onready var _harvest_button: Button = %HarvestButton
@onready var _recipe_list: VBoxContainer = %RecipeList
@onready var _capacity_label: Label = %CapacityLabel
@onready var _validation_label: Label = %ValidationLabel
@onready var _plan_view: VBoxContainer = %PlanView
@onready var _report_panel: PanelContainer = %ReportPanel
@onready var _report_title_label: Label = %ReportTitleLabel
@onready var _report_body_label: Label = %ReportBodyLabel
@onready var _next_day_button: Button = %NextDayButton
@onready var _auto_fill_button: Button = %AutoFillButton
@onready var _clear_plan_button: Button = %ClearPlanButton
@onready var _open_shop_button: Button = %OpenShopButton
@onready var _save_button: Button = %SaveButton
@onready var _title_button: Button = %TitleButton
@onready var _feedback_label: Label = %FeedbackLabel

var _demo_cfg: Dictionary = {}
var _draft_plan: Dictionary = {}
var _showing_report: bool = false
var _last_report: Dictionary = {}
var _row_widgets: Dictionary = {}


func _ready() -> void:
	_demo_cfg = DataLoader.get_demo_config()
	if GameState.demo.day <= 0:
		GameState.demo.day = 1
		GameState.notify_changed()

	_harvest_button.pressed.connect(_on_harvest_pressed)
	_auto_fill_button.pressed.connect(_on_auto_fill_pressed)
	_clear_plan_button.pressed.connect(_on_clear_plan_pressed)
	_open_shop_button.pressed.connect(_on_settle_day_pressed)
	_next_day_button.pressed.connect(_on_next_day_pressed)
	_save_button.pressed.connect(_on_save_pressed)
	_title_button.pressed.connect(_on_title_pressed)

	if not GameState.state_changed.is_connected(_refresh_all):
		GameState.state_changed.connect(_refresh_all)

	_init_draft_plan()
	_build_recipe_rows()
	if GameState.demo.garden_harvested:
		_feedback_label.text = "第 %d 天：请填写今日计划单并点击「确认开张并结算今日」" % GameState.demo.day
	else:
		_feedback_label.text = "提示：第 1 天请先收获魔法菜园，再填写今日计划单"
	_refresh_all()


func _init_draft_plan() -> void:
	_draft_plan.clear()
	for dish_id in GameState.demo.menu:
		_draft_plan[dish_id] = 0


func _build_recipe_rows() -> void:
	for child in _recipe_list.get_children():
		child.queue_free()
	_row_widgets.clear()

	var recipes: Dictionary = _demo_cfg.get("recipes", {})
	for dish_id in GameState.demo.menu:
		if not recipes.has(dish_id):
			continue
		var recipe: Dictionary = recipes[dish_id]
		var card: PanelContainer = PanelContainer.new()
		card.theme_type_variation = &"DarkPanel"
		card.size_flags_horizontal = Control.SIZE_EXPAND_FILL

		var row: HBoxContainer = HBoxContainer.new()
		row.add_theme_constant_override("separation", 10)
		card.add_child(row)

		var info_box: VBoxContainer = VBoxContainer.new()
		info_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		info_box.add_theme_constant_override("separation", 2)
		row.add_child(info_box)

		var title_lbl: Label = Label.new()
		title_lbl.text = "%s  ｜  耗时 %d min  ｜  售价 %d￥" % [
			str(recipe.get("name", dish_id)),
			int(recipe.get("cook_minutes", 0)),
			int(recipe.get("price", 0)),
		]
		info_box.add_child(title_lbl)

		var ing_lbl: Label = Label.new()
		ing_lbl.theme_type_variation = &"MutedLabel"
		info_box.add_child(ing_lbl)

		var ctrl_row: HBoxContainer = HBoxContainer.new()
		ctrl_row.add_theme_constant_override("separation", 6)
		row.add_child(ctrl_row)

		var btn_m5: Button = _make_step_button("-5", dish_id, -5)
		var btn_m1: Button = _make_step_button("-1", dish_id, -1)
		var qty_lbl: Label = Label.new()
		qty_lbl.custom_minimum_size = Vector2(54, 0)
		qty_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		qty_lbl.theme_type_variation = &"AccentLabel"
		qty_lbl.text = "0 份"
		var btn_p1: Button = _make_step_button("+1", dish_id, 1)
		var btn_p5: Button = _make_step_button("+5", dish_id, 5)

		ctrl_row.add_child(btn_m5)
		ctrl_row.add_child(btn_m1)
		ctrl_row.add_child(qty_lbl)
		ctrl_row.add_child(btn_p1)
		ctrl_row.add_child(btn_p5)

		_recipe_list.add_child(card)
		_row_widgets[dish_id] = {
			"ing_label": ing_lbl,
			"qty_label": qty_lbl,
		}


func _make_step_button(label_text: String, dish_id: String, delta: int) -> Button:
	var btn: Button = Button.new()
	btn.custom_minimum_size = Vector2(44, 34)
	btn.text = label_text
	btn.pressed.connect(func() -> void: _adjust_dish(dish_id, delta))
	return btn


func _adjust_dish(dish_id: String, delta: int) -> void:
	if _showing_report:
		return
	var current: int = int(_draft_plan.get(dish_id, 0))
	_draft_plan[dish_id] = maxi(0, current + delta)
	_refresh_all()


func _refresh_all() -> void:
	var demo: DemoState = GameState.demo
	var days_per_week: int = int(GameState.get_rule_value("days_per_week", 7))
	var cap_min: int = DemoRules.calc_daily_capacity_minutes(demo, _demo_cfg)
	var est: Dictionary = DemoRules.estimate_daily_demand(demo, _demo_cfg)

	_day_banner_label.text = (
		"第 %d 周 · 第 %d/%d 天 ｜ 预计来客 %.1f 人（%d 座） ｜ 预计需求 %d～%d 份（均值 %d 份） ｜ 日产能 %d min"
	) % [
		demo.week,
		mini(demo.day, days_per_week),
		days_per_week,
		float(est["guests"]),
		demo.seat_count,
		int(est["min_demand"]),
		int(est["max_demand"]),
		int(est["expected_demand"]),
		cap_min,
	]

	if demo.garden_harvested:
		_harvest_button.disabled = true
		_harvest_button.text = "菜园已收获"
	else:
		_harvest_button.disabled = _showing_report
		var total_crop: int = (
			int(demo.garden_crop.get("veg_a", 0))
			+ int(demo.garden_crop.get("veg_b", 0))
			+ int(demo.garden_crop.get("veg_c", 0))
		)
		_harvest_button.text = "收获菜园（+%d 菜）" % total_crop

	_plan_view.visible = not _showing_report
	_report_panel.visible = _showing_report

	if not _showing_report:
		_refresh_plan_rows(demo)
	else:
		_refresh_report_panel(days_per_week)


func _refresh_plan_rows(demo: DemoState) -> void:
	var recipes: Dictionary = _demo_cfg.get("recipes", {})
	for dish_id in _row_widgets.keys():
		var w: Dictionary = _row_widgets[dish_id]
		var recipe: Dictionary = recipes.get(dish_id, {})
		var ing_map: Dictionary = recipe.get("ingredients", {})
		var parts: PackedStringArray = PackedStringArray()
		for ing_key in ing_map.keys():
			var k_str: String = str(ing_key)
			parts.append("%s×%d（剩 %d）" % [
				_ing_cn(k_str),
				int(ing_map[ing_key]),
				int(demo.ingredient.get(k_str, 0)),
			])
		(w["ing_label"] as Label).text = "配方：" + " + ".join(parts)
		(w["qty_label"] as Label).text = "%d 份" % int(_draft_plan.get(dish_id, 0))

	var check: Dictionary = DemoRules.validate_daily_plan(demo, _draft_plan, _demo_cfg)
	var used_min: int = int(check["used_minutes"])
	var cap_min: int = int(check["capacity_minutes"])
	var idle_min: int = int(check["idle_minutes"])
	var total_dishes: int = int(check["total_dishes"])
	var max_rev: int = int(check["projected_max_revenue"])

	_capacity_label.text = "计划制作：%d 份 ｜ 耗时 %d / %d min（闲置 %d min） ｜ 满销预计收入 %d￥" % [
		total_dishes,
		used_min,
		cap_min,
		idle_min,
		max_rev,
	]

	var is_valid: bool = bool(check["valid"])
	_open_shop_button.disabled = not is_valid
	if is_valid:
		_validation_label.theme_type_variation = &"SuccessLabel"
		if total_dishes == 0:
			_validation_label.text = "校验通过（当前计划 0 份：若直接开张将因断粮扣风评，请先收获菜园或增加份数）"
		else:
			_validation_label.text = "校验通过：产能与食材充足，可开张营业"
	else:
		_validation_label.theme_type_variation = &"ErrorLabel"
		var errs: Array = check["errors"]
		var err_strs: PackedStringArray = PackedStringArray()
		for e in errs:
			err_strs.append(str(e))
		_validation_label.text = "无法开张：" + "；".join(err_strs)


func _refresh_report_panel(days_per_week: int) -> void:
	var day_num: int = int(_last_report.get("day", GameState.demo.day))
	var delta_rep: float = float(_last_report.get("delta_reputation", 0.0))
	var sign_str: String = "+" if delta_rep >= 0.0 else ""
	_report_title_label.text = "第 %d 周 · 第 %d 天 营业日结" % [GameState.demo.week, day_num]
	_report_body_label.text = (
		"· 当日来客：%.1f 人 ｜ 实际需求：%d 份\n"
		+ "· 计划制作：%d 份 ｜ 实际端出售出：%d 份 ｜ 剩菜浪费：%d 份\n"
		+ "· 厨房耗时：%d / %d min（闲置 %d min）\n"
		+ "· 今日营业收入：+%d￥（当前资金 %d￥）\n"
		+ "· 满足率 s = %.1f%% ｜ 风评变化：%.2f → %.2f（%s%.2f）"
	) % [
		float(_last_report.get("guests", 0.0)),
		int(_last_report.get("demand", 0)),
		int(_last_report.get("planned_total", 0)),
		int(_last_report.get("served_total", 0)),
		int(_last_report.get("wasted_total", 0)),
		int(_last_report.get("used_minutes", 0)),
		int(_last_report.get("capacity_minutes", 0)),
		int(_last_report.get("idle_minutes", 0)),
		int(_last_report.get("revenue", 0)),
		GameState.demo.gold,
		float(_last_report.get("satisfaction", 0.0)) * 100.0,
		float(_last_report.get("reputation_before", 0.0)),
		float(_last_report.get("reputation_after", 0.0)),
		sign_str,
		delta_rep,
	]
	if day_num >= days_per_week:
		_next_day_button.text = "结束第 %d 周 → 进入周结算" % GameState.demo.week
	else:
		_next_day_button.text = "进入第 %d 天" % (day_num + 1)


func _on_harvest_pressed() -> void:
	var res: Dictionary = DemoRules.harvest_garden(GameState.demo)
	_feedback_label.text = str(res.get("message", ""))
	GameState.notify_changed()


func _on_auto_fill_pressed() -> void:
	if _showing_report:
		return
	var demo: DemoState = GameState.demo
	var est: Dictionary = DemoRules.estimate_daily_demand(demo, _demo_cfg)
	var target: int = int(est["expected_demand"])
	var cap_min: int = DemoRules.calc_daily_capacity_minutes(demo, _demo_cfg)
	var recipes: Dictionary = _demo_cfg.get("recipes", {})
	var recipe_a: Dictionary = recipes.get("dish_a", {})
	var recipe_b: Dictionary = recipes.get("dish_b", {})

	var min_a: int = int(recipe_a.get("cook_minutes", 30))
	var max_a_by_time: int = cap_min / maxi(1, min_a)
	var meat_left: int = int(demo.ingredient.get("meat", 0))
	var veg_a_left: int = int(demo.ingredient.get("veg_a", 0))
	var make_a: int = mini(target, mini(max_a_by_time, mini(meat_left, veg_a_left)))

	var remain_need: int = maxi(0, target - make_a)
	var remain_time: int = maxi(0, cap_min - make_a * min_a)
	var remain_meat: int = maxi(0, meat_left - make_a)
	var min_b: int = int(recipe_b.get("cook_minutes", 50))
	var veg_b_left: int = int(demo.ingredient.get("veg_b", 0))
	var seas_left: int = int(demo.ingredient.get("seasoning", 0))
	var make_b: int = mini(
		remain_need,
		mini(remain_time / maxi(1, min_b), mini(remain_meat, mini(veg_b_left, seas_left)))
	)

	_init_draft_plan()
	if _draft_plan.has("dish_a"):
		_draft_plan["dish_a"] = make_a
	if _draft_plan.has("dish_b"):
		_draft_plan["dish_b"] = make_b
	_feedback_label.text = "已按预期需求（%d 份）自动配菜：菜 A %d 份，菜 B %d 份" % [target, make_a, make_b]
	_refresh_all()


func _on_clear_plan_pressed() -> void:
	if _showing_report:
		return
	_init_draft_plan()
	_feedback_label.text = "已清空今日计划单"
	_refresh_all()


func _on_settle_day_pressed() -> void:
	var report: Dictionary = DemoRules.settle_day(GameState.demo, _draft_plan, _demo_cfg)
	if not bool(report.get("ok", false)):
		_feedback_label.text = "计划单校验未通过，请先调整份数"
		_refresh_all()
		return
	_last_report = report
	_showing_report = true
	_feedback_label.text = "第 %d 天营业已结算（按 F11 可切换全屏）" % GameState.demo.day
	GameState.notify_changed()


func _on_next_day_pressed() -> void:
	var days_per_week: int = int(GameState.get_rule_value("days_per_week", 7))
	if GameState.demo.day >= days_per_week:
		SceneRouter.go_to(SceneRouter.KEY_WEEK_SUMMARY)
		return
	GameState.demo.day += 1
	_showing_report = false
	_last_report.clear()
	_init_draft_plan()
	_feedback_label.text = "开始第 %d 天营业，请填写计划单" % GameState.demo.day
	GameState.notify_changed()


func _on_save_pressed() -> void:
	var err: Error = SaveManager.save_current_game()
	_feedback_label.text = "保存成功（当前：第 %d 周 第 %d 天）" % [GameState.demo.week, GameState.demo.day] if err == OK else "保存失败"


func _on_title_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_TITLE)


func _ing_cn(ing_key: String) -> String:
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
