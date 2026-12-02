extends Control
## 肉鸽纵式分叉地图界面（灰盒可玩版）。
## 负责 7 层循环分叉选路、相邻列连边展示、简化问号事件/商店结算、非战斗节点撤离与回店入窖。

@onready var _map_header_label: Label = %MapHeaderLabel
@onready var _map_rows_box: VBoxContainer = %MapRowsBox
@onready var _hp_bar: ProgressBar = %HpBar
@onready var _hp_label: Label = %HpLabel
@onready var _stamina_bar: ProgressBar = %StaminaBar
@onready var _stamina_label: Label = %StaminaLabel
@onready var _bag_label: Label = %BagLabel
@onready var _event_box: PanelContainer = %EventPanel
@onready var _event_label: Label = %EventLabel
@onready var _shop_actions: HBoxContainer = %ShopActions
@onready var _buy_stamina_btn: Button = %BuyStaminaButton
@onready var _buy_hp_btn: Button = %BuyHpButton
@onready var _buy_card_btn: Button = %BuyCardButton
@onready var _retreat_button: Button = %RetreatButton
@onready var _summary_panel: PanelContainer = %SummaryPanel
@onready var _summary_label: Label = %SummaryLabel
@onready var _go_restaurant_button: Button = %GoRestaurantButton
@onready var _main_split: HBoxContainer = %MainSplit
@onready var _save_button: Button = %SaveButton
@onready var _title_button: Button = %TitleButton
@onready var _feedback_label: Label = %FeedbackLabel

var _dungeon_cfg: Dictionary = {}
var _cards_cfg: Dictionary = {}
var _shop_open: bool = false
var _shop_offer_card: String = ""
var _shop_offer_price: int = 30
var _last_event_text: String = "请选择第 1 层的任意入口节点出发（第 7 层 Boss 可走旁边路径绕开）。"


func _ready() -> void:
	_dungeon_cfg = DataLoader.get_dungeon_config()
	_cards_cfg = DataLoader.get_cards_char1()

	_retreat_button.pressed.connect(_on_retreat_pressed)
	_go_restaurant_button.pressed.connect(_on_go_restaurant_pressed)
	_buy_stamina_btn.pressed.connect(_on_buy_stamina_pressed)
	_buy_hp_btn.pressed.connect(_on_buy_hp_pressed)
	_buy_card_btn.pressed.connect(_on_buy_card_pressed)
	_save_button.pressed.connect(_on_save_pressed)
	_title_button.pressed.connect(_on_title_pressed)

	if not GameState.state_changed.is_connected(_refresh):
		GameState.state_changed.connect(_refresh)

	_ensure_map_ready()
	_sync_initial_event_hint()
	_check_auto_finish()
	_refresh()


func _sync_initial_event_hint() -> void:
	var run: RunState = GameState.run
	if run.current_layer <= 0:
		_last_event_text = "请选择第 1 层的任意入口节点出发（第 7 层 Boss 可走旁边路径绕开）。"
	elif DungeonMapGen.can_retreat_now(run, _dungeon_cfg):
		_last_event_text = "当前位于第 %d 层（非战斗节点），可选择下一层相邻节点继续深入，或直接撤离回店。" % run.current_layer
	else:
		_last_event_text = "已通过第 %d 层战斗！请选择下一层相邻节点前进（抵达问号事件或商店节点后可撤离回店）。" % run.current_layer


func _ensure_map_ready() -> void:
	var run: RunState = GameState.run
	if run.deck.is_empty():
		var char_cfg: Dictionary = _cards_cfg.get("character", {})
		for cid in char_cfg.get("starter_deck", []):
			run.deck.append(str(cid))
	if run.run_finished:
		return
	var layers_per_block: int = int((_dungeon_cfg.get("rules", {}) as Dictionary).get("layers_per_block", 7))
	if run.map_rows.is_empty():
		run.map_rows = DungeonMapGen.generate_block(run.block_index, _dungeon_cfg)
		run.in_run = true
		GameState.notify_changed()
	elif run.layer_in_block >= layers_per_block:
		run.block_index += 1
		run.layer_in_block = 0
		run.current_col = -1
		run.map_rows = DungeonMapGen.generate_block(run.block_index, _dungeon_cfg)
		_last_event_text = "已进入第 %d 圈更深层！当前掉落系数 ×%.1f。" % [
			run.block_index + 1,
			DungeonLoot.get_depth_multiplier(run.current_layer + 1, _dungeon_cfg),
		]
		GameState.notify_changed()


func _check_auto_finish() -> void:
	var run: RunState = GameState.run
	if run.run_finished:
		return
	if run.hp <= 0:
		DungeonLoot.finalize_run_to_cellar(GameState.demo, run, _dungeon_cfg, true, "生命归零")
		GameState.notify_changed()
	elif run.stamina <= 0:
		DungeonLoot.finalize_run_to_cellar(GameState.demo, run, _dungeon_cfg, false, "体力耗尽回店")
		GameState.notify_changed()


func _refresh() -> void:
	var run: RunState = GameState.run
	var showing_summary: bool = run.run_finished
	_main_split.visible = not showing_summary
	_summary_panel.visible = showing_summary

	if showing_summary:
		_render_summary(run.last_summary)
		return

	var next_layer: int = run.current_layer + 1
	var mult: float = DungeonLoot.get_depth_multiplier(next_layer, _dungeon_cfg)
	var room_cost: int = DungeonLoot.get_room_entry_stamina_cost(_dungeon_cfg)
	_map_header_label.text = (
		"第 %d 圈地牢（已过 %d 层 · 下层深度系数 ×%.1f · 进房体力 -%d）"
	) % [run.block_index + 1, run.current_layer, mult, room_cost]

	_hp_bar.max_value = maxi(1, run.max_hp)
	_hp_bar.value = clampi(run.hp, 0, run.max_hp)
	_hp_label.text = "生命 HP：%d / %d" % [run.hp, run.max_hp]

	_stamina_bar.max_value = maxi(1, run.max_stamina)
	_stamina_bar.value = clampi(run.stamina, 0, run.max_stamina)
	_stamina_label.text = "体力 stamina：%d / %d" % [run.stamina, run.max_stamina]

	_bag_label.text = (
		"局内金币：%d ｜ 卡组：%d 张\n"
		+ "暂存掉落：肉 %d ｜ 调料 %d ｜ 特殊道具 %d\n"
		+ "W1 保底提示：回店不足 %d 肉自动补齐"
	) % [
		run.run_gold,
		run.deck.size(),
		int(run.loot.get("meat", 0)),
		int(run.loot.get("seasoning", 0)),
		int(run.loot.get("special_item", 0)),
		int((_dungeon_cfg.get("rules", {}) as Dictionary).get("w1_meat_floor", 154)),
	]

	_event_label.text = _last_event_text
	_shop_actions.visible = _shop_open
	if _shop_open:
		_refresh_shop_buttons()

	var can_retreat: bool = DungeonMapGen.can_retreat_now(run, _dungeon_cfg)
	_retreat_button.disabled = not can_retreat
	if can_retreat:
		_retreat_button.text = "撤离回店（带回食材去经营）"
	else:
		_retreat_button.text = "需到非战斗节点（事件/商店）才可撤离"

	_rebuild_map_grid(run)


func _rebuild_map_grid(run: RunState) -> void:
	for child in _map_rows_box.get_children():
		child.queue_free()

	var selectable_cols: Array[int] = DungeonMapGen.get_selectable_cols(run)
	var rows: Array = run.map_rows
	# 从顶层（第 7 层）到底层（第 1 层）纵式排列
	for r in range(rows.size() - 1, -1, -1):
		var row_nodes: Array = rows[r]
		var hbox: HBoxContainer = HBoxContainer.new()
		hbox.add_theme_constant_override("separation", 8)
		hbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL

		var layer_lbl: Label = Label.new()
		layer_lbl.custom_minimum_size = Vector2(46, 0)
		layer_lbl.theme_type_variation = &"MutedLabel"
		var abs_layer: int = run.block_index * rows.size() + r + 1
		layer_lbl.text = "L%d" % abs_layer
		hbox.add_child(layer_lbl)

		for c in range(row_nodes.size()):
			var node: Dictionary = row_nodes[c]
			var n_type: String = str(node.get("type", "weak"))
			var visited: bool = bool(node.get("visited", false))
			var is_selectable: bool = (r == run.layer_in_block) and selectable_cols.has(c)

			var btn: Button = Button.new()
			btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			btn.custom_minimum_size = Vector2(0, 38)
			btn.disabled = not is_selectable

			var next_cols: Array = node.get("next_cols", [])
			var arrow_hint: String = ""
			if r < rows.size() - 1 and not next_cols.is_empty():
				var cols_str: PackedStringArray = PackedStringArray()
				for nc in next_cols:
					cols_str.append(str(int(nc) + 1))
				arrow_hint = " →%s" % ",".join(cols_str)

			var prefix: String = "[✓] " if visited else ("> " if is_selectable else "")
			btn.text = "%s%d.%s%s" % [prefix, c + 1, DungeonMapGen.node_label(n_type), arrow_hint]

			if is_selectable:
				if DungeonMapGen.is_special_node(n_type):
					btn.theme_type_variation = &"DangerButton"
				elif DungeonMapGen.is_combat_node(n_type):
					btn.theme_type_variation = &"PrimaryButton"
				else:
					btn.theme_type_variation = &"ConfirmButton"

			var row_capture: int = r
			var col_capture: int = c
			btn.pressed.connect(func() -> void: _on_node_selected(row_capture, col_capture))
			hbox.add_child(btn)

		_map_rows_box.add_child(hbox)


func _on_node_selected(row_idx: int, col_idx: int) -> void:
	var run: RunState = GameState.run
	if row_idx != run.layer_in_block:
		return
	var row_nodes: Array = run.map_rows[row_idx]
	if col_idx < 0 or col_idx >= row_nodes.size():
		return

	var node: Dictionary = row_nodes[col_idx]
	node["visited"] = true
	row_nodes[col_idx] = node

	var room_cost: int = DungeonLoot.get_room_entry_stamina_cost(_dungeon_cfg)
	run.stamina = maxi(0, run.stamina - room_cost)
	run.current_col = col_idx
	run.current_layer += 1
	run.layer_in_block += 1
	var n_type: String = str(node.get("type", "weak"))
	run.last_node_type = n_type
	run.active_node = node.duplicate(true)
	_shop_open = false

	if DungeonMapGen.is_combat_node(n_type):
		run.in_battle = true
		GameState.notify_changed()
		SceneRouter.go_to(SceneRouter.KEY_DUNGEON_BATTLE)
		return

	if n_type == "event":
		var ev_res: Dictionary = DungeonLoot.resolve_quick_event(run, run.current_layer, _dungeon_cfg)
		var drop: Dictionary = ev_res.get("drop", {})
		var empty_tag: String = "（搜寻落空）" if bool(drop.get("empty_event", false)) else "（额外掉落：肉+%d 调料+%d 金+%d）" % [
			int(drop.get("meat", 0)),
			int(drop.get("seasoning", 0)),
			int(drop.get("run_gold", 0)),
		]
		_last_event_text = "【问号事件 · %s】\n%s\n%s\n当前为非战斗节点，可继续深入或直接撤离回店。" % [
			str(ev_res.get("event_name", "")),
			str(ev_res.get("summary", "")),
			empty_tag,
		]
	elif n_type == "shop":
		_open_quick_shop()
		_last_event_text = "【林中商店（简化版）】\n可点击下方快捷补给购买体力、生命或推荐卡牌，也可直接走下一层或撤离回店。"

	_ensure_map_ready()
	_check_auto_finish()
	GameState.notify_changed()


func _open_quick_shop() -> void:
	_shop_open = true
	var picks: Array[String] = CombatEngine.roll_reward_cards(_cards_cfg, GameState.run.current_layer, false)
	if not picks.is_empty():
		_shop_offer_card = picks[0]
		var card_def: Dictionary = (_cards_cfg.get("cards", {}) as Dictionary).get(_shop_offer_card, {})
		var rarity: String = str(card_def.get("rarity", "white"))
		var prices: Dictionary = _cards_cfg.get("shop_prices", {})
		_shop_offer_price = int(prices.get(rarity, 30))
	else:
		_shop_offer_card = ""
		_shop_offer_price = 0


func _refresh_shop_buttons() -> void:
	var run: RunState = GameState.run
	var prices: Dictionary = _cards_cfg.get("shop_prices", {})
	var st_amt: int = int(prices.get("stamina_pack_amount", 20))
	var st_price: int = int(prices.get("stamina_pack_price", 40))
	var hp_amt: int = int(prices.get("hp_pack_amount", 10))
	var hp_price: int = int(prices.get("hp_pack_price", 30))

	_buy_stamina_btn.text = "体力+%d (%d金)" % [st_amt, st_price]
	_buy_stamina_btn.disabled = run.run_gold < st_price

	_buy_hp_btn.text = "生命+%d (%d金)" % [hp_amt, hp_price]
	_buy_hp_btn.disabled = run.run_gold < hp_price or run.hp >= run.max_hp

	if _shop_offer_card.is_empty():
		_buy_card_btn.text = "卡牌已售罄"
		_buy_card_btn.disabled = true
	else:
		var card_def: Dictionary = (_cards_cfg.get("cards", {}) as Dictionary).get(_shop_offer_card, {})
		_buy_card_btn.text = "买「%s」(%d金)" % [str(card_def.get("name", _shop_offer_card)), _shop_offer_price]
		_buy_card_btn.disabled = run.run_gold < _shop_offer_price


func _on_buy_stamina_pressed() -> void:
	var prices: Dictionary = _cards_cfg.get("shop_prices", {})
	var st_amt: int = int(prices.get("stamina_pack_amount", 20))
	var st_price: int = int(prices.get("stamina_pack_price", 40))
	if GameState.run.run_gold < st_price:
		return
	GameState.run.run_gold -= st_price
	GameState.run.stamina += st_amt
	_last_event_text = "商店补给：购买体力 +%d（花 %d 金币）。" % [st_amt, st_price]
	GameState.notify_changed()


func _on_buy_hp_pressed() -> void:
	var prices: Dictionary = _cards_cfg.get("shop_prices", {})
	var hp_amt: int = int(prices.get("hp_pack_amount", 10))
	var hp_price: int = int(prices.get("hp_pack_price", 30))
	if GameState.run.run_gold < hp_price:
		return
	GameState.run.run_gold -= hp_price
	GameState.run.hp = mini(GameState.run.max_hp, GameState.run.hp + hp_amt)
	_last_event_text = "商店补给：回复生命 +%d（花 %d 金币）。" % [hp_amt, hp_price]
	GameState.notify_changed()


func _on_buy_card_pressed() -> void:
	if _shop_offer_card.is_empty() or GameState.run.run_gold < _shop_offer_price:
		return
	var card_def: Dictionary = (_cards_cfg.get("cards", {}) as Dictionary).get(_shop_offer_card, {})
	GameState.run.run_gold -= _shop_offer_price
	GameState.run.deck.append(_shop_offer_card)
	_last_event_text = "商店购入卡牌「%s」加入卡组（花 %d 金币）。" % [str(card_def.get("name", _shop_offer_card)), _shop_offer_price]
	_shop_offer_card = ""
	GameState.notify_changed()


func _on_retreat_pressed() -> void:
	var run: RunState = GameState.run
	if not DungeonMapGen.can_retreat_now(run, _dungeon_cfg):
		return
	DungeonLoot.finalize_run_to_cellar(GameState.demo, run, _dungeon_cfg, false, "主动撤离回店")
	GameState.notify_changed()


func _render_summary(summary: Dictionary) -> void:
	var floor_line: String = ""
	if bool(summary.get("floor_applied", false)):
		floor_line = "· W1 新手保底触发：额外补足 +%d 肉（保底 154 肉）\n" % int(summary.get("floor_bonus", 0))
	var death_line: String = "· 战败掉落损失：本局收集已清空\n" if bool(summary.get("lost_on_death", false)) else ""
	_summary_label.text = (
		"【周初肉鸽探索结束 · %s】\n"
		+ "· 累计推进：第 %d 层\n"
		+ "· 本局原始收集肉：%d\n"
		+ "%s%s"
		+ "· 实际装入地窖：肉 +%d ｜ 调料 +%d ｜ 特殊道具 +%d\n"
		+ "· 当前地窖总库存：肉 %d / %d ｜ 调料 %d"
	) % [
		str(summary.get("reason", "回店")),
		int(summary.get("layers_cleared", 0)),
		int(summary.get("raw_meat", 0)),
		death_line,
		floor_line,
		int(summary.get("added_meat", 0)),
		int(summary.get("added_seasoning", 0)),
		int(summary.get("added_special_item", 0)),
		int(GameState.demo.ingredient.get("meat", 0)),
		GameState.demo.meat_capacity,
		int(GameState.demo.ingredient.get("seasoning", 0)),
	]


func _on_go_restaurant_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_RESTAURANT_HUB)


func _on_save_pressed() -> void:
	var err: Error = SaveManager.save_current_game()
	_feedback_label.text = "保存成功（地牢第 %d 层，重开可续玩）" % GameState.run.current_layer if err == OK else "保存失败"


func _on_title_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_TITLE)
