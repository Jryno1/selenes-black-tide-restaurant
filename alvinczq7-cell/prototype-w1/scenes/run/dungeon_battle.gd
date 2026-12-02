extends Control
## 肉鸽战斗界面（骨架）。
## 展示血量（ea323c）、体力（5ac54f）与品质四档锁死语义色，验证战斗 ↔ 地图切换。

@onready var _hp_bar: ProgressBar = %HpBar
@onready var _stamina_bar: ProgressBar = %StaminaBar
@onready var _hp_text: Label = %HpValueLabel
@onready var _stamina_text: Label = %StaminaValueLabel
@onready var _feedback_label: Label = %FeedbackLabel
@onready var _back_map_button: Button = %BackMapButton
@onready var _save_button: Button = %SaveButton


func _ready() -> void:
	_back_map_button.pressed.connect(_on_back_map_pressed)
	_save_button.pressed.connect(_on_save_pressed)
	if not GameState.state_changed.is_connected(_refresh):
		GameState.state_changed.connect(_refresh)
	_refresh()


func _refresh() -> void:
	var run: RunState = GameState.run
	_hp_bar.max_value = max(1, run.max_hp)
	_hp_bar.value = run.hp
	_hp_text.text = "生命 HP：%d / %d（语义色 #ea323c）" % [run.hp, run.max_hp]

	_stamina_bar.max_value = max(1, run.max_stamina)
	_stamina_bar.value = run.stamina
	_stamina_text.text = "体力 stamina：%d / %d（语义色 #5ac54f）" % [run.stamina, run.max_stamina]


func _on_back_map_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_DUNGEON_MAP)


func _on_save_pressed() -> void:
	var err: Error = SaveManager.save_current_game()
	_feedback_label.text = "保存成功（重开点「读取存档」将回到战斗骨架页）" if err == OK else "保存失败"
