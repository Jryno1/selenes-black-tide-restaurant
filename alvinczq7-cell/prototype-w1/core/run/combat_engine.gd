class_name CombatEngine
extends RefCounted
## 肉鸽战斗纯规则引擎（角色 1，无任何 UI 节点或 SceneTree 引用）。
## 规则严格照抄 Shadorange/character/角色1/game.py：
## 四堆牌、体力出牌、敌人意图循环、格挡/力量/敏捷/怒气/虚弱/缓慢/脆弱/流血/缠绕/招架/能力牌与史莱姆分裂合体。

var cards_cfg: Dictionary = {}
var enemies_cfg: Dictionary = {}
var rng: RandomNumberGenerator = RandomNumberGenerator.new()

var run_state: RunState = null
var turn: int = 0
var battle_status: String = "ongoing" # ongoing | win | dead | retreat

# 四堆牌
var draw_pile: Array[String] = []
var hand: Array[String] = []
var discard_pile: Array[String] = []
var exhaust_pile: Array[String] = []

# 本场战斗内的临时状态
var vuln: int = 0
var flat_penalty: int = 0
var _weak_next: int = 0
var _slow_next: int = 0
var _vuln_next: int = 0
var _flat_next: int = 0
var thorns: bool = false
var double_next: bool = false
var entangle: int = 0
var powers: Dictionary = {}
var dmg_counter: int = 0
var stretch_bank: int = 0

var enemies: Array[Dictionary] = []
var combat_log: Array[String] = []


func setup(
	p_run: RunState,
	p_cards_cfg: Dictionary,
	p_enemies_cfg: Dictionary,
	p_rng: RandomNumberGenerator = null
) -> void:
	run_state = p_run
	cards_cfg = p_cards_cfg
	enemies_cfg = p_enemies_cfg
	if p_rng != null:
		rng = p_rng
	else:
		rng = RandomNumberGenerator.new()
		rng.randomize()


func start_battle(node_type: String, block_idx: int, layer_in_block: int, forced_wave: String = "") -> void:
	enemies = spawn_enemies_for_node(node_type, block_idx, layer_in_block, forced_wave)
	draw_pile = run_state.deck.duplicate()
	_shuffle_strings(draw_pile)
	hand.clear()
	discard_pile.clear()
	exhaust_pile.clear()

	run_state.reset_combat_statuses()
	vuln = 0
	flat_penalty = 0
	_weak_next = 0
	_slow_next = 0
	_vuln_next = 0
	_flat_next = 0
	thorns = false
	double_next = false
	entangle = 0
	powers.clear()
	dmg_counter = 0
	stretch_bank = 0
	turn = 0
	battle_status = "ongoing"
	combat_log.clear()

	start_player_turn()


func spawn_enemies_for_node(
	node_type: String,
	block_idx: int,
	layer_in_block: int,
	forced_wave: String = ""
) -> Array[Dictionary]:
	var pools: Dictionary = enemies_cfg.get("pools", {})
	var wave: String = forced_wave
	if wave.is_empty():
		match node_type:
			"boss":
				wave = _pick_from_array(pools.get("boss", ["boss_treant"]))
			"elite":
				wave = _pick_from_array(pools.get("elite", ["elite_1"]))
			"trio":
				wave = "trio_wave"
			"strong":
				wave = _pick_from_array(pools.get("strong", ["enemy_5"]))
			_:
				if block_idx == 0 and layer_in_block <= 1:
					wave = _pick_from_array(pools.get("weak", ["enemy_1"]))
				else:
					wave = _pick_from_array(pools.get("weak", ["enemy_1"]))

	var spawned: Array[Dictionary] = []
	var waves: Dictionary = enemies_cfg.get("waves", {})
	if waves.has(wave):
		var wave_list: Array = waves[wave]
		for enemy_id in wave_list:
			spawned.append(_instantiate_enemy(str(enemy_id)))
	else:
		spawned.append(_instantiate_enemy(wave))

	if block_idx > 0:
		var scaling: Dictionary = enemies_cfg.get("loop_scaling", {})
		var mul: float = 1.0 + float(scaling.get("hp_multiplier_per_block", 0.35)) * float(block_idx)
		var str_bonus: int = int(scaling.get("strength_bonus_per_block", 2)) * block_idx
		for e in spawned:
			e["max_hp"] = int(round(float(int(e["max_hp"])) * mul))
			e["hp"] = int(e["max_hp"])
			e["strength"] = int(e["strength"]) + str_bonus
	return spawned


func start_player_turn() -> void:
	if battle_status != "ongoing":
		return
	turn += 1
	combat_log.append("--- 第 %d 回合开始 ---" % turn)

	# 缠绕先结算（可被上回合留下的格挡吃掉），随后清格挡
	if entangle > 0 and run_state.hp > 0:
		var dmg_res: Dictionary = _player_take_damage(entangle)
		combat_log.append("缠绕发作 %d 点，受到 %d 伤（格挡 %d）" % [
			entangle,
			int(dmg_res["taken"]),
			int(dmg_res["blocked"]),
		])
		if run_state.hp <= 0:
			battle_status = "dead"
			return

	run_state.weak = _weak_next
	run_state.slow = _slow_next
	vuln = _vuln_next
	flat_penalty = _flat_next
	_weak_next = 0
	_slow_next = 0
	_vuln_next = 0
	_flat_next = 0
	run_state.block = 0
	thorns = false

	if run_state.stamina <= 0:
		battle_status = "retreat"
		combat_log.append("体力耗尽，准备撤离回店。")
		return

	var char_cfg: Dictionary = cards_cfg.get("character", {})
	var draw_n: int = int(char_cfg.get("draw_per_turn", 6))
	draw_cards(draw_n)


func get_card_def(card_id: String) -> Dictionary:
	var cards: Dictionary = cards_cfg.get("cards", {})
	return cards.get(card_id, {})


func get_card_cost(card_id: String) -> int:
	var card: Dictionary = get_card_def(card_id)
	var cost: int = int(card.get("cost", 1))
	if int(powers.get("save_energy", 0)) > 0:
		var mul: float = float((cards_cfg.get("power_rules", {}) as Dictionary).get("save_energy_cost_multiplier", 0.75))
		cost = int(floor(float(cost) * mul))
	return maxi(0, cost)


func can_play_card(hand_idx: int) -> Dictionary:
	if battle_status != "ongoing":
		return {"ok": false, "reason": "战斗已结束"}
	if hand_idx < 0 or hand_idx >= hand.size():
		return {"ok": false, "reason": "手牌索引无效"}
	var card_id: String = hand[hand_idx]
	var cost: int = get_card_cost(card_id)
	if run_state.stamina < cost:
		return {"ok": false, "reason": "体力不足（需要 %d，剩余 %d）" % [cost, run_state.stamina]}
	return {"ok": true, "cost": cost, "card_id": card_id}


func play_card(hand_idx: int, target_idx: int = 0) -> Dictionary:
	var check: Dictionary = can_play_card(hand_idx)
	if not bool(check["ok"]):
		return check

	var card_id: String = hand[hand_idx]
	var cost: int = int(check["cost"])
	var card: Dictionary = get_card_def(card_id)

	hand.remove_at(hand_idx)
	run_state.stamina -= cost
	combat_log.append("打出「%s」（体力 -%d）" % [str(card.get("name", card_id)), cost])

	var ops: Array = card.get("ops", [])
	var trigger_double: bool = double_next and card_id != "double_cast"
	double_next = false
	var times: int = 2 if trigger_double else 1
	if trigger_double:
		combat_log.append("双重释放生效：「%s」结算两次" % str(card.get("name", card_id)))

	for _t in range(times):
		for raw_op in ops:
			var op: Array = raw_op as Array
			if op.is_empty():
				continue
			_execute_op(op, target_idx)

	if str(card.get("kind", "")) == "power" or bool(card.get("exhaust", false)):
		exhaust_pile.append(card_id)
	else:
		discard_pile.append(card_id)

	_cleanup_enemies()
	_refresh_battle_status()
	return {"ok": true, "card_id": card_id, "cost": cost, "status": battle_status}


func end_player_turn() -> String:
	if battle_status != "ongoing":
		return battle_status

	# 1. 手牌全进弃牌堆
	for c in hand:
		discard_pile.append(c)
	hand.clear()

	# 2. 史莱姆合体与清理
	_slime_merge()
	_cleanup_enemies()
	_refresh_battle_status()
	if battle_status != "ongoing":
		return battle_status

	# 3. 敌方依次按预告意图行动
	for e in enemies:
		if int(e["hp"]) <= 0:
			continue
		_enemy_act(e)
		if run_state.hp <= 0:
			battle_status = "dead"
			combat_log.append("生命归零，本次探索失败！")
			return battle_status

	_cleanup_enemies()
	_refresh_battle_status()
	if battle_status != "ongoing":
		return battle_status

	# 4. 下一回合开始
	start_player_turn()
	return battle_status


func draw_cards(n: int) -> int:
	var char_cfg: Dictionary = cards_cfg.get("character", {})
	var max_hand: int = int(char_cfg.get("max_hand", 10))
	var drawn: int = 0
	for _i in range(n):
		if hand.size() >= max_hand:
			break
		if draw_pile.is_empty():
			if discard_pile.is_empty():
				break
			draw_pile = discard_pile.duplicate()
			discard_pile.clear()
			_shuffle_strings(draw_pile)
		hand.append(draw_pile.pop_back())
		drawn += 1
	return drawn


func get_enemy_intent_text(enemy: Dictionary) -> String:
	if bool(enemy.get("stunned", false)):
		return "眩晕（本回合跳过）"
	var intents: Array = enemy.get("intents", [])
	if intents.is_empty():
		return "待机"
	var idx: int = int(enemy.get("intent_idx", 0)) % intents.size()
	return _format_intent(intents[idx], enemy)


static func roll_reward_cards(
	p_cards_cfg: Dictionary,
	layer_0based: int,
	is_boss: bool,
	p_rng: RandomNumberGenerator = null
) -> Array[String]:
	var gen: RandomNumberGenerator = p_rng
	if gen == null:
		gen = RandomNumberGenerator.new()
		gen.randomize()

	var cards: Dictionary = p_cards_cfg.get("cards", {})
	var odds: Dictionary = p_cards_cfg.get("reward_odds", {})
	var count: int = int(odds.get("choices_count", 3))

	var pool: Array[String] = []
	for cid in cards.keys():
		var c: Dictionary = cards[cid]
		if bool(c.get("in_reward_pool", false)):
			pool.append(str(cid))

	var gold_p: float = minf(
		float(odds.get("gold_cap", 0.25)),
		float(odds.get("gold_base", 0.03)) + float(odds.get("gold_step_per_layer", 0.02)) * float(layer_0based)
	)
	var blue_p: float = minf(
		float(odds.get("blue_cap", 0.45)),
		float(odds.get("blue_base", 0.17)) + float(odds.get("blue_step_per_layer", 0.03)) * float(layer_0based)
	)
	var white_p: float = maxf(float(odds.get("white_floor", 0.05)), 1.0 - gold_p - blue_p)
	var total_p: float = white_p + blue_p + gold_p

	var picks: Array[String] = []
	var rest: Array[String] = pool.duplicate()
	while picks.size() < count and not rest.is_empty():
		var want: String = "gold"
		if not is_boss:
			var r: float = gen.randf() * total_p
			if r < white_p:
				want = "white"
			elif r < white_p + blue_p:
				want = "blue"
			else:
				want = "gold"
		var cands: Array[String] = []
		for cid in rest:
			if str((cards[cid] as Dictionary).get("rarity", "white")) == want:
				cands.append(cid)
		if cands.is_empty():
			for alt in ["blue", "white", "gold"]:
				for cid in rest:
					if str((cards[cid] as Dictionary).get("rarity", "white")) == alt:
						cands.append(cid)
				if not cands.is_empty():
					break
		if cands.is_empty():
			break
		var chosen: String = cands[gen.randi_range(0, cands.size() - 1)]
		picks.append(chosen)
		rest.erase(chosen)
	return picks


func _execute_op(op: Array, target_idx: int) -> void:
	var kind: String = str(op[0])
	match kind:
		"dmg":
			var target: Dictionary = _resolve_target(target_idx)
			if not target.is_empty():
				var dealt: int = _attack_enemy(target, int(op[1]))
				combat_log.append("%s 受到 %d 点伤害" % [str(target["name"]), dealt])
		"dmg_all":
			for e in enemies:
				if int(e["hp"]) > 0:
					var dealt: int = _attack_enemy(e, int(op[1]))
					combat_log.append("%s 受到 %d 点伤害" % [str(e["name"]), dealt])
		"dmg_hand":
			var atk_count: int = 1
			for cid in hand:
				if str(get_card_def(cid).get("kind", "")) == "attack":
					atk_count += 1
			for _hit in range(atk_count):
				var target: Dictionary = _resolve_target(target_idx)
				if not target.is_empty():
					var dealt: int = _attack_enemy(target, int(op[1]))
					combat_log.append("%s 受到 %d 点伤害" % [str(target["name"]), dealt])
		"block":
			var before: int = run_state.block
			_player_gain_block(int(op[1]))
			combat_log.append("获得 %d 点格挡" % (run_state.block - before))
		"draw":
			var got: int = draw_cards(int(op[1]))
			combat_log.append("抽 %d 张牌" % got)
		"str":
			run_state.strength += int(op[1])
			combat_log.append("力量 +%d" % int(op[1]))
		"dex":
			run_state.dexterity += int(op[1])
			combat_log.append("敏捷 +%d" % int(op[1]))
		"rage":
			run_state.rage += int(op[1])
			combat_log.append("怒气 +%d" % int(op[1]))
		"thorns":
			thorns = true
			combat_log.append("本回合反弹被格挡伤害")
		"double_next":
			double_next = true
			combat_log.append("下一张牌将打出两次")
		"weak_self":
			_weak_next = 1
			combat_log.append("下回合自身虚弱（攻击 -50%）")
		"slow_self":
			_slow_next = 1
			combat_log.append("下回合自身缓慢（防御 -25%）")
		"flat_penalty":
			_flat_next = maxi(_flat_next, int(op[1]))
			combat_log.append("下回合攻击 -%d" % int(op[1]))
		"stun":
			var target: Dictionary = _resolve_target(target_idx)
			if not target.is_empty():
				target["stunned"] = true
				combat_log.append("%s 被眩晕，意图延迟 1 回合" % str(target["name"]))
		"power":
			var p_key: String = str(op[1])
			powers[p_key] = int(powers.get(p_key, 0)) + 1
			combat_log.append("获得能力：%s ×%d" % [_power_label(p_key), int(powers[p_key])])


func _attack_enemy(enemy: Dictionary, base_dmg: int) -> int:
	var status_rules: Dictionary = cards_cfg.get("status_rules", {})
	var weak_mul: float = float(status_rules.get("weak_damage_multiplier", 0.5))
	var dmg: int = base_dmg + run_state.strength
	if run_state.rage > 0:
		dmg += run_state.rage
		run_state.rage = 0
	if run_state.weak > 0:
		dmg = int(floor(float(dmg) * weak_mul))
	if flat_penalty > 0:
		dmg = maxi(0, dmg - flat_penalty)
	var enemy_bleed: int = int(enemy.get("bleed", 0))
	if enemy_bleed > 0:
		dmg += enemy_bleed
		enemy["bleed"] = 0

	var blocked: int = mini(int(enemy["block"]), dmg)
	enemy["block"] = int(enemy["block"]) - blocked
	var dealt: int = maxi(0, dmg - blocked)
	enemy["hp"] = int(enemy["hp"]) - dealt

	if dealt > 0:
		var pr: Dictionary = cards_cfg.get("power_rules", {})
		var fs_stacks: int = int(powers.get("fight_stronger", 0))
		if fs_stacks > 0:
			var th: int = int(pr.get("fight_stronger_damage_threshold", 10))
			dmg_counter += dealt
			while dmg_counter >= th:
				dmg_counter -= th
				draw_cards(fs_stacks)
				combat_log.append("越战越勇触发：抽 %d 张" % fs_stacks)

		var st_stacks: int = int(powers.get("stretch", 0))
		if st_stacks > 0:
			var sth: int = int(pr.get("stretch_damage_threshold", 5))
			stretch_bank += dealt
			while stretch_bank >= sth:
				stretch_bank -= sth
				run_state.block += st_stacks
				combat_log.append("拉伸触发：格挡 +%d" % st_stacks)

		var pb_stacks: int = int(powers.get("pierce_bleed", 0))
		if pb_stacks > 0:
			enemy["bleed"] = int(enemy.get("bleed", 0)) + pb_stacks
	return dealt


func _player_gain_block(amount: int) -> void:
	var status_rules: Dictionary = cards_cfg.get("status_rules", {})
	var slow_red: float = float(status_rules.get("slow_block_reduction", 0.25))
	var n: int = amount
	if run_state.slow > 0:
		n = int(floor(float(n) * (1.0 - slow_red)))
	n += run_state.dexterity
	if n > 0:
		run_state.block += n
		if run_state.dexterity > 0:
			run_state.dexterity = 0


func _player_take_damage(raw_dmg: int) -> Dictionary:
	var dmg: int = maxi(0, raw_dmg)
	var blocked: int = mini(run_state.block, dmg)
	run_state.block -= blocked
	var taken: int = dmg - blocked
	run_state.hp = maxi(0, run_state.hp - taken)
	return {"taken": taken, "blocked": blocked}


func _enemy_act(enemy: Dictionary) -> void:
	if bool(enemy.get("stunned", false)):
		enemy["stunned"] = false
		combat_log.append("%s 处于眩晕，跳过行动" % str(enemy["name"]))
		return
	var intents: Array = enemy.get("intents", [])
	if intents.is_empty():
		return
	var idx: int = int(enemy.get("intent_idx", 0)) % intents.size()
	enemy["intent_idx"] = int(enemy.get("intent_idx", 0)) + 1
	_apply_intent(enemy, intents[idx])


func _apply_intent(enemy: Dictionary, intent: Array) -> void:
	if intent.is_empty():
		return
	var kind: String = str(intent[0])
	if kind == "multi":
		for sub in intent[1]:
			_apply_intent(enemy, sub as Array)
		return
	match kind:
		"atk":
			var status_rules: Dictionary = cards_cfg.get("status_rules", {})
			var weak_mul: float = float(status_rules.get("weak_damage_multiplier", 0.5))
			var vuln_mul: float = float(status_rules.get("vuln_damage_multiplier", 1.5))
			var base: int = int(intent[1])
			var hits: int = int(intent[2])
			for _h in range(hits):
				var d: int = maxi(0, base + int(enemy["strength"]))
				if int(enemy.get("weak", 0)) > 0:
					d = int(floor(float(d) * weak_mul))
					enemy["weak"] = int(enemy["weak"]) - 1
				if int(enemy.get("rage", 0)) > 0:
					d += int(enemy["rage"])
					enemy["rage"] = 0
				if vuln > 0:
					d = int(floor(float(d) * vuln_mul))
				var res: Dictionary = _player_take_damage(d)
				var taken: int = int(res["taken"])
				var blocked: int = int(res["blocked"])
				combat_log.append("%s 攻击 %d，受到 %d 伤（格挡 %d）" % [str(enemy["name"]), d, taken, blocked])
				if blocked > 0 and thorns:
					enemy["hp"] = int(enemy["hp"]) - blocked
					combat_log.append("招架反弹 %d 点伤害给 %s" % [blocked, str(enemy["name"])])
		"str":
			enemy["strength"] = int(enemy["strength"]) + int(intent[1])
			combat_log.append("%s 力量 +%d" % [str(enemy["name"]), int(intent[1])])
		"blk":
			enemy["block"] = int(enemy["block"]) + int(intent[1])
			combat_log.append("%s 获得 %d 点格挡" % [str(enemy["name"]), int(intent[1])])
		"debuff":
			var deb: String = str(intent[1])
			match deb:
				"weak":
					_weak_next = 1
					combat_log.append("%s 施加虚弱" % str(enemy["name"]))
				"slow":
					_slow_next = 1
					combat_log.append("%s 施加缓慢" % str(enemy["name"]))
				"vuln":
					_vuln_next = 1
					combat_log.append("%s 施加脆弱" % str(enemy["name"]))
		"drain":
			var dmg: int = maxi(0, int(intent[1]) + int(enemy["strength"]))
			var res: Dictionary = _player_take_damage(dmg)
			var taken: int = int(res["taken"])
			enemy["hp"] = mini(int(enemy["max_hp"]), int(enemy["hp"]) + taken)
			combat_log.append("%s 吸血 %d，回复 %d 生命" % [str(enemy["name"]), dmg, taken])
		"rage":
			enemy["rage"] = int(enemy["rage"]) + int(intent[1])
			combat_log.append("%s 怒气 +%d" % [str(enemy["name"]), int(intent[1])])
		"entangle":
			entangle += int(intent[1])
			combat_log.append("%s 叠加缠绕，现 %d 层" % [str(enemy["name"]), entangle])


func _cleanup_enemies() -> void:
	var slime_rules: Dictionary = enemies_cfg.get("slime_rules", {})
	var split_count: int = int(slime_rules.get("split_small_count", 2))
	var split_hp: int = int(slime_rules.get("split_small_hp", 10))
	var alive: Array[Dictionary] = []
	for e in enemies:
		if int(e["hp"]) > 0:
			alive.append(e)
		elif str(e.get("kind", "")) == "slime_medium":
			for _i in range(split_count):
				var sp: Dictionary = _instantiate_enemy("slime_small")
				sp["name"] = "史莱姆·小只(裂)"
				sp["hp"] = split_hp
				sp["max_hp"] = split_hp
				alive.append(sp)
			combat_log.append("%s 分裂为 %d 只 %d 血小史莱姆" % [str(e["name"]), split_count, split_hp])
	enemies = alive


func _slime_merge() -> void:
	var slime_rules: Dictionary = enemies_cfg.get("slime_rules", {})
	var th: int = int(slime_rules.get("small_merge_hp_threshold", 6))
	var absorb_bonus: int = int(slime_rules.get("medium_absorb_hp_bonus", 15))
	var changed: bool = true
	while changed:
		changed = false
		for i in range(enemies.size() - 1):
			var a: Dictionary = enemies[i]
			var b: Dictionary = enemies[i + 1]
			if str(a.get("kind", "")) == "slime_small" and str(b.get("kind", "")) == "slime_small":
				if int(a["hp"]) <= th or int(b["hp"]) <= th:
					var med: Dictionary = _instantiate_enemy("slime_medium")
					enemies.remove_at(i + 1)
					enemies[i] = med
					combat_log.append("两只小史莱姆合体为中只（%d 血）" % int(med["hp"]))
					changed = true
					break
		if changed:
			continue
		for i in range(enemies.size()):
			var e: Dictionary = enemies[i]
			if str(e.get("kind", "")) == "slime_small" and int(e["hp"]) > 0 and int(e["hp"]) <= th:
				for j in range(enemies.size()):
					if str(enemies[j].get("kind", "")) == "slime_medium" and int(enemies[j]["hp"]) > 0:
						enemies[j]["max_hp"] = int(enemies[j]["max_hp"]) + absorb_bonus
						enemies[j]["hp"] = int(enemies[j]["hp"]) + absorb_bonus
						enemies.remove_at(i)
						combat_log.append("残血小史莱姆融进中只（+%d 血）" % absorb_bonus)
						changed = true
						break
			if changed:
				break


func _refresh_battle_status() -> void:
	if run_state.hp <= 0:
		battle_status = "dead"
	elif enemies.is_empty():
		battle_status = "win"
	elif run_state.stamina <= 0:
		battle_status = "retreat"
	else:
		battle_status = "ongoing"


func _resolve_target(target_idx: int) -> Dictionary:
	if target_idx >= 0 and target_idx < enemies.size() and int(enemies[target_idx]["hp"]) > 0:
		return enemies[target_idx]
	for e in enemies:
		if int(e["hp"]) > 0:
			return e
	return {}


func _instantiate_enemy(enemy_id: String) -> Dictionary:
	var table: Dictionary = enemies_cfg.get("enemies", {})
	var tpl: Dictionary = table.get(enemy_id, {})
	var hp_val: int = int(tpl.get("hp", 30))
	return {
		"id": enemy_id,
		"name": str(tpl.get("name", enemy_id)),
		"hp": hp_val,
		"max_hp": hp_val,
		"block": 0,
		"strength": 0,
		"rage": 0,
		"bleed": 0,
		"weak": 0,
		"stunned": false,
		"intent_idx": 0,
		"intents": (tpl.get("intents", []) as Array).duplicate(true),
		"kind": str(tpl.get("kind", "")),
	}


func _format_intent(intent: Array, enemy: Dictionary) -> String:
	if intent.is_empty():
		return "待机"
	var k: String = str(intent[0])
	match k:
		"atk":
			var d: int = maxi(0, int(intent[1]) + int(enemy.get("strength", 0)) + int(enemy.get("rage", 0)))
			var times: int = int(intent[2])
			return "攻击 %d×%d" % [d, times] if times > 1 else "攻击 %d" % d
		"str":
			return "力量 +%d" % int(intent[1])
		"blk":
			return "格挡 +%d" % int(intent[1])
		"debuff":
			match str(intent[1]):
				"weak":
					return "施加虚弱"
				"slow":
					return "施加缓慢"
				"vuln":
					return "施加脆弱"
				_:
					return "施加减益"
		"drain":
			return "吸血 %d" % maxi(0, int(intent[1]) + int(enemy.get("strength", 0)))
		"rage":
			return "怒气 +%d" % int(intent[1])
		"entangle":
			return "缠绕 +%d" % int(intent[1])
		"multi":
			var parts: PackedStringArray = PackedStringArray()
			for sub in intent[1]:
				parts.append(_format_intent(sub as Array, enemy))
			return " + ".join(parts)
		_:
			return "未知意图"


func _power_label(p_key: String) -> String:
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


func _pick_from_array(arr: Array) -> String:
	if arr.is_empty():
		return ""
	return str(arr[rng.randi_range(0, arr.size() - 1)])


func _shuffle_strings(arr: Array[String]) -> void:
	for i in range(arr.size() - 1, 0, -1):
		var j: int = rng.randi_range(0, i)
		var tmp: String = arr[i]
		arr[i] = arr[j]
		arr[j] = tmp
