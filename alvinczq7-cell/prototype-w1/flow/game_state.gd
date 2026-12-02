extends Node
## 全局状态容器（Autoload: GameState）。
## 组合规则层的 DemoState 与 RunState，并通过信号通知画面层刷新。

signal state_changed
signal phase_changed(new_phase: String)

const SAVE_VERSION: int = 1

const PHASE_TITLE: String = "title"
const PHASE_DUNGEON_RUN: String = "dungeon_run"
const PHASE_DAILY_DEMO: String = "daily_demo"
const PHASE_WEEK_SUMMARY: String = "week_summary"

var demo: DemoState = DemoState.new()
var run: RunState = RunState.new()
var phase: String = PHASE_TITLE
var current_scene_key: String = "title"
var config_snapshot: Dictionary = {}


func _ready() -> void:
	var loader: Node = _get_data_loader()
	if loader != null:
		var cfg: Dictionary = loader.call("get_w1_initial")
		reset_new_game(cfg)


func reset_new_game(cfg: Dictionary = {}, cards_cfg: Dictionary = {}) -> void:
	var resolved_cfg: Dictionary = cfg
	var resolved_cards: Dictionary = cards_cfg
	var loader: Node = _get_data_loader()
	if resolved_cfg.is_empty() and loader != null:
		resolved_cfg = loader.call("get_w1_initial")
	if resolved_cards.is_empty() and loader != null:
		resolved_cards = loader.call("get_cards_char1")
	config_snapshot = resolved_cfg.duplicate(true)
	demo.apply_initial_config(config_snapshot)
	run.apply_initial_config(config_snapshot, resolved_cards)
	phase = PHASE_TITLE
	current_scene_key = "title"
	state_changed.emit()
	phase_changed.emit(phase)


func _get_data_loader() -> Node:
	if is_inside_tree():
		return get_node_or_null("/root/DataLoader")
	return null


func set_phase(new_phase: String) -> void:
	if phase == new_phase:
		return
	phase = new_phase
	phase_changed.emit(phase)
	state_changed.emit()


func notify_changed() -> void:
	state_changed.emit()


func get_rule_value(key: String, default_value: Variant = null) -> Variant:
	var rules_cfg: Dictionary = config_snapshot.get("rules", {})
	return rules_cfg.get(key, default_value)


func to_dict() -> Dictionary:
	return {
		"save_version": SAVE_VERSION,
		"phase": phase,
		"current_scene_key": current_scene_key,
		"demo": demo.to_dict(),
		"run": run.to_dict(),
		"config_snapshot": config_snapshot.duplicate(true),
	}


func from_dict(data: Dictionary) -> bool:
	if data.is_empty():
		return false
	if not data.has("demo") or not data.has("run"):
		push_error("存档结构缺少 demo 或 run 字段")
		return false
	var raw_cfg: Variant = data.get("config_snapshot", {})
	if raw_cfg is Dictionary and not (raw_cfg as Dictionary).is_empty():
		config_snapshot = (raw_cfg as Dictionary).duplicate(true)
	phase = str(data.get("phase", PHASE_TITLE))
	current_scene_key = str(data.get("current_scene_key", "title"))
	demo.from_dict(data.get("demo", {}))
	run.from_dict(data.get("run", {}))
	state_changed.emit()
	phase_changed.emit(phase)
	return true
