extends SceneTree
## Fotografa a corrida em movimento (HUD e botões inclusos).
## Uso: godot --fixed-fps 30 --path . --script res://tests/capture_race.gd -- <pasta> <vista>... --no-countdown --touch
## vista = nome:s,velocidade_kmh,camera,quadros[,esterço,freio_de_mão,sujeira,nitro,lateral,batida]


func _initialize() -> void:
	var args: PackedStringArray = []
	for a in OS.get_cmdline_user_args():
		if not a.begins_with("--"):
			args.append(a)
	var out := args[0]
	DirAccess.make_dir_recursive_absolute(out)
	await process_frame
	root.get_node("Settings").persist = false
	root.get_node("Audio").silence()
	var race: Node = (load("res://scenes/race.tscn") as PackedScene).instantiate()
	root.add_child(race)
	await process_frame
	var car: Variant = race.get_node("Car")
	var rig: Variant = race.get_node("CameraRig")
	var pilot: Variant = load("res://scripts/car/autopilot.gd").new()
	for i in range(1, args.size()):
		var parts := args[i].split(":")
		var v := parts[1].split_floats(",")
		var forced: bool = v.size() > 4
		car.place(car.track.transform_at(v[0], v[8] if v.size() > 8 else 0.0, 0.05))
		car.linear_velocity = -car.global_basis.z * v[1] / 3.6
		car.gear = 3
		car.visual.dirt = v[6] if v.size() > 6 else 0.1
		rig.set_mode(int(v[2]))
		for f in int(v[3]):
			race.autopilot = pilot
			if forced and f > int(v[3]) / 3:
				race.autopilot = null
				race.set_physics_process(false)
				car.steer = v[4]
				car.handbrake = v[5] > 0.5
				car.throttle = 0.8
				if v.size() > 7 and v[7] > 0.5:
					car.nitro = true
					car.nitro_charge = 1.0
			if v.size() > 9 and v[9] > 0.5 and f == int(v[3]) - 4:
				car.impact_direction = -car.global_basis.x  # como se raspasse o lado direito
				car.impact.emit(0.8)
			await process_frame
		race.set_physics_process(true)
		car.nitro = false
		await RenderingServer.frame_post_draw
		root.get_texture().get_image().save_png(out.path_join(parts[0] + ".png"))
		print("vista %s  v=%.0f km/h s=%.0f deriva=%.0f° draws=%d prims=%d" % [parts[0], car.speed * 3.6,
				car.track_s, rad_to_deg(car.drift_angle),
				RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME),
				RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME)])
	quit()
