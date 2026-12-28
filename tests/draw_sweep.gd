extends SceneTree
## Percorre o circuito inteiro e acha o pior caso de draw calls e primitivas, com
## HUD e botões na tela, nas câmeras de perseguição, capô e cabine.
## Precisa de renderizador (ex.: xvfb):
##   godot --fixed-fps 30 --path . --script res://tests/draw_sweep.gd -- --no-countdown --touch

const STEP_M := 100.0


func _initialize() -> void:
	await process_frame
	root.get_node("Settings").persist = false
	root.get_node("Audio").silence()
	var race: Node = (load("res://scenes/race.tscn") as PackedScene).instantiate()
	root.add_child(race)
	await process_frame
	var car: Variant = race.get_node("Car")
	var rig: Variant = race.get_node("CameraRig")
	race.set_physics_process(false)
	var budgets: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/budgets.json"))
	var failed := false
	for mode: Array in [["perseguição", 0], ["capô", 2], ["cabine", 3]]:
		rig.set_mode(mode[1])
		var worst_draws := 0
		var worst_prims := 0
		var worst_at := 0.0
		var s := 0.0
		while s < car.track.length:
			car.place(car.track.transform_at(s, 0.0, 0.05))
			rig.snap()
			for i in 3:
				await process_frame
			await RenderingServer.frame_post_draw
			var draws := RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
			if draws > worst_draws:
				worst_draws = draws
				worst_at = s
			worst_prims = maxi(worst_prims, RenderingServer.get_rendering_info(
					RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME))
			s += STEP_M
		var ok: bool = worst_draws <= int(budgets["draw_calls"]) and worst_prims <= int(budgets["primitives"])
		failed = failed or not ok
		print("%-12s pior draw calls %d (em %.0f m) / %d   primitivas %d / %d   %s" % [mode[0], worst_draws, worst_at,
				int(budgets["draw_calls"]), worst_prims, int(budgets["primitives"]), "OK" if ok else "ESTOUROU"])
	quit(1 if failed else 0)
