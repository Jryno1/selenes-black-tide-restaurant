class_name DemoState
extends RefCounted
## 经营侧纯数据状态模型（不引用任何 UI 节点或 SceneTree）。
## 字段命名严格遵循 AGENTS.md 第 6 节术语表，临时扩展键见 说明.md。

var week: int = 1
var day: int = 0
var gold: int = 0
var reputation: float = 0.0
var action_point: int = 0

var floor: int = 1
var table_count: int = 0
var seats_per_table: int = 0
var seat_count: int = 0

var stove_slot: int = 0
var kitchen_level: int = 1
var staff: Array[Dictionary] = []

var meat_capacity: int = 0
var veg_capacity: int = 0

# 地窖食材库存（肉、调料、特殊道具与蔬菜 A/B/C）
var ingredient: Dictionary = {
	"meat": 0,
	"seasoning": 0,
	"special_item": 0,
	"veg_a": 0,
	"veg_b": 0,
	"veg_c": 0,
}

# 魔法菜园（W1 开局爷爷留下的已成熟批次）
var garden_plot_count: int = 0
var garden_harvested: bool = false
var garden_crop: Dictionary = {
	"veg_a": 0,
	"veg_b": 0,
	"veg_c": 0,
}

var menu: Array[String] = []
var daily_plan: Dictionary = {}
var run_completed_this_week: bool = false

# 周统计（供周结算面板展示）
var week_income: int = 0
var week_expense: int = 0
var week_settled: bool = false
var day_logs: Array[Dictionary] = []


func apply_initial_config(cfg: Dictionary) -> void:
	var demo_cfg: Dictionary = cfg.get("demo", {})
	week = int(demo_cfg.get("initial_week", 1))
	day = int(demo_cfg.get("initial_day", 0))
	gold = int(demo_cfg.get("initial_gold", 0))
	reputation = float(demo_cfg.get("initial_reputation", 0.0))
	action_point = int(demo_cfg.get("initial_action_point", 0))

	floor = int(demo_cfg.get("initial_floor", 1))
	table_count = int(demo_cfg.get("table_count", 0))
	seats_per_table = int(demo_cfg.get("seats_per_table", 0))
	seat_count = int(demo_cfg.get("initial_seat_count", table_count * seats_per_table))

	stove_slot = int(demo_cfg.get("initial_stove_slot", 0))
	kitchen_level = int(demo_cfg.get("initial_kitchen_level", 1))

	staff.clear()
	var raw_staff: Array = demo_cfg.get("initial_staff", [])
	for entry in raw_staff:
		if entry is Dictionary:
			staff.append(entry.duplicate(true))

	var cellar_cfg: Dictionary = demo_cfg.get("cellar", {})
	meat_capacity = int(cellar_cfg.get("meat_capacity", 0))
	veg_capacity = int(cellar_cfg.get("veg_capacity", 0))
	ingredient = {
		"meat": int(cellar_cfg.get("initial_meat", 0)),
		"seasoning": int(cellar_cfg.get("initial_seasoning", 0)),
		"special_item": int(cellar_cfg.get("initial_special_item", 0)),
		"veg_a": int(cellar_cfg.get("initial_veg_a", 0)),
		"veg_b": int(cellar_cfg.get("initial_veg_b", 0)),
		"veg_c": int(cellar_cfg.get("initial_veg_c", 0)),
	}

	var garden_cfg: Dictionary = demo_cfg.get("garden", {})
	garden_plot_count = int(garden_cfg.get("plot_count", 0))
	garden_harvested = not bool(garden_cfg.get("ready_to_harvest", true))
	var raw_crop: Dictionary = garden_cfg.get("initial_crop", {})
	garden_crop = {
		"veg_a": int(raw_crop.get("veg_a", 0)),
		"veg_b": int(raw_crop.get("veg_b", 0)),
		"veg_c": int(raw_crop.get("veg_c", 0)),
	}

	menu.clear()
	var raw_recipes: Array = demo_cfg.get("unlocked_recipes", [])
	for recipe_id in raw_recipes:
		menu.append(str(recipe_id))

	daily_plan.clear()
	for dish_id in menu:
		daily_plan[dish_id] = 0

	run_completed_this_week = false
	week_income = 0
	week_expense = 0
	week_settled = false
	day_logs.clear()


func get_total_veg() -> int:
	return int(ingredient.get("veg_a", 0)) + int(ingredient.get("veg_b", 0)) + int(ingredient.get("veg_c", 0))


func get_total_weekly_wage() -> int:
	var total: int = 0
	for member in staff:
		total += int(member.get("weekly_wage", 0))
	return total


func to_dict() -> Dictionary:
	var staff_copy: Array[Dictionary] = []
	for member in staff:
		staff_copy.append(member.duplicate(true))
	var logs_copy: Array[Dictionary] = []
	for log_entry in day_logs:
		logs_copy.append(log_entry.duplicate(true))
	return {
		"week": week,
		"day": day,
		"gold": gold,
		"reputation": reputation,
		"action_point": action_point,
		"floor": floor,
		"table_count": table_count,
		"seats_per_table": seats_per_table,
		"seat_count": seat_count,
		"stove_slot": stove_slot,
		"kitchen_level": kitchen_level,
		"staff": staff_copy,
		"meat_capacity": meat_capacity,
		"veg_capacity": veg_capacity,
		"ingredient": ingredient.duplicate(true),
		"garden_plot_count": garden_plot_count,
		"garden_harvested": garden_harvested,
		"garden_crop": garden_crop.duplicate(true),
		"menu": menu.duplicate(),
		"daily_plan": daily_plan.duplicate(true),
		"run_completed_this_week": run_completed_this_week,
		"week_income": week_income,
		"week_expense": week_expense,
		"week_settled": week_settled,
		"day_logs": logs_copy,
	}


func from_dict(data: Dictionary) -> void:
	week = int(data.get("week", 1))
	day = int(data.get("day", 0))
	gold = int(data.get("gold", 0))
	reputation = float(data.get("reputation", 0.0))
	action_point = int(data.get("action_point", 0))

	floor = int(data.get("floor", 1))
	table_count = int(data.get("table_count", 0))
	seats_per_table = int(data.get("seats_per_table", 0))
	seat_count = int(data.get("seat_count", 0))

	stove_slot = int(data.get("stove_slot", 0))
	kitchen_level = int(data.get("kitchen_level", 1))

	staff.clear()
	var raw_staff: Array = data.get("staff", [])
	for member in raw_staff:
		if member is Dictionary:
			staff.append(member.duplicate(true))

	meat_capacity = int(data.get("meat_capacity", 0))
	veg_capacity = int(data.get("veg_capacity", 0))

	var raw_ing: Dictionary = data.get("ingredient", {})
	ingredient = {
		"meat": int(raw_ing.get("meat", 0)),
		"seasoning": int(raw_ing.get("seasoning", 0)),
		"special_item": int(raw_ing.get("special_item", 0)),
		"veg_a": int(raw_ing.get("veg_a", 0)),
		"veg_b": int(raw_ing.get("veg_b", 0)),
		"veg_c": int(raw_ing.get("veg_c", 0)),
	}

	garden_plot_count = int(data.get("garden_plot_count", 0))
	garden_harvested = bool(data.get("garden_harvested", false))
	var raw_crop: Dictionary = data.get("garden_crop", {})
	garden_crop = {
		"veg_a": int(raw_crop.get("veg_a", 0)),
		"veg_b": int(raw_crop.get("veg_b", 0)),
		"veg_c": int(raw_crop.get("veg_c", 0)),
	}

	menu.clear()
	for dish_id in data.get("menu", []):
		menu.append(str(dish_id))

	daily_plan.clear()
	var raw_plan: Dictionary = data.get("daily_plan", {})
	for key in raw_plan.keys():
		daily_plan[str(key)] = int(raw_plan[key])

	run_completed_this_week = bool(data.get("run_completed_this_week", false))
	week_income = int(data.get("week_income", 0))
	week_expense = int(data.get("week_expense", 0))
	week_settled = bool(data.get("week_settled", false))
	day_logs.clear()
	var raw_logs: Array = data.get("day_logs", [])
	for log_entry in raw_logs:
		if log_entry is Dictionary:
			day_logs.append(log_entry.duplicate(true))
