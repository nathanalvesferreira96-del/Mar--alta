# Medição de quadro + orçamento de draw calls e memória.
# Base: awesome-gamedev-agent-skills, performance-optimization/assets/frame_stats.gd
# (Apache-2.0, ver tests/skill_checks/LICENSE). Acrescentado: leitura de draw calls,
# primitivas, memória de vídeo/textura/estática e comparação com tests/budgets.json.
#
# CPU (scripts + física), sem GPU:
#   godot --headless --fixed-fps 60 --path . --script res://tests/frame_stats.gd -- res://scenes/race.tscn 600 16.67 --autopilot
# Draw calls e memória (precisa de renderizador, ex.: xvfb):
#   godot --path . --script res://tests/frame_stats.gd -- res://scenes/race.tscn 120 16.67 --autopilot
extends SceneTree

const BUDGET_FILE := "res://tests/budgets.json"


func _initialize() -> void:
	var args: Array[String] = []
	for a in OS.get_cmdline_user_args():
		if not a.begins_with("--"):
			args.append(a)
	var scene_path := args[0] if not args.is_empty() else "res://scenes/race.tscn"
	var frames := args[1].to_int() if args.size() > 1 else 600
	var budget_ms := args[2].to_float() if args.size() > 2 else 1000.0 / 60.0
	if (args.size() > 3 or (args.size() > 1 and not args[1].is_valid_int())
			or (args.size() > 2 and not args[2].is_valid_float())
			or frames < 1 or not is_finite(budget_ms) or budget_ms <= 0):
		printerr("Expected a scene, a positive sample count and a positive frame budget in ms.")
		quit(2)
		return

	OS.low_processor_usage_mode_sleep_usec = 0
	Engine.max_fps = 0
	await process_frame
	if not ResourceLoader.exists(scene_path, "PackedScene") or change_scene_to_file(scene_path) != OK:
		printerr("Could not load benchmark scene: ", scene_path)
		quit(2)
		return
	await scene_changed
	for i in 60:  # Leave startup out of the steady-state measurement.
		await process_frame
	var ms := PackedFloat64Array()
	var max_draws := 0
	var max_prims := 0
	var last := Time.get_ticks_usec()
	for i in frames:
		await process_frame
		var now := Time.get_ticks_usec()
		ms.append((now - last) / 1000.0)
		last = now
		max_draws = maxi(max_draws, RenderingServer.get_rendering_info(
				RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME))
		max_prims = maxi(max_prims, RenderingServer.get_rendering_info(
				RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME))

	ms.sort()
	var total := 0.0
	for value in ms:
		total += value
	# Nearest rank. On 100 samples, the 95th observation has index 94.
	var p95 := ms[ceili(frames * 0.95) - 1]
	var p99 := ms[ceili(frames * 0.99) - 1]
	var over := frames - ms.bsearch(budget_ms, false)
	print("FRAME avg=%.3fms p95=%.3fms p99=%.3fms max=%.3fms over_budget=%d/%d"
			% [total / frames, p95, p99, ms[-1], over, frames])

	var adapter := RenderingServer.get_video_adapter_name()
	var software := adapter.containsn("llvmpipe") or adapter.containsn("swiftshader")
	var measured := {
		"draw_calls": max_draws,
		"primitives": max_prims,
		"texture_mem_mb": RenderingServer.get_rendering_info(
				RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED) / 1048576.0,
		"video_mem_mb": RenderingServer.get_rendering_info(
				RenderingServer.RENDERING_INFO_VIDEO_MEM_USED) / 1048576.0,
		"static_mem_mb": Performance.get_monitor(Performance.MEMORY_STATIC) / 1048576.0,
	}
	var failed := false
	var budgets: Dictionary = {}
	if FileAccess.file_exists(BUDGET_FILE):
		budgets = JSON.parse_string(FileAccess.get_file_as_string(BUDGET_FILE))
	for key: String in measured:
		var value: float = measured[key]
		var limit: float = budgets.get(key, -1.0)
		var status := "sem orçamento"
		if value <= 0.0:
			status = "não medido (headless, sem GPU)"
		elif limit > 0.0:
			status = "OK" if value <= limit else "ESTOUROU"
			if value > limit:
				failed = true
		print("BUDGET %-15s %10.1f / %10.1f  %s" % [key, value, limit, status])
	if software:
		print("NOTA: renderizador por software (%s): tempos de quadro não representam o celular." % adapter)
	elif p95 > budget_ms:
		failed = true
	# solta a cena e o áudio antes de sair, para o motor não acusar sobras
	if current_scene:
		current_scene.queue_free()
	var audio := root.get_node_or_null("Audio")
	if audio:
		audio.call("silence")
	for i in 4:
		await process_frame
	quit(1 if failed else 0)
