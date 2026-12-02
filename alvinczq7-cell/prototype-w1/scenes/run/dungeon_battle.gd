extends Control
## 肉鸽战斗界面（角色 1 灰盒可玩版）。
## 只负责展示 CombatEngine 状态与把玩家点击转成出牌/结束回合指令，不含战斗公式。

@onready var _battle_root: VBoxContainer = %BattleRoot
@onready var _player_hp_label: Label = %PlayerHpLabel
@onready var _player_hp_bar: ProgressBar = %PlayerHpBar
@onready var _player_stamina_label: Label = %PlayerStaminaLabel
@onready var _player_stamina_bar: ProgressBar = %PlayerStaminaBar
@onready var _player_status_label: Label = %PlayerStatusLabel
@onready var _piles_label: Label = %PilesLabel
@onready var _enemies_box: HBoxContainer = %EnemiesBox
@onready var _log_label: Label = %LogLabel
@onready var _hand_box: HBoxContainer = %HandBox
@onready var _end_turn_button: Button = %EndTurnButton
@onready var _reward_panel: PanelContainer = %RewardPanel
@onready var _reward_title_label: Label = %RewardTitleLabel
@onready var _reward_info_label: Label = %RewardInfoLabel
@onready var _reward_cards_box: HBoxContainer = %RewardCardsBox
@onready var _skip_reward_button: Button = %SkipRewardButton
@onready var _finish_button: Button = %FinishButton
@onready var _save_button: Button = %SaveButton
@onready var _feedback_label: Label = %FeedbackLabel

var _engine: CombatEngine = CombatEngine.new()
var _cards_cfg: Dictionary = {}
var _enemies_cfg: Dictionary = {}
var _dungeon_cfg: Dictionary = {}
var _selected_target_idx: int = 0
var _reward_resolved: bool = false
var _reward_choices: Array[String] = []
var _pending_go_restaurant: bool = false


func _ready() -> void:
	_cards_cfg = DataLoader.get_cards_char1()
	_enemies_cfg = DataLoader.get_enemies_map1()
	_dungeon_cfg = DataLoader.get_dungeon_config()

	_end_turn_button.pressed.connect(_on_end_turn_pressed)
	_skip_reward_button.pressed.connect(_on_skip_reward_pressed)
	_finish_button.pressed.connect(_on_finish_pressed)
	_save_button.pressed.connect(_on_save_pressed)

	var run: RunState = GameState.run
	if run.deck.is_empty():
		var char_cfg: Dictionary = _cards_cfg.get("character", {})
		for cid in char_cfg.get("starter_deck", []):
			run.deck.append(str(cid))

	var node_type: String = str(run.active_node.get("type", "weak"))
	var block_idx: int = int(run.active_node.get("block", run.block_index))
	var row_in_block: int = int(run.active_node.get("row", maxi(0, run.layer_in_block - 1)))

	_engine.setup(run, _cards_cfg, _enemies_cfg)
	_engine.start_battle(node_type, block_idx, row_in_block)
	_selected_target_idx = 0
	_reward_resolved = false
	_pending_go_restaurant = false

	_check_battle_end()
	_refresh()


func _refresh() -> void:
	var run: RunState = GameState.run
	var ongoing: bool = (_engine.battle_status == "ongoing")
	_battle_root.visible = ongoing
	_reward_panel.visible = not ongoing

	if not ongoing:
		return

	_player_hp_bar.max_value = maxi(1, run.max_hp)
	_player_hp_bar.value = clampi(run.hp, 0, run.max_hp)
	_player_hp_label.text = "生命 HP：%d / %d  ｜  格挡：%d" % [run.hp, run.max_hp, run.block]

	_player_stamina_bar.max_value = maxi(1, run.max_stamina)
	_player_stamina_bar.value = clampi(run.stamina, 0, run.max_stamina)
	_player_stamina_label.text = "体力 stamina：%d / %d  ｜  第 %d 回合" % [run.stamina, run.max_stamina, _engine.turn]

	var tags: PackedStringArray = PackedStringArray()
	if run.strength != 0:
		tags.append("力量 %+d" % run.strength)
	if run.dexterity > 0:
		tags.append("敏捷 +%d" % run.dexterity)
	if run.rage > 0:
		tags.append("怒气 +%d" % run.rage)
	if run.weak > 0:
		tags.append("虚弱")
	if run.slow > 0:
		tags.append("缓慢")
	if _engine.vuln > 0:
		tags.append("脆弱")
	if _engine.entangle > 0:
		tags.append("缠绕 %d" % _engine.entangle)
	if _engine.thorns:
		tags.append("招架反弹")
	if _engine.double_next:
		tags.append("下张双发")
	for p_key in _engine.powers.keys():
		tags.append("%s×%d" % [_power_cn(str(p_key)), int(_engine.powers[p_key])])
	_player_status_label.text = "状态：" + (" ｜ ".join(tags) if not tags.is_empty() else "无")

	_piles_label.text = "抽牌堆 %d ｜ 手牌 %d ｜ 弃牌堆 %d ｜ 消耗堆 %d" % [
		_engine.draw_pile.size(),
		_engine.hand.size(),
		_engine.discard_pile.size(),
		_engine.exhaust_pile.size(),
	]

	_rebuild_enemies()
	_rebuild_hand()

	var log_lines: Array[String] = _engine.combat_log
	var start_i: int = maxi(0, log_lines.size() - 4)
	var shown: PackedStringArray = PackedStringArray()
	for i in range(start_i, log_lines.size()):
		shown.append(log_lines[i])
	_log_label.text = "\n".join(shown)


func _rebuild_enemies() -> void:
	for child in _enemies_box.get_children():
		child.queue_free()

	if _selected_target_idx >= _engine.enemies.size():
		_selected_target_idx = 0

	for i in range(_engine.enemies.size()):
		var e: Dictionary = _engine.enemies[i]
		var card: PanelContainer = PanelContainer.new()
		card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		card.theme_type_variation = &"RarityOrangePanel" if i == _selected_target_idx else &"DarkPanel"

		var vbox: VBoxContainer = VBoxContainer.new()
		vbox.add_theme_constant_override("separation", 4)
		card.add_child(vbox)

		var title_btn: Button = Button.new()
		var mark: String = "[目标] " if i == _selected_target_idx else ""
		title_btn.text = "%s%s" % [mark, str(e["name"])]
		var idx_capture: int = i
		title_btn.pressed.connect(func() -> void:
			_selected_target_idx = idx_capture
			_refresh()
		)
		vbox.add_child(title_btn)

		var hp_bar: ProgressBar = ProgressBar.new()
		hp_bar.custom_minimum_size = Vector2(0, 14)
		hp_bar.theme_type_variation = &"HpBar"
		hp_bar.max_value = maxi(1, int(e["max_hp"]))
		hp_bar.value = clampi(int(e["hp"]), 0, int(e["max_hp"]))
		hp_bar.show_percentage = false
		vbox.add_child(hp_bar)

		var stat_parts: PackedStringArray = PackedStringArray()
		stat_parts.append("HP %d/%d" % [maxi(0, int(e["hp"])), int(e["max_hp"])])
		if int(e["block"]) > 0:
			stat_parts.append("格挡 %d" % int(e["block"]))
		if int(e["strength"]) != 0:
			stat_parts.append("力 %+d" % int(e["strength"]))
		if int(e["bleed"]) > 0:
			stat_parts.append("流血 %d" % int(e["bleed"]))
		var hp_lbl: Label = Label.new()
		hp_lbl.theme_type_variation = &"StatusLabel"
		hp_lbl.text = " ｜ ".join(stat_parts)
		vbox.add_child(hp_lbl)

		var intent_lbl: Label = Label.new()
		intent_lbl.theme_type_variation = &"AccentLabel"
		intent_lbl.text = "意图：" + _engine.get_enemy_intent_text(e)
		intent_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		vbox.add_child(intent_lbl)

		_enemies_box.add_child(card)


func _rebuild_hand() -> void:
	for child in _hand_box.get_children():
		child.queue_free()

	if _engine.hand.is_empty():
		var empty_lbl: Label = Label.new()
		empty_lbl.theme_type_variation = &"MutedLabel"
		empty_lbl.text = "手牌已空，请点击「结束回合」"
		_hand_box.add_child(empty_lbl)
		return

	for i in range(_engine.hand.size()):
		var cid: String = _engine.hand[i]
		var card_def: Dictionary = _engine.get_card_def(cid)
		var cost: int = _engine.get_card_cost(cid)
		var rarity: String = str(card_def.get("rarity", "white"))
		var can_play: bool = GameState.run.stamina >= cost

		var frame: PanelContainer = PanelContainer.new()
		frame.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		frame.custom_minimum_size = Vector2(105, 108)
		frame.theme_type_variation = _rarity_panel_variation(rarity)

		var vbox: VBoxContainer = VBoxContainer.new()
		vbox.add_theme_constant_override("separation", 4)
		frame.add_child(vbox)

		var head: Label = Label.new()
		head.theme_type_variation = &"AccentLabel"
		head.text = "[%d体] %s" % [cost, str(card_def.get("name", cid))]
		head.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		vbox.add_child(head)

		var desc: Label = Label.new()
		desc.theme_type_variation = &"StatusLabel"
		desc.size_flags_vertical = Control.SIZE_EXPAND_FILL
		desc.text = str(card_def.get("text", ""))
		desc.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		vbox.add_child(desc)

		var play_btn: Button = Button.new()
		play_btn.text = "打出" if can_play else "体力不足"
		play_btn.disabled = not can_play
		if can_play:
			play_btn.theme_type_variation = &"PrimaryButton"
		var hand_idx_capture: int = i
		play_btn.pressed.connect(func() -> void: _on_play_card(hand_idx_capture))
		vbox.add_child(play_btn)

		_hand_box.add_child(frame)


func _on_play_card(hand_idx: int) -> void:
	var res: Dictionary = _engine.play_card(hand_idx, _selected_target_idx)
	if not bool(res.get("ok", false)):
		_feedback_label.text = str(res.get("reason", "无法出牌"))
		return
	GameState.notify_changed()
	_check_battle_end()
	_refresh()


func _on_end_turn_pressed() -> void:
	_engine.end_player_turn()
	GameState.notify_changed()
	_check_battle_end()
	_refresh()


func _check_battle_end() -> void:
	if _engine.battle_status == "ongoing" or _reward_resolved:
		return
	_reward_resolved = true
	var run: RunState = GameState.run
	run.in_battle = false
	var node_type: String = str(run.active_node.get("type", "weak"))
	var layer: int = maxi(1, run.current_layer)

	if _engine.battle_status == "win":
		var drop: Dictionary = DungeonLoot.roll_node_drop(node_type, layer, _dungeon_cfg)
		DungeonLoot.add_drop_to_run(run, drop)
		var is_boss: bool = (node_type == "boss")
		_reward_choices = CombatEngine.roll_reward_cards(_cards_cfg, maxi(0, layer - 1), is_boss)
		_reward_title_label.text = "战斗胜利！（第 %d 层 · %s）" % [layer, DungeonMapGen.node_label(node_type)]
		_reward_info_label.text = (
			"获得战利品（深度系数 ×%.1f）：肉 +%d ｜ 调料 +%d ｜ 特殊道具 +%d ｜ 局内金币 +%d\n"
			+ "请选择 1 张卡牌加入卡组，或跳过选卡返回地牢地图："
		) % [
			float(drop.get("depth_multiplier", 1.0)),
			int(drop.get("meat", 0)),
			int(drop.get("seasoning", 0)),
			int(drop.get("special_item", 0)),
			int(drop.get("run_gold", 0)),
		]
		_render_reward_cards()
		_skip_reward_button.visible = true
		_finish_button.visible = false
		_feedback_label.text = "战斗胜利：请选择一张卡牌加入卡组，或跳过选卡返回地牢地图"
		if run.stamina <= 0:
			_pending_go_restaurant = true
		GameState.notify_changed()
	else:
		var died: bool = (_engine.battle_status == "dead")
		var reason: String = "战斗中生命归零" if died else "战斗中体力耗尽回店"
		var summary: Dictionary = DungeonLoot.finalize_run_to_cellar(GameState.demo, run, _dungeon_cfg, died, reason)
		_feedback_label.text = "本局肉鸽已结束，点击按钮回到餐厅开始日常经营"
		_reward_title_label.text = "探索中止 · %s" % reason
		var floor_line: String = ""
		if bool(summary.get("floor_applied", false)):
			floor_line = "· W1 新手保底触发：已补足 +%d 肉至 154 肉\n" % int(summary.get("floor_bonus", 0))
		_reward_info_label.text = (
			"· 累计推进：第 %d 层\n"
			+ "%s"
			+ "· 实际装入地窖：肉 +%d ｜ 调料 +%d ｜ 特殊道具 +%d\n"
			+ "点击下方按钮回到餐厅开始第 1 天经营。"
		) % [
			int(summary.get("layers_cleared", 0)),
			floor_line,
			int(summary.get("added_meat", 0)),
			int(summary.get("added_seasoning", 0)),
			int(summary.get("added_special_item", 0)),
		]
		for c in _reward_cards_box.get_children():
			c.queue_free()
		_skip_reward_button.visible = false
		_finish_button.visible = true
		_finish_button.text = "回到餐厅 → 开始第 1 天经营"
		_pending_go_restaurant = true
		GameState.notify_changed()


func _render_reward_cards() -> void:
	for c in _reward_cards_box.get_children():
		c.queue_free()
	for cid in _reward_choices:
		var card_def: Dictionary = _engine.get_card_def(cid)
		var rarity: String = str(card_def.get("rarity", "white"))
		var frame: PanelContainer = PanelContainer.new()
		frame.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		frame.theme_type_variation = _rarity_panel_variation(rarity)

		var vbox: VBoxContainer = VBoxContainer.new()
		vbox.add_theme_constant_override("separation", 6)
		frame.add_child(vbox)

		var name_lbl: Label = Label.new()
		name_lbl.theme_type_variation = &"AccentLabel"
		name_lbl.text = "[%d体] %s（%s）" % [
			int(card_def.get("cost", 1)),
			str(card_def.get("name", cid)),
			_rarity_cn(rarity),
		]
		vbox.add_child(name_lbl)

		var desc_lbl: Label = Label.new()
		desc_lbl.theme_type_variation = &"StatusLabel"
		desc_lbl.size_flags_vertical = Control.SIZE_EXPAND_FILL
		desc_lbl.text = str(card_def.get("text", ""))
		desc_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		vbox.add_child(desc_lbl)

		var pick_btn: Button = Button.new()
		pick_btn.theme_type_variation = &"ConfirmButton"
		pick_btn.text = "加入卡组"
		var cid_capture: String = cid
		pick_btn.pressed.connect(func() -> void: _on_pick_reward_card(cid_capture))
		vbox.add_child(pick_btn)

		_reward_cards_box.add_child(frame)


func _on_pick_reward_card(card_id: String) -> void:
	GameState.run.deck.append(card_id)
	GameState.notify_changed()
	_leave_battle()


func _on_skip_reward_pressed() -> void:
	_leave_battle()


func _on_finish_pressed() -> void:
	if _pending_go_restaurant:
		SceneRouter.go_to(SceneRouter.KEY_RESTAURANT_HUB)
	else:
		SceneRouter.go_to(SceneRouter.KEY_DUNGEON_MAP)


func _leave_battle() -> void:
	if GameState.run.stamina <= 0:
		DungeonLoot.finalize_run_to_cellar(GameState.demo, GameState.run, _dungeon_cfg, false, "战后体力耗尽回店")
		GameState.notify_changed()
		SceneRouter.go_to(SceneRouter.KEY_DUNGEON_MAP)
		return
	SceneRouter.go_to(SceneRouter.KEY_DUNGEON_MAP)


func _on_save_pressed() -> void:
	var err: Error = SaveManager.save_current_game()
	_feedback_label.text = "已保存当前地牢进度" if err == OK else "保存失败"


func _rarity_panel_variation(rarity: String) -> StringName:
	match rarity:
		"blue":
			return &"RarityBluePanel"
		"purple":
			return &"RarityPurplePanel"
		"gold":
			return &"RarityOrangePanel"
		_:
			return &"RarityCommonPanel"


func _rarity_cn(rarity: String) -> String:
	match rarity:
		"blue":
			return "稀有"
		"purple":
			return "史诗"
		"gold":
			return "传说/金"
		_:
			return "普通"


func _power_cn(p_key: String) -> String:
	match p_key:
		"fight_stronger":
			return "越战越勇"
		"save_energy":
			return "省力"
		"stretch":
			return "拉伸"
		"pierce_bleed":
			return "刺伤"
		_:
			return p_key
