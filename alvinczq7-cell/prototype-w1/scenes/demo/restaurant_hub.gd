extends Control
## 餐厅日常经营主界面（骨架）。
## 展示从 data/w1_initial.json 加载到 GameState.demo 的初始经营数据与路由跳转。

@onready var _info_label: Label = %InfoLabel
@onready var _feedback_label: Label = %FeedbackLabel
@onready var _go_dungeon_button: Button = %GoDungeonButton
@onready var _week_summary_button: Button = %WeekSummaryButton
@onready var _save_button: Button = %SaveButton
@onready var _title_button: Button = %TitleButton


func _ready() -> void:
	_go_dungeon_button.pressed.connect(_on_go_dungeon_pressed)
	_week_summary_button.pressed.connect(_on_week_summary_pressed)
	_save_button.pressed.connect(_on_save_pressed)
	_title_button.pressed.connect(_on_title_pressed)
	if not GameState.state_changed.is_connected(_refresh):
		GameState.state_changed.connect(_refresh)
	_refresh()


func _refresh() -> void:
	var demo: DemoState = GameState.demo
	var staff_lines: PackedStringArray = PackedStringArray()
	for member in demo.staff:
		staff_lines.append("%s（×%.1f / %dh / 周薪 %d￥）" % [
			str(member.get("name", "雇员")),
			float(member.get("staff_multiplier", 1.0)),
			int(member.get("business_hours", 0)),
			int(member.get("weekly_wage", 0)),
		])
	var staff_text: String = "、".join(staff_lines) if not staff_lines.is_empty() else "无"
	var garden_state: String = "已收获" if demo.garden_harvested else "待收获（蔬菜 A:%d / B:%d / C:%d）" % [
		int(demo.garden_crop.get("veg_a", 0)),
		int(demo.garden_crop.get("veg_b", 0)),
		int(demo.garden_crop.get("veg_c", 0)),
	]
	_info_label.text = (
		"【餐厅经营主界面 · 灰盒骨架】\n"
		+ "当前时间：第 %d 周 第 %d 天 ｜ 剩余行动力：%d\n"
		+ "餐厅规模：%d 楼 ｜ %d 桌 × %d 座 = %d 座 ｜ 灶位：%d\n"
		+ "在岗雇员：%s\n"
		+ "已学会菜单：%s\n"
		+ "魔法菜园（%d 格）：%s\n"
		+ "（第 2 步接入菜园一键收获、每日计划单与产能/风评结算）"
	) % [
		demo.week,
		demo.day,
		demo.action_point,
		demo.floor,
		demo.table_count,
		demo.seats_per_table,
		demo.seat_count,
		demo.stove_slot,
		staff_text,
		", ".join(demo.menu),
		demo.garden_plot_count,
		garden_state,
	]


func _on_go_dungeon_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_DUNGEON_MAP)


func _on_week_summary_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_WEEK_SUMMARY)


func _on_save_pressed() -> void:
	var err: Error = SaveManager.save_current_game()
	_feedback_label.text = "保存成功（重开点「读取存档」将回到经营主界面）" if err == OK else "保存失败"


func _on_title_pressed() -> void:
	SceneRouter.go_to(SceneRouter.KEY_TITLE)
