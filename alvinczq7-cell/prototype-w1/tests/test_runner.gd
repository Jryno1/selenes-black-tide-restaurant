extends Node
## 带完整 Autoload 环境的集成测试入口场景。
## 运行方式：
##   godot_console --headless --path alvinczq7-cell/prototype-w1 res://tests/test_runner.tscn

const RunnerScript: Script = preload("res://tests/test_runner.gd")


func _ready() -> void:
	# 当本节点作为 current_scene 启动时，挂载一个常驻副本到 /root，
	# 防止 SceneRouter.go_to() 调用 change_scene_to_file() 销毁当前场景时中断测试流程。
	if get_tree().current_scene == self:
		var runner: Node = RunnerScript.new()
		runner.name = "HeadlessTestWorker"
		get_tree().root.call_deferred("add_child", runner)
		return
	call_deferred("_run")


func _run() -> void:
	var suite: TestSkeleton = TestSkeleton.new()
	var result: Dictionary = suite.run_all(true)
	var passed: int = int(result.get("passed", 0))
	var failed: int = int(result.get("failed", 0))

	var demo_suite: TestDemoRules = TestDemoRules.new()
	var demo_res: Dictionary = demo_suite.run_all()
	passed += int(demo_res.get("passed", 0))
	failed += int(demo_res.get("failed", 0))

	var run_suite: TestRunRules = TestRunRules.new()
	var run_res: Dictionary = run_suite.run_all()
	passed += int(run_res.get("passed", 0))
	failed += int(run_res.get("failed", 0))

	print("========================================")
	print(" prototype-w1 完整环境集成测试")
	print("========================================")
	print("[TestSkeleton + TestDemoRules + TestRunRules + SceneInstantiate] 通过: %d, 失败: %d" % [passed, failed])
	for msg in result.get("failures", []):
		printerr("  ", msg)
	for msg in demo_res.get("failures", []):
		printerr("  ", msg)
	for msg in run_res.get("failures", []):
		printerr("  ", msg)

	# 验证运行时通过 SceneRouter 遍历全部 5 个核心场景
	var route_ok: bool = true
	var route_sequence: Array[String] = [
		SceneRouter.KEY_DUNGEON_MAP,
		SceneRouter.KEY_DUNGEON_BATTLE,
		SceneRouter.KEY_RESTAURANT_HUB,
		SceneRouter.KEY_WEEK_SUMMARY,
		SceneRouter.KEY_TITLE,
	]
	for key in route_sequence:
		var err: Error = SceneRouter.go_to(key)
		if err != OK:
			printerr("  FAIL: SceneRouter.go_to(%s) 返回错误码 %d" % [key, err])
			route_ok = false
			failed += 1
		else:
			passed += 1
			await get_tree().process_frame
			await get_tree().process_frame

	print("[SceneRouter 场景遍历] 结果: %s（累计通过: %d, 失败: %d）" % [
		"PASS" if route_ok else "FAIL",
		passed,
		failed,
	])
	print("========================================")
	get_tree().quit(0 if failed == 0 else 1)
