extends SceneTree
## Fotografa a piloto com a luz de apresentação (chave fria, preenchimento quente e dois
## recortes) sobre fundo transparente. Depois: python3 tools/gen_poster.py
## Uso: godot --path . --script res://tools/render_poster.gd


func _initialize() -> void:
	root.get_node("Audio").silence()
	var viewport := SubViewport.new()
	viewport.size = Vector2i(900, 1000)
	viewport.own_world_3d = true
	viewport.transparent_bg = true
	viewport.msaa_3d = Viewport.MSAA_4X
	viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(viewport)

	var env := Environment.new()
	env.background_mode = Environment.BG_CLEAR_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.45, 0.5, 0.7)
	env.ambient_light_energy = 0.35
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	var world_env := WorldEnvironment.new()
	world_env.environment = env
	viewport.add_child(world_env)
	_add_light(viewport, Vector3(-32, 38, 0), 1.25, Color(0.80, 0.88, 1.0), true)  # chave fria
	_add_light(viewport, Vector3(-8, -50, 0), 0.45, Color(1.0, 0.72, 0.50), false)  # preenchimento quente
	_add_light(viewport, Vector3(-18, 140, 0), 2.2, Color(1.0, 0.45, 0.32), false)  # recorte coral
	_add_light(viewport, Vector3(-18, -140, 0), 2.0, Color(0.35, 0.85, 0.95), false)  # recorte azul

	var pilot: Node3D = load("res://scripts/pilot/pilot.gd").new()
	viewport.add_child(pilot)
	await process_frame  # o nó só fica pronto no primeiro quadro
	pilot.call("pose_relaxed")
	pilot.rotation_degrees.y = -14.0

	var camera := Camera3D.new()
	viewport.add_child(camera)
	camera.look_at_from_position(Vector3(0.12, 1.42, 1.9), Vector3(0.0, 1.34, 0.0), Vector3.UP)
	camera.fov = 29.0
	camera.make_current()
	for f in 4:
		await process_frame
	await RenderingServer.frame_post_draw
	DirAccess.make_dir_recursive_absolute("res://build")
	viewport.get_texture().get_image().save_png("res://build/poster_pilot.png")
	print("pôster: build/poster_pilot.png")
	viewport.queue_free()
	await process_frame
	quit()


func _add_light(parent: Node, degrees: Vector3, energy: float, color: Color, shadow: bool) -> void:
	var light := DirectionalLight3D.new()
	light.rotation_degrees = degrees
	light.light_energy = energy
	light.light_color = color
	light.shadow_enabled = shadow
	light.directional_shadow_max_distance = 8.0
	light.shadow_blur = 2.0
	parent.add_child(light)
