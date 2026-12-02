extends Control
## 周结算界面（骨架）。
## 展示本周基础收支结构与场景路由回环。

@onready var _summary_label: Label = %SummaryLabel
@onready var _back_demo_button: Button = %BackDemoButton
@onready var _title_button: Button = %TitleButton


func _ready() -> void:
	_back_demo_button.pressed.connect(_on_back_demo_pressed)
	_title_button.pressed.connect(_on_title_pressed)
	if not GameState.state_changed.is_connected(_refresh):
		GameState.state_changed.connect(_refresh)
	_refresh()


func _refresh() -> void:
	var demo: DemoState = GameState.demo
	_summary_label.text = (
		"【第 %d 周 · 周结算骨架】\n"
		+ "当前资金：%d￥ ｜ 当前风评：%.2f\n"
		+ "本周累计收入：%d￥ ｜ 本周累计支出：%d￥\n"
		+ "应发雇员周薪（来自配置表）：%d￥\n"
		+ "地窖剩余：肉 %d ｜ 菜 %d ｜ 调料 %d\n"
		+ "（第 2 步接入 7 天完整营业累计与工资扣款结束画面）"
	) % [
		demo.week,
		demo.gold,
		demo.reputation,
		demo.week_income,
		demo.week_expense,
		demo.get_total_weekly_wage(),
		int(demo.ingredient.get("meat", 0)),
		demo.get_total_veg(),
		int(demo.ingredient.get("seasoning", 0)),
	]


func _on_back_demo_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_RESTAURANT_HUB)


func _on_title_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_TITLE)
