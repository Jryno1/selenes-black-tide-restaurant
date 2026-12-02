class_name DungeonMapGen
extends RefCounted
## 肉鸽纵式分叉地图生成与寻路校验（纯规则，无 UI 引用）。
## 依据：docs/10-design/W1数值清单.md 第六节、Shadorange/map/系统-肉鸽地图.md。

const COMBAT_NODE_TYPES: PackedStringArray = ["weak", "trio", "strong", "elite", "boss"]
const NON_COMBAT_NODE_TYPES: PackedStringArray = ["event", "shop"]


static func is_combat_node(node_type: String) -> bool:
	return COMBAT_NODE_TYPES.has(node_type)


static func is_special_node(node_type: String) -> bool:
	return node_type == "elite" or node_type == "boss"


static func node_label(node_type: String) -> String:
	match node_type:
		"weak":
			return "弱怪战"
		"trio":
			return "三小只"
		"strong":
			return "强怪战"
		"elite":
			return "精英战"
		"boss":
			return "Boss战"
		"event":
			return "问号事件"
		"shop":
			return "林中商店"
		_:
			return node_type


static func generate_block(
	block_idx: int,
	dungeon_cfg: Dictionary,
	rng: RandomNumberGenerator = null
) -> Array:
	var gen: RandomNumberGenerator = rng
	if gen == null:
		gen = RandomNumberGenerator.new()
		gen.randomize()

	var rules: Dictionary = dungeon_cfg.get("rules", {})
	var layers: int = int(rules.get("layers_per_block", 7))
	var min_nodes: int = int(rules.get("min_nodes_per_layer", 2))
	var max_nodes: int = int(rules.get("max_nodes_per_layer", 3))
	var elite_min_row: int = int(rules.get("elite_min_row_index", 1))
	var elite_max_row: int = int(rules.get("elite_max_row_index", 4))
	var boss_mode: String = str(rules.get("boss_row_mode", "fixed_layer_7"))

	var boss_row: int = layers - 1
	if boss_mode == "random_6_or_7" and layers >= 2:
		boss_row = layers - 2 if gen.randi_range(0, 1) == 0 else layers - 1
	var elite_row: int = gen.randi_range(elite_min_row, mini(elite_max_row, boss_row - 1))

	var weights: Dictionary = dungeon_cfg.get("node_weights", {})
	var rows: Array = []

	for r in range(layers):
		var count: int = gen.randi_range(min_nodes, max_nodes)
		var types: Array[String] = []
		if r == boss_row:
			types.append("boss")
			while types.size() < count:
				types.append("event" if gen.randf() < 0.4 else "weak")
		elif r == elite_row:
			types.append("elite")
			while types.size() < count:
				types.append("event" if gen.randf() < 0.4 else "weak")
		else:
			var has_shop: bool = false
			for _c in range(count):
				var picked: String = _pick_normal_node(r, block_idx, has_shop, weights, gen)
				if picked == "shop":
					has_shop = true
				types.append(picked)
			# 保证至少有一个可打或可走的常规节点
			var has_safe: bool = false
			for t in types:
				if not is_special_node(t):
					has_safe = true
					break
			if not has_safe:
				types[0] = "weak"

		_shuffle_strings(types, gen)
		var row_nodes: Array = []
		for col in range(types.size()):
			row_nodes.append({
				"id": "b%d_r%d_c%d" % [block_idx, r, col],
				"block": block_idx,
				"row": r,
				"layer": block_idx * layers + r + 1,
				"col": col,
				"type": types[col],
				"next_cols": [],
				"visited": false,
			})
		rows.append(row_nodes)

	# 连接相邻层边：仅允许 |next_col - col| <= 1，且保证无死路、无孤岛
	for r in range(layers - 1):
		var cur_row: Array = rows[r]
		var nxt_row: Array = rows[r + 1]
		var cur_len: int = cur_row.size()
		var nxt_len: int = nxt_row.size()

		var incoming_counts: Array[int] = []
		incoming_counts.resize(nxt_len)
		incoming_counts.fill(0)

		for c in range(cur_len):
			var allowed: Array[int] = _adjacent_cols(c, nxt_len)
			var chosen: Array[int] = []
			for nc in allowed:
				if gen.randf() < 0.65:
					chosen.append(nc)
			if chosen.is_empty():
				chosen.append(allowed[gen.randi_range(0, allowed.size() - 1)])
			chosen.sort()
			(cur_row[c] as Dictionary)["next_cols"] = chosen
			for nc in chosen:
				incoming_counts[nc] += 1

		# 修补没有任何入边的下层节点（仅从相邻列连入）
		for nc in range(nxt_len):
			if incoming_counts[nc] > 0:
				continue
			var valid_parents: Array[int] = _adjacent_cols(nc, cur_len)
			var p_col: int = valid_parents[gen.randi_range(0, valid_parents.size() - 1)]
			var next_list: Array = (cur_row[p_col] as Dictionary)["next_cols"]
			if not next_list.has(nc):
				next_list.append(nc)
				next_list.sort()
				incoming_counts[nc] += 1

	# 保证存在一条从第 1 层到第 7 层全程绕开精英和 Boss 的相邻列连通路径
	_ensure_bypass_path(rows)
	return rows


static func get_selectable_cols(run: RunState) -> Array[int]:
	var result: Array[int] = []
	if run.map_rows.is_empty():
		return result
	if run.layer_in_block < 0 or run.layer_in_block >= run.map_rows.size():
		return result
	if run.layer_in_block == 0 or run.current_col < 0:
		var first_row: Array = run.map_rows[0]
		for c in range(first_row.size()):
			result.append(c)
		return result
	var prev_row: Array = run.map_rows[run.layer_in_block - 1]
	if run.current_col >= prev_row.size():
		return result
	var prev_node: Dictionary = prev_row[run.current_col]
	for nc in prev_node.get("next_cols", []):
		result.append(int(nc))
	return result


static func has_safe_bypass_path(rows: Array) -> bool:
	if rows.is_empty():
		return false
	var reachable: Array[int] = []
	var first_row: Array = rows[0]
	for c in range(first_row.size()):
		if not is_special_node(str((first_row[c] as Dictionary)["type"])):
			reachable.append(c)
	for r in range(rows.size() - 1):
		if reachable.is_empty():
			return false
		var nxt_reachable: Array[int] = []
		var cur_row: Array = rows[r]
		var nxt_row: Array = rows[r + 1]
		for c in reachable:
			var next_cols: Array = (cur_row[c] as Dictionary).get("next_cols", [])
			for raw_nc in next_cols:
				var nc: int = int(raw_nc)
				if nc >= 0 and nc < nxt_row.size():
					if not is_special_node(str((nxt_row[nc] as Dictionary)["type"])):
						if not nxt_reachable.has(nc):
							nxt_reachable.append(nc)
		reachable = nxt_reachable
	return not reachable.is_empty()


static func can_retreat_now(run: RunState, dungeon_cfg: Dictionary) -> bool:
	if run.in_battle or run.run_finished:
		return false
	if run.stamina <= 0:
		return true
	var rules: Dictionary = dungeon_cfg.get("rules", {})
	if bool(rules.get("allow_retreat_on_any_map_node", false)):
		return true
	# 入口层或刚走完非战斗节点（问号事件 / 商店）时允许撤离回店
	if run.current_layer == 0:
		return true
	return NON_COMBAT_NODE_TYPES.has(run.last_node_type)


static func _ensure_bypass_path(rows: Array) -> void:
	if has_safe_bypass_path(rows):
		return
	var cur_col: int = _find_safe_col(rows[0], -1)
	for r in range(rows.size() - 1):
		var cur_row: Array = rows[r]
		var nxt_row: Array = rows[r + 1]
		var nxt_col: int = _find_safe_col(nxt_row, cur_col)
		var next_list: Array = (cur_row[cur_col] as Dictionary)["next_cols"]
		if not next_list.has(nxt_col):
			next_list.append(nxt_col)
			next_list.sort()
		cur_col = nxt_col


static func _find_safe_col(row: Array, prefer_near: int) -> int:
	var best: int = -1
	var best_dist: int = 99
	for c in range(row.size()):
		if is_special_node(str((row[c] as Dictionary)["type"])):
			continue
		if prefer_near < 0:
			return c
		var d: int = abs(c - prefer_near)
		if d <= 1 and d < best_dist:
			best = c
			best_dist = d
	if best >= 0:
		return best
	# 极端情况：若相邻列全是特殊节点，把最近列改为弱怪以确保满足相邻列绕路
	var fallback: int = clampi(prefer_near, 0, row.size() - 1) if prefer_near >= 0 else 0
	(row[fallback] as Dictionary)["type"] = "weak"
	return fallback


static func _adjacent_cols(col: int, target_len: int) -> Array[int]:
	var out: Array[int] = []
	for nc in range(maxi(0, col - 1), mini(target_len - 1, col + 1) + 1):
		out.append(nc)
	if out.is_empty() and target_len > 0:
		out.append(clampi(col, 0, target_len - 1))
	return out


static func _pick_normal_node(
	row_idx: int,
	block_idx: int,
	has_shop: bool,
	weights: Dictionary,
	gen: RandomNumberGenerator
) -> String:
	var candidates: Array[String] = ["weak", "event"]
	if block_idx > 0 or row_idx >= 2:
		candidates.append("trio")
		candidates.append("strong")
	if row_idx > 0 and not has_shop:
		candidates.append("shop")

	var total_w: int = 0
	for c in candidates:
		total_w += maxi(1, int(weights.get(c, 1)))
	var roll: int = gen.randi_range(1, maxi(1, total_w))
	var acc: int = 0
	for c in candidates:
		acc += maxi(1, int(weights.get(c, 1)))
		if roll <= acc:
			return c
	return "weak"


static func _shuffle_strings(arr: Array[String], gen: RandomNumberGenerator) -> void:
	for i in range(arr.size() - 1, 0, -1):
		var j: int = gen.randi_range(0, i)
		var tmp: String = arr[i]
		arr[i] = arr[j]
		arr[j] = tmp
