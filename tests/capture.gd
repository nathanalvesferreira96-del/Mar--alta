extends SceneTree
## Renderiza vistas de uma cena em PNG, para conferência visual.
## Uso: godot --path . --script res://tests/capture.gd -- <cena> <pasta> <vista>...
## vista = nome:s,lateral,altura,s_alvo,lat_alvo,alt_alvo[,fov]  (coordenadas da pista)


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	_log("início")
	var scene := (load(args[0]) as PackedScene).instantiate()
	root.add_child(scene)
	_log("cena instanciada")
	var out := args[1]
	DirAccess.make_dir_recursive_absolute(out)
	await process_frame
	root.get_node("Audio").silence()
	var track: Variant = load("res://scripts/core/track_data.gd").shared()
	var camera := Camera3D.new()
	root.add_child(camera)
	camera.far = 3000.0
	camera.make_current()
	for i in range(2, args.size()):
		var parts := args[i].split(":")
		var v := parts[1].split_floats(",")
		var from: Vector3 = track.transform_at(v[0], v[1], v[2]).origin
		var to: Vector3 = track.transform_at(v[3], v[4], v[5]).origin
		camera.look_at_from_position(from, to, Vector3.UP)
		camera.fov = v[6] if v.size() > 6 else 68.0
		for f in 3:
			await process_frame
			_log("%s quadro %d" % [parts[0], f])
		await RenderingServer.frame_post_draw
		root.get_texture().get_image().save_png(out.path_join(parts[0] + ".png"))
		print("vista ", parts[0], " draws=", RenderingServer.get_rendering_info(
				RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME), " prims=",
				RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME))
	quit()


func _log(text: String) -> void:
	print("[%7.1f s] %s" % [Time.get_ticks_msec() / 1000.0, text])
