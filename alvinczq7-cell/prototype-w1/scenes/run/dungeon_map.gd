extends Control
## 肉鸽地图界面（骨架）。
## 负责验证肉鸽地图 ↔ 战斗 ↔ 经营主界面之间的场景切换与状态同步。

@onready var _info_label: Label = %InfoLabel
@onready var _feedback_label: Label = %FeedbackLabel
@onready var _enter_battle_button: Button = %EnterBattleButton
@onready var _retreat_button: Button = %RetreatButton
@onready var _save_button: Button = %SaveButton
@onready var _title_button: Button = %TitleButton


func _ready() -> void:
	_enter_battle_button.pressed.connect(_on_enter_battle_pressed)
	_retreat_button.pressed.connect(_on_retreat_pressed)
	_save_button.pressed.connect(_on_save_pressed)
	_title_button.pressed.connect(_on_title_pressed)
	if not GameState.state_changed.is_connected(_refresh):
		GameState.state_changed.connect(_refresh)
	_refresh()


func _refresh() -> void:
	var run: RunState = GameState.run
	_info_label.text = (
		"【肉鸽地图 · 灰盒骨架】\n"
		+ "当前层数：第 %d 层 ｜ 局内金币：%d\n"
		+ "角色生命：%d / %d ｜ 剩余体力：%d / %d\n"
		+ "本局暂存掉落：肉 %d ｜ 调料 %d ｜ 特殊道具 %d\n"
		+ "（第 2 步接入纵式分叉地图、节点选路与非战斗撤离规则）"
	) % [
		run.current_layer,
		run.run_gold,
		run.hp,
		run.max_hp,
		run.stamina,
		run.max_stamina,
		int(run.loot.get("meat", 0)),
		int(run.loot.get("seasoning", 0)),
		int(run.loot.get("special_item", 0)),
	]


func _on_enter_battle_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_DUNGEON_BATTLE)


func _on_retreat_pressed() -> void:
	GameState.run.in_run = false
	if GameState.demo.day <= 0:
		GameState.demo.day = 1
	GameState.notify_changed()
	SceneRouter.go_to(SceneRouter.KEY_RESTAURANT_HUB)


func _on_save_pressed() -> void:
	var err: Error = SaveManager.save_current_game()
	_feedback_label.text = "保存成功（重开点「读取存档」将回到肉鸽地图）" if err == OK else "保存失败"


func _on_title_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_TITLE)
