class_name RunState
extends RefCounted
## 肉鸽单局（dungeon_run）纯数据状态模型（不引用任何 UI 节点或 SceneTree）。
## 字段命名严格遵循 AGENTS.md 第 6 节术语表，临时扩展键见 说明.md。

var in_run: bool = false
var character_id: String = ""
var current_layer: int = 0

var hp: int = 0
var max_hp: int = 0
var stamina: int = 0
var max_stamina: int = 0
var run_gold: int = 0

# 战斗通用数值状态（沿用 AGENTS.md 术语表）
var block: int = 0
var strength: int = 0
var dexterity: int = 0
var rage: int = 0
var bleed: int = 0
var slow: int = 0
var weak: int = 0

# 本局带回暂存掉落（回店时并入地窖）
var loot: Dictionary = {
	"meat": 0,
	"seasoning": 0,
	"special_item": 0,
}


func apply_initial_config(cfg: Dictionary) -> void:
	var rules_cfg: Dictionary = cfg.get("rules", {})
	var run_cfg: Dictionary = cfg.get("run", {})

	var stamina_mode: String = str(rules_cfg.get("initial_stamina_mode", "latest_130"))
	var stamina_options: Dictionary = rules_cfg.get("initial_stamina_options", {})
	var resolved_stamina: int = int(stamina_options.get(stamina_mode, 0))

	in_run = false
	character_id = str(run_cfg.get("character_id", ""))
	current_layer = 0

	max_hp = int(run_cfg.get("initial_hp", 0))
	hp = max_hp
	max_stamina = resolved_stamina
	stamina = max_stamina
	run_gold = int(run_cfg.get("initial_run_gold", 0))

	reset_combat_statuses()
	loot = {
		"meat": 0,
		"seasoning": 0,
		"special_item": 0,
	}


func reset_combat_statuses() -> void:
	block = 0
	strength = 0
	dexterity = 0
	rage = 0
	bleed = 0
	slow = 0
	weak = 0


func to_dict() -> Dictionary:
	return {
		"in_run": in_run,
		"character_id": character_id,
		"current_layer": current_layer,
		"hp": hp,
		"max_hp": max_hp,
		"stamina": stamina,
		"max_stamina": max_stamina,
		"run_gold": run_gold,
		"block": block,
		"strength": strength,
		"dexterity": dexterity,
		"rage": rage,
		"bleed": bleed,
		"slow": slow,
		"weak": weak,
		"loot": loot.duplicate(true),
	}


func from_dict(data: Dictionary) -> void:
	in_run = bool(data.get("in_run", false))
	character_id = str(data.get("character_id", ""))
	current_layer = int(data.get("current_layer", 0))

	hp = int(data.get("hp", 0))
	max_hp = int(data.get("max_hp", 0))
	stamina = int(data.get("stamina", 0))
	max_stamina = int(data.get("max_stamina", 0))
	run_gold = int(data.get("run_gold", 0))

	block = int(data.get("block", 0))
	strength = int(data.get("strength", 0))
	dexterity = int(data.get("dexterity", 0))
	rage = int(data.get("rage", 0))
	bleed = int(data.get("bleed", 0))
	slow = int(data.get("slow", 0))
	weak = int(data.get("weak", 0))

	var raw_loot: Dictionary = data.get("loot", {})
	loot = {
		"meat": int(raw_loot.get("meat", 0)),
		"seasoning": int(raw_loot.get("seasoning", 0)),
		"special_item": int(raw_loot.get("special_item", 0)),
	}
