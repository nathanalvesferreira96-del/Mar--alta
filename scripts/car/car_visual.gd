class_name CarVisual
extends Node3D
## Parte visível do carro (sem física): materiais, rodas, volante, luzes e sujeira.
## Usada pelo carro dirigível e pela tela do festival.

const MODEL := "res://assets/models/car.glb"
const WHEEL_POSITIONS: Array[Vector3] = [
	Vector3(-0.8, 0.34, -1.35), Vector3(0.8, 0.34, -1.35),
	Vector3(-0.8, 0.34, 1.35), Vector3(0.8, 0.34, 1.35),
]
const STEERING_RATIO := 3.8
const DRIVER_X := -0.38

var body: MeshInstance3D
var steering_wheel: Node3D  ## gira em torno do Z local
var dirt := 0.0: set = set_dirt
var driver: Pilot  ## só existe depois de add_driver()
var _mounts: Array[Node3D] = []
var _spins: Array[Node3D] = []
var _shell := ShaderMaterial.new()
var _lights := ShaderMaterial.new()
var _decals := ShaderMaterial.new()
var _glass := StandardMaterial3D.new()


func _ready() -> void:
	_make_materials()
	var model: Node3D = (load(MODEL) as PackedScene).instantiate()
	var materials: Dictionary[String, Material] = {"shell": _shell, "lights": _lights, "decal": _decals, "glass": _glass}
	var meshes: Dictionary[String, Mesh] = {}
	var rest: Dictionary[String, Transform3D] = {}
	for child in model.find_children("*", "MeshInstance3D", true, false):
		var instance := child as MeshInstance3D
		var mesh: Mesh = instance.mesh.duplicate()
		for surface in mesh.get_surface_count():
			var source := mesh.surface_get_material(surface)
			if source and materials.has(source.resource_name):
				mesh.surface_set_material(surface, materials[source.resource_name])
		meshes[String(instance.name)] = mesh
		rest[String(instance.name)] = instance.transform
	model.free()

	body = _mesh_node("Body", meshes["Body"], self, true)
	_mesh_node("Details", meshes["Details"], self, false)
	var column := Node3D.new()
	column.name = "SteeringColumn"
	column.transform = rest["SteeringWheel"]
	add_child(column)
	steering_wheel = _mesh_node("SteeringWheel", meshes["SteeringWheel"], column, false)

	for i in 4:
		var mount := Node3D.new()
		mount.name = "Wheel%d" % i
		mount.position = WHEEL_POSITIONS[i]
		add_child(mount)
		var spin := Node3D.new()
		mount.add_child(spin)
		var tire := _mesh_node("Tire", meshes["Wheel"], spin, true)
		var caliper := _mesh_node("Caliper", meshes["Caliper"], mount, false)
		if i % 2 == 0:  # rodas da esquerda: face externa para -X
			tire.rotation.y = PI
			caliper.rotation.y = PI
		_mounts.append(mount)
		_spins.append(spin)


func _mesh_node(node_name: String, mesh: Mesh, parent: Node, casts_shadow: bool) -> MeshInstance3D:
	var instance := MeshInstance3D.new()
	instance.name = node_name
	instance.mesh = mesh
	if not casts_shadow:
		instance.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(instance)
	return instance


func _make_materials() -> void:
	_shell.shader = preload("res://shaders/paint.gdshader")
	_shell.set_shader_parameter("noise_tex", preload("res://assets/textures/noise.png"))
	_lights.shader = preload("res://shaders/car_lights.gdshader")
	_decals.shader = preload("res://shaders/car_decals.gdshader")
	_decals.set_shader_parameter("atlas", preload("res://assets/textures/car_decals.png"))
	_glass.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_glass.cull_mode = BaseMaterial3D.CULL_DISABLED
	_glass.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	_glass.roughness = 0.03
	set_interior_view(false)


## Coloca a piloto no banco, com as mãos no volante.
func add_driver() -> void:
	driver = Pilot.new()
	driver.name = "Driver"
	driver.transform = Transform3D(Basis(Vector3.UP, PI), Vector3(DRIVER_X, 0.0, 0.0))
	add_child(driver)
	driver.pose_seated()
	for mesh: MeshInstance3D in driver.meshes.values():
		mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF


## Por fora os vidros são escuros e refletem o céu; de dentro ficam claros para enxergar a pista.
func set_interior_view(inside: bool) -> void:
	if driver:
		driver.set_head_visible(not inside)
	_glass.albedo_color = Color(0.10, 0.16, 0.20, 0.16) if inside else Color(0.025, 0.045, 0.065, 0.78)
	_glass.metallic = 0.3 if inside else 0.75


## `lift` = quanto a roda subiu em relação à posição de repouso (m).
func set_wheel(index: int, lift: float, steer: float, spin: float) -> void:
	_mounts[index].position.y = WHEEL_POSITIONS[index].y + lift
	_mounts[index].rotation.y = -steer
	_spins[index].rotation.x = spin


func set_steering(steer_angle: float, side_lean: float = 0.0) -> void:
	steering_wheel.rotation.z = -steer_angle * STEERING_RATIO
	if driver:
		driver.drive(steering_wheel.rotation.z, side_lean)


func set_brake_lights(on: bool) -> void:
	_lights.set_shader_parameter("brake_energy", 5.5 if on else 0.9)


func set_reverse_lights(on: bool) -> void:
	_lights.set_shader_parameter("reverse_energy", 3.0 if on else 0.0)


func set_dirt(value: float) -> void:
	dirt = clampf(value, 0.0, 1.0)
	_shell.set_shader_parameter("dirt_amount", dirt)
