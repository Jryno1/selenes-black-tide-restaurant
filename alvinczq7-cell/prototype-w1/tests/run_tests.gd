extends SceneTree
## 规则层与骨架无头自动测试入口。
## 运行方式（在仓库根目录执行）：
##   godot_console --headless --path alvinczq7-cell/prototype-w1 --script res://tests/run_tests.gd

func _init() -> void:
	var suites: Array[Dictionary] = [
		{"name": "TestSkeleton", "instance": TestSkeleton.new()},
		{"name": "TestDemoRules", "instance": TestDemoRules.new()},
		{"name": "TestRunRules", "instance": TestRunRules.new()},
	]

	var total_passed: int = 0
	var total_failed: int = 0

	print("========================================")
	print(" prototype-w1 自动测试开始")
	print("========================================")

	for suite in suites:
		var suite_name: String = str(suite["name"])
		var runner: RefCounted = suite["instance"] as RefCounted
		var result: Dictionary = runner.call("run_all")
		var p: int = int(result.get("passed", 0))
		var f: int = int(result.get("failed", 0))
		total_passed += p
		total_failed += f
		print("[%s] 通过: %d, 失败: %d" % [suite_name, p, f])
		var fail_list: Array = result.get("failures", [])
		for msg in fail_list:
			printerr("  ", msg)

	print("========================================")
	print(" 总计 -> 通过: %d, 失败: %d" % [total_passed, total_failed])
	print("========================================")

	quit(0 if total_failed == 0 else 1)
