extends PanelContainer
## 顶部常驻信息栏（监听 GameState.state_changed 自动刷新）。
## 仅负责展示全局状态，不包含任何规则计算。

@onready var _time_label: Label = %TimeLabel
@onready var _gold_label: Label = %GoldLabel
@onready var _reputation_label: Label = %ReputationLabel
@onready var _ap_label: Label = %ActionPointLabel
@onready var _stamina_label: Label = %StaminaLabel
@onready var _cellar_label: Label = %CellarLabel


func _ready() -> void:
	if not GameState.state_changed.is_connected(_refresh):
		GameState.state_changed.connect(_refresh)
	_refresh()


func _refresh() -> void:
	var demo: DemoState = GameState.demo
	var run: RunState = GameState.run
	var day_text: String = "周初" if demo.day <= 0 else "第 %d 天" % demo.day
	_time_label.text = "W%d · %s [%s]" % [demo.week, day_text, _phase_label(GameState.phase)]
	_gold_label.text = "资金: %d￥" % demo.gold
	_reputation_label.text = "风评: %.2f" % demo.reputation
	_ap_label.text = "行动力: %d" % demo.action_point
	_stamina_label.text = "体力: %d/%d" % [run.stamina, run.max_stamina]
	_cellar_label.text = "地窖 肉:%d/%d 菜:%d/%d 调料:%d" % [
		int(demo.ingredient.get("meat", 0)),
		demo.meat_capacity,
		demo.get_total_veg(),
		demo.veg_capacity,
		int(demo.ingredient.get("seasoning", 0)),
	]


func _phase_label(phase_key: String) -> String:
	match phase_key:
		GameState.PHASE_TITLE:
			return "开局"
		GameState.PHASE_DUNGEON_RUN:
			return "肉鸽地牢"
		GameState.PHASE_DAILY_DEMO:
			return "日常经营"
		GameState.PHASE_WEEK_SUMMARY:
			return "周结算"
		_:
			return phase_key
