extends Control
## 周结算与 W1 结束画面。
## 自动扣除厨师长等在岗雇员周薪（防重复扣款），展示本周收支总表与 7 天营业明细。

@onready var _summary_label: Label = %SummaryLabel
@onready var _log_label: Label = %LogLabel
@onready var _restart_button: Button = %RestartButton
@onready var _save_button: Button = %SaveButton
@onready var _title_button: Button = %TitleButton
@onready var _feedback_label: Label = %FeedbackLabel

var _week_report: Dictionary = {}


func _ready() -> void:
	_week_report = DemoRules.settle_week(GameState.demo)
	GameState.notify_changed()

	_restart_button.pressed.connect(_on_restart_pressed)
	_save_button.pressed.connect(_on_save_pressed)
	_title_button.pressed.connect(_on_title_pressed)
	if not GameState.state_changed.is_connected(_refresh):
		GameState.state_changed.connect(_refresh)
	_refresh()


func _refresh() -> void:
	var demo: DemoState = GameState.demo
	var net_profit: int = int(_week_report.get("net_profit", demo.week_income - demo.week_expense))
	var net_sign: String = "+" if net_profit >= 0 else ""
	_summary_label.text = (
		"【第 %d 周 · 周结算完成（W1 探路原型结束画面）】\n"
		+ "· 本周营业总收入：+%d￥ ｜ 雇员周薪支出：-%d￥ ｜ 本周净利：%s%d￥\n"
		+ "· 期末资金：%d￥ ｜ 期末风评：%.2f ｜ 已完成营业天数：%d 天\n"
		+ "· 地窖结余：肉 %d ｜ 蔬菜 A %d / B %d / C %d ｜ 调料 %d ｜ 特殊道具 %d"
	) % [
		demo.week,
		demo.week_income,
		demo.week_expense,
		net_sign,
		net_profit,
		demo.gold,
		demo.reputation,
		demo.day_logs.size(),
		int(demo.ingredient.get("meat", 0)),
		int(demo.ingredient.get("veg_a", 0)),
		int(demo.ingredient.get("veg_b", 0)),
		int(demo.ingredient.get("veg_c", 0)),
		int(demo.ingredient.get("seasoning", 0)),
		int(demo.ingredient.get("special_item", 0)),
	]

	if demo.day_logs.is_empty():
		_log_label.text = "（尚无每日营业记录）"
	else:
		var lines: PackedStringArray = PackedStringArray()
		for entry in demo.day_logs:
			var d_rep: float = float(entry.get("delta_reputation", 0.0))
			var s_str: String = "+" if d_rep >= 0.0 else ""
			lines.append(
				"第 %d 天：需 %d 份 / 做 %d 份 / 售 %d 份（剩 %d） ｜ 收入 +%d￥ ｜ s=%.0f%% ｜ 风评 %s%.2f → %.2f" % [
					int(entry.get("day", 0)),
					int(entry.get("demand", 0)),
					int(entry.get("planned_total", 0)),
					int(entry.get("served_total", 0)),
					int(entry.get("wasted_total", 0)),
					int(entry.get("revenue", 0)),
					float(entry.get("satisfaction", 0.0)) * 100.0,
					s_str,
					d_rep,
					float(entry.get("reputation_after", 0.0)),
				]
			)
		_log_label.text = "\n".join(lines)


func _on_restart_pressed() -> void:
	GameState.reset_new_game(DataLoader.get_w1_initial())
	GameState.run.in_run = true
	GameState.notify_changed()
	SceneRouter.go_to(SceneRouter.KEY_DUNGEON_MAP)


func _on_save_pressed() -> void:
	var err: Error = SaveManager.save_current_game()
	_feedback_label.text = "已保存本周结算记录" if err == OK else "保存失败"


func _on_title_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_TITLE)
