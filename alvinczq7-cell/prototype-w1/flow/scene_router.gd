extends Node
## 场景切换路由（Autoload: SceneRouter）。
## 统一管理骨架与后续全部模块的场景路径、阶段同步与切换通知。

signal scene_changed(scene_key: String)

const KEY_TITLE: String = "title"
const KEY_DUNGEON_MAP: String = "dungeon_map"
const KEY_DUNGEON_BATTLE: String = "dungeon_battle"
const KEY_RESTAURANT_HUB: String = "restaurant_hub"
const KEY_WEEK_SUMMARY: String = "week_summary"

const SCENES: Dictionary = {
	KEY_TITLE: "res://scenes/title.tscn",
	KEY_DUNGEON_MAP: "res://scenes/run/dungeon_map.tscn",
	KEY_DUNGEON_BATTLE: "res://scenes/run/dungeon_battle.tscn",
	KEY_RESTAURANT_HUB: "res://scenes/demo/restaurant_hub.tscn",
	KEY_WEEK_SUMMARY: "res://scenes/demo/week_summary.tscn",
}

const SCENE_PHASES: Dictionary = {
	KEY_TITLE: "title",
	KEY_DUNGEON_MAP: "dungeon_run",
	KEY_DUNGEON_BATTLE: "dungeon_run",
	KEY_RESTAURANT_HUB: "daily_demo",
	KEY_WEEK_SUMMARY: "week_summary",
}

const BASE_VIEWPORT_SIZE: Vector2i = Vector2i(960, 540)


func _ready() -> void:
	if DisplayServer.get_name() != "headless":
		call_deferred("_fit_window_to_screen")


func _unhandled_input(event: InputEvent) -> void:
	if DisplayServer.get_name() == "headless":
		return
	if event is InputEventKey:
		var key_event: InputEventKey = event as InputEventKey
		if key_event.pressed and not key_event.echo and key_event.keycode == KEY_F11:
			toggle_fullscreen()
			get_viewport().set_input_as_handled()


func toggle_fullscreen() -> void:
	var mode: DisplayServer.WindowMode = DisplayServer.window_get_mode()
	if mode == DisplayServer.WINDOW_MODE_FULLSCREEN or mode == DisplayServer.WINDOW_MODE_EXCLUSIVE_FULLSCREEN:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)
		call_deferred("_fit_window_to_screen")
	else:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN)


func _fit_window_to_screen() -> void:
	if DisplayServer.window_get_mode() != DisplayServer.WINDOW_MODE_WINDOWED:
		return
	var screen_idx: int = DisplayServer.window_get_current_screen()
	var usable: Rect2i = DisplayServer.screen_get_usable_rect(screen_idx)
	# 给窗口边框与标题栏预留安全余量，避免在 1080p 桌面上标题栏出屏或 integer 缩放退回黑边
	var frame_margin: Vector2i = Vector2i(16, 48)
	var available: Vector2i = usable.size - frame_margin
	var max_scale_x: int = max(1, available.x / BASE_VIEWPORT_SIZE.x)
	var max_scale_y: int = max(1, available.y / BASE_VIEWPORT_SIZE.y)
	var best_scale: int = mini(max_scale_x, max_scale_y)
	var target_size: Vector2i = BASE_VIEWPORT_SIZE * best_scale
	DisplayServer.window_set_size(target_size)
	var centered_pos: Vector2i = usable.position + (usable.size - target_size) / 2
	centered_pos.y = maxi(usable.position.y + 32, centered_pos.y)
	DisplayServer.window_set_position(centered_pos)


static func get_all_scene_keys() -> Array[String]:
	var keys: Array[String] = []
	for key in SCENES.keys():
		keys.append(str(key))
	return keys


static func get_scene_path(scene_key: String) -> String:
	return str(SCENES.get(scene_key, ""))


static func has_scene(scene_key: String) -> bool:
	return SCENES.has(scene_key)


func go_to(scene_key: String) -> Error:
	if not has_scene(scene_key):
		push_error("未知的场景键: %s" % scene_key)
		return ERR_DOES_NOT_EXIST
	var target_path: String = get_scene_path(scene_key)
	var gs: Node = _get_game_state()
	if gs != null:
		gs.set("current_scene_key", scene_key)
		var target_phase: String = str(SCENE_PHASES.get(scene_key, "title"))
		gs.call("set_phase", target_phase)
	var err: Error = get_tree().change_scene_to_file(target_path)
	if err != OK:
		push_error("场景切换失败 (%s -> %s)，错误码: %d" % [scene_key, target_path, err])
		return err
	scene_changed.emit(scene_key)
	return OK


func resume_from_state() -> Error:
	var gs: Node = _get_game_state()
	var target_key: String = str(gs.get("current_scene_key")) if gs != null else KEY_TITLE
	if not has_scene(target_key):
		target_key = KEY_TITLE
	return go_to(target_key)


func _get_game_state() -> Node:
	if is_inside_tree():
		return get_node_or_null("/root/GameState")
	return null
