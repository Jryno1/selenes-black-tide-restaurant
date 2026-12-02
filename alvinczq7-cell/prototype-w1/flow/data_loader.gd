extends Node
## 配置表加载器（Autoload: DataLoader）。
## 所有演示数值统一从 res://data/*.json 读取，不在代码中写死。

const DATA_DIR: String = "res://data/"
const W1_INITIAL_FILE: String = "w1_initial.json"
const DEMO_CONFIG_FILE: String = "demo_config.json"
const CARDS_CHAR1_FILE: String = "cards_char1.json"
const ENEMIES_MAP1_FILE: String = "enemies_map1.json"
const DUNGEON_CONFIG_FILE: String = "dungeon_config.json"

var _cache: Dictionary = {}


static func read_json_file(full_path: String) -> Dictionary:
	if not FileAccess.file_exists(full_path):
		push_error("配置文件不存在: %s" % full_path)
		return {}
	var raw_text: String = FileAccess.get_file_as_string(full_path)
	if raw_text.is_empty():
		push_error("配置文件为空: %s" % full_path)
		return {}
	var parsed: Variant = JSON.parse_string(raw_text)
	if parsed is Dictionary:
		return parsed
	push_error("配置文件 JSON 根节点不是对象: %s" % full_path)
	return {}


func load_json(relative_path: String, force_reload: bool = false) -> Dictionary:
	if not force_reload and _cache.has(relative_path):
		return (_cache[relative_path] as Dictionary).duplicate(true)
	var full_path: String = DATA_DIR.path_join(relative_path)
	var parsed: Dictionary = read_json_file(full_path)
	if not parsed.is_empty():
		_cache[relative_path] = parsed
	return parsed.duplicate(true)


func get_w1_initial(force_reload: bool = false) -> Dictionary:
	return load_json(W1_INITIAL_FILE, force_reload)


func get_demo_config(force_reload: bool = false) -> Dictionary:
	return load_json(DEMO_CONFIG_FILE, force_reload)


func get_cards_char1(force_reload: bool = false) -> Dictionary:
	return load_json(CARDS_CHAR1_FILE, force_reload)


func get_enemies_map1(force_reload: bool = false) -> Dictionary:
	return load_json(ENEMIES_MAP1_FILE, force_reload)


func get_dungeon_config(force_reload: bool = false) -> Dictionary:
	return load_json(DUNGEON_CONFIG_FILE, force_reload)


func clear_cache() -> void:
	_cache.clear()
