extends Node
## 单存档位读写管理器（Autoload: SaveManager）。
## 负责将 GameState 序列化为 JSON 写入 user:// 并支持读取恢复。

signal save_completed(ok: bool, message: String)
signal load_completed(ok: bool, message: String)

const DEFAULT_SAVE_PATH: String = "user://prototype_w1_save.json"


static func write_save_dict(payload: Dictionary, path: String = DEFAULT_SAVE_PATH) -> Error:
	var file: FileAccess = FileAccess.open(path, FileAccess.WRITE)
	if file == null:
		return FileAccess.get_open_error()
	var json_text: String = JSON.stringify(payload, "\t")
	file.store_string(json_text)
	file.close()
	return OK


static func read_save_dict(path: String = DEFAULT_SAVE_PATH) -> Dictionary:
	if not FileAccess.file_exists(path):
		return {}
	var raw_text: String = FileAccess.get_file_as_string(path)
	if raw_text.is_empty():
		return {}
	var parsed: Variant = JSON.parse_string(raw_text)
	if parsed is Dictionary:
		return parsed
	push_error("存档 JSON 解析失败: %s" % path)
	return {}


static func save_exists(path: String = DEFAULT_SAVE_PATH) -> bool:
	return FileAccess.file_exists(path)


static func remove_save(path: String = DEFAULT_SAVE_PATH) -> Error:
	if not FileAccess.file_exists(path):
		return OK
	var abs_path: String = ProjectSettings.globalize_path(path)
	return DirAccess.remove_absolute(abs_path)


func has_save(path: String = DEFAULT_SAVE_PATH) -> bool:
	return save_exists(path)


func save_current_game(path: String = DEFAULT_SAVE_PATH) -> Error:
	var gs: Node = _get_game_state()
	if gs == null:
		save_completed.emit(false, "GameState 尚未就绪")
		return ERR_UNAVAILABLE
	var payload: Dictionary = gs.call("to_dict")
	var err: Error = write_save_dict(payload, path)
	if err == OK:
		save_completed.emit(true, "已保存进度（%s）" % str(gs.get("current_scene_key")))
	else:
		save_completed.emit(false, "保存失败，错误码: %d" % err)
	return err


func load_current_game(path: String = DEFAULT_SAVE_PATH) -> bool:
	var gs: Node = _get_game_state()
	if gs == null:
		load_completed.emit(false, "GameState 尚未就绪")
		return false
	var payload: Dictionary = read_save_dict(path)
	if payload.is_empty():
		load_completed.emit(false, "未找到可用存档")
		return false
	var ok: bool = bool(gs.call("from_dict", payload))
	if ok:
		load_completed.emit(true, "已读取存档（%s）" % str(gs.get("current_scene_key")))
	else:
		load_completed.emit(false, "存档内容无效")
	return ok


func delete_save(path: String = DEFAULT_SAVE_PATH) -> Error:
	return remove_save(path)


func _get_game_state() -> Node:
	if is_inside_tree():
		return get_node_or_null("/root/GameState")
	return null
