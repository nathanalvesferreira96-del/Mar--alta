extends SceneTree
## Fotografa a piloto num estúdio com luz neutra, para conferir malha e texturas.
## Uso: godot --path . --script res://tests/capture_pilot.gd -- <pasta> [vistas] [capacete]


const VIEWS := {
	# nome: [posição da câmera, alvo, fov vertical, largura, altura]
	"full": [Vector3(0.0, 0.93, 3.9), Vector3(0.0, 0.90, 0.0), 28.0, 800, 1100],
	"tq": [Vector3(2.5, 1.10, 3.0), Vector3(0.0, 0.90, 0.0), 28.0, 800, 1100],
	"back": [Vector3(0.0, 0.93, -3.9), Vector3(0.0, 0.90, 0.0), 28.0, 800, 1100],
	"side": [Vector3(3.9, 0.93, 0.0), Vector3(0.0, 0.90, 0.0), 28.0, 800, 1100],
	"face": [Vector3(0.0, 1.61, 0.85), Vector3(0.0, 1.615, 0.0), 24.0, 900, 900],
	"face_tq": [Vector3(0.52, 1.66, 0.70), Vector3(0.0, 1.615, 0.0), 24.0, 900, 900],
	"face_side": [Vector3(0.9, 1.63, 0.0), Vector3(0.0, 1.615, 0.0), 24.0, 900, 900],
	"half": [Vector3(0.75, 1.42, 1.85), Vector3(0.0, 1.30, 0.0), 30.0, 900, 1000],
	"hand": [Vector3(0.75, 0.98, 0.75), Vector3(0.55, 0.93, 0.0), 24.0, 800, 800],
	"feet": [Vector3(0.9, 0.55, 1.1), Vector3(0.0, 0.10, 0.03), 30.0, 900, 700],
}


func _initialize() -> void:
	root.get_node("Audio").silence()
	var args := OS.get_cmdline_user_args()
	var out := args[0]
	var wanted: PackedStringArray = args[1].split(",") if args.size() > 1 else PackedStringArray(VIEWS.keys())
	var helmet := args.size() > 2 and args[2] == "1"
	DirAccess.make_dir_recursive_absolute(out)

	var viewport := SubViewport.new()
	viewport.own_world_3d = true
	viewport.msaa_3d = Viewport.MSAA_4X
	viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(viewport)

	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.36, 0.37, 0.39)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.8, 0.82, 0.86)
	env.ambient_light_energy = 0.55
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	var world_env := WorldEnvironment.new()
	world_env.environment = env
	viewport.add_child(world_env)
	_add_light(viewport, Vector3(-35, 30, 0), 1.0, Color(1.0, 0.97, 0.93), true)
	_add_light(viewport, Vector3(-15, -55, 0), 0.35, Color(0.85, 0.9, 1.0), false)
	_add_light(viewport, Vector3(-30, 165, 0), 0.6, Color(1.0, 0.95, 0.9), false)

	var floor_mesh := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(6, 6)
	floor_mesh.mesh = plane
	var floor_material := StandardMaterial3D.new()
	floor_material.albedo_color = Color(0.3, 0.3, 0.31)
	floor_material.roughness = 0.9
	floor_mesh.material_override = floor_material
	viewport.add_child(floor_mesh)

	var pilot: Node3D = (load("res://assets/models/pilot.glb") as PackedScene).instantiate()
	viewport.add_child(pilot)
	var material := ORMMaterial3D.new()
	material.albedo_texture = load("res://assets/pilot/nara_albedo.png")
	material.normal_enabled = true
	material.normal_texture = load("res://assets/pilot/nara_normal.png")
	material.orm_texture = load("res://assets/pilot/nara_orm.png")
	material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	var skeleton: Skeleton3D = null
	for node: Node in pilot.find_children("*", "", true, false):
		if node is MeshInstance3D:
			(node as MeshInstance3D).material_override = material
			if node.name == "Helmet":
				(node as MeshInstance3D).visible = helmet
			if node.name == "Hair":
				(node as MeshInstance3D).visible = not helmet
			print("malha ", node.name, " ", (node as MeshInstance3D).get_aabb())
		elif node is Skeleton3D:
			skeleton = node
	if skeleton != null:
		var names := PackedStringArray()
		for i in skeleton.get_bone_count():
			names.append(skeleton.get_bone_name(i))
		print("ossos ", skeleton.get_bone_count(), ": ", ", ".join(names))

	var camera := Camera3D.new()
	viewport.add_child(camera)
	camera.make_current()
	camera.near = 0.05
	for view: String in wanted:
		var v: Array = VIEWS[view]
		viewport.size = Vector2i(v[3], v[4])
		camera.look_at_from_position(v[0], v[1], Vector3.UP)
		camera.fov = v[2]
		for f in 3:
			await process_frame
		await RenderingServer.frame_post_draw
		viewport.get_texture().get_image().save_png(out.path_join(view + ".png"))
		print("vista ", view)
	viewport.queue_free()
	await process_frame
	quit()


func _add_light(parent: Node, degrees: Vector3, energy: float, color: Color, shadow: bool) -> void:
	var light := DirectionalLight3D.new()
	light.rotation_degrees = degrees
	light.light_energy = energy
	light.light_color = color
	light.shadow_enabled = shadow
	light.directional_shadow_max_distance = 12.0
	light.shadow_blur = 1.5
	parent.add_child(light)
