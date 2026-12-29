extends SceneTree
## Fotografa o carro parado na linha de largada, de vários ângulos.
## Uso: godot --path . --script res://tests/capture_car.gd -- <pasta> [sujeira] [esterço]
## Com o esterço informado, coloca a piloto e fotografa também a cabine.


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var out := args[0]
	DirAccess.make_dir_recursive_absolute(out)
	var world: Node3D = (load("res://scenes/world.tscn") as PackedScene).instantiate()
	root.add_child(world)
	await process_frame
	var track: Variant = load("res://scripts/core/track_data.gd").shared()
	var car: Node3D = load("res://scripts/car/car_visual.gd").new()
	root.add_child(car)
	car.global_transform = track.transform_at(track.spawn_s - 6.0, 0.0, 0.03)
	if args.size() > 1:
		car.set_dirt(args[1].to_float())
	var with_driver := args.size() > 2
	if with_driver:
		car.add_driver()
		car.set_steering(args[2].to_float())
	var camera := Camera3D.new()
	root.add_child(camera)
	camera.make_current()
	var views := {
		"car_front34": [Vector3(-3.3, 1.45, -4.3), Vector3(0, 0.6, -0.1), 40.0],
		"car_side": [Vector3(-6.4, 1.0, 0.0), Vector3(0, 0.65, 0.0), 40.0],
		"car_rear34": [Vector3(2.9, 1.7, 4.6), Vector3(0, 0.65, 0.2), 40.0],
		"car_top34": [Vector3(-2.6, 3.4, -3.2), Vector3(0, 0.7, 0.0), 40.0],
		"car_cockpit": [Vector3(-0.38, 1.10, 0.22), Vector3(-0.38, 0.93, -2.0), 72.0],
	}
	if with_driver:
		views.merge({
			# nome: câmera, alvo, fov, partes do carro escondidas
			"driver_side": [Vector3(-2.1, 1.05, 0.05), Vector3(-0.38, 0.80, 0.0), 40.0, ["Body", "Details"]],
			"driver_front": [Vector3(-0.38, 1.35, -1.9), Vector3(-0.38, 0.85, 0.0), 36.0, ["Details"]],
			"driver_top": [Vector3(-0.9, 2.3, -0.6), Vector3(-0.38, 0.7, 0.0), 40.0, ["Body", "Details"]],
			"driver_window": [Vector3(-2.6, 1.5, -1.6), Vector3(-0.38, 0.95, 0.1), 34.0, []],
		})
	for view: String in views:
		var v: Array = views[view]
		var hidden: Array = v[3] if v.size() > 3 else []
		for part: String in ["Body", "Details"]:
			(car.get_node(part) as Node3D).visible = not hidden.has(part)
		car.set_interior_view(view == "car_cockpit")
		camera.look_at_from_position(car.global_transform * (v[0] as Vector3),
				car.global_transform * (v[1] as Vector3), Vector3.UP)
		camera.fov = v[2]
		camera.near = 0.08
		for f in 3:
			await process_frame
		await RenderingServer.frame_post_draw
		root.get_texture().get_image().save_png(out.path_join(view + ".png"))
		print("vista ", view)
	quit()
