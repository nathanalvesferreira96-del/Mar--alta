extends SceneTree
## Fotografa a tela do festival. Uso: ... --script res://tests/capture_title.gd -- <pasta>


func _initialize() -> void:
	var out: String = OS.get_cmdline_user_args()[0]
	DirAccess.make_dir_recursive_absolute(out)
	root.get_node("Audio").call("silence")
	root.get_node("Settings").set("persist", false)
	change_scene_to_file("res://scenes/title.tscn")
	_shoot(out)


func _shoot(out: String) -> void:
	for f in 40:
		await process_frame
	await RenderingServer.frame_post_draw
	root.get_viewport().get_texture().get_image().save_png(out.path_join("title.png"))
	print("vista title  draws=", RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME),
			" prims=", RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME))
	current_scene.free()
	quit()
