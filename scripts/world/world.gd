extends Node3D
## Monta o circuito a partir das malhas geradas: materiais PBR, objetos instanciados
## em MultiMesh por setor, mar e colisões (vindas dos sufixos -col/-colonly do glTF).

const SUN_DIR := Vector3(-0.8906, 0.1392, 0.4329)  ## igual ao céu (tools/gen_sky.py)
const TEX := "res://assets/textures/"
const MODELS := "res://assets/models/"
const PLACEMENTS := "res://assets/data/placements.json"

## distância máxima de desenho (m) e se projeta sombra, por tipo de objeto
const SCATTER := {
	"Palm": [900.0, true], "Pine": [800.0, true], "Bush": [330.0, false],
	"Grass": [135.0, false], "Rock": [420.0, false], "Lamp": [600.0, false],
	"Flag": [500.0, false], "Tent": [600.0, true], "Barrier": [500.0, false],
	"Chevron": [400.0, false], "ChevronL": [400.0, false],
}

var track: TrackData
var screen_material: StandardMaterial3D  ## telão do pórtico
var instance_total := 0
var _materials: Dictionary[String, Material] = {}
var _meshes: Dictionary[String, Mesh] = {}


func _ready() -> void:
	track = TrackData.shared()
	_make_materials()
	($Sun as DirectionalLight3D).look_at_from_position(Vector3.ZERO, -SUN_DIR, Vector3.UP)
	# vem do lado oposto e um pouco de cima: separa o carro (contra o sol) do asfalto
	($Fill as DirectionalLight3D).look_at_from_position(Vector3.ZERO, -Vector3(0.78, 0.52, -0.35).normalized(), Vector3.UP)
	_add_model("terrain", false)
	_add_model("road", false)
	_add_model("barriers", true)
	_load_props()
	_scatter()
	_add_sea()


func _std(albedo := "", color := Color.WHITE, rough := 0.8, metal := 0.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	m.roughness = rough
	m.metallic = metal
	if albedo != "":
		m.albedo_texture = load(TEX + albedo)
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return m


func _shader(path: String, params: Dictionary) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/" + path)
	for key: String in params:
		var value: Variant = params[key]
		m.set_shader_parameter(key, load(TEX + value) if value is String else value)
	return m


func _make_materials() -> void:
	_materials["asphalt"] = _shader("road.gdshader", {
		"albedo_tex": "asphalt_albedo.png", "normal_tex": "asphalt_normal.png",
		"rough_tex": "asphalt_rough.png", "dirt_tex": "dirt_albedo.png",
		"noise_tex": "noise.png", "track_length": track.length})
	(_materials["asphalt"] as ShaderMaterial).set_shader_parameter("puddle_tex", Puddles.shared().texture)
	_materials["dirt"] = _shader("dirt.gdshader", {
		"albedo_tex": "dirt_albedo.png", "normal_tex": "dirt_normal.png", "noise_tex": "noise.png"})
	_materials["terrain"] = _shader("terrain.gdshader", {
		"grass_tex": "grass_albedo.png", "rock_tex": "rock_albedo.png",
		"rock_normal": "rock_normal.png", "sand_tex": "sand_albedo.png",
		"dirt_tex": "dirt_albedo.png", "noise_tex": "noise.png"})
	var curb := _std("", Color.WHITE, 0.45)
	curb.vertex_color_use_as_albedo = true
	_materials["curb"] = curb

	var rail := _std("metal_albedo.png", Color.WHITE, 1.0, 1.0)
	rail.roughness_texture = load(TEX + "metal_orm.png")
	rail.roughness_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_GREEN
	rail.metallic_texture = load(TEX + "metal_orm.png")
	rail.metallic_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_BLUE
	rail.cull_mode = BaseMaterial3D.CULL_DISABLED
	_materials["rail"] = rail

	_materials["bark"] = _std("bark_albedo.png", Color.WHITE, 0.95)
	var pine_bark := _std("rock_albedo.png", Color(0.44, 0.31, 0.24), 1.0)
	pine_bark.uv1_scale = Vector3(2.0, 0.6, 1.0)
	_materials["pine_bark"] = pine_bark
	_materials["coconut"] = _std("", Color(0.30, 0.19, 0.08), 0.6)
	_materials["palm_leaf"] = _shader("foliage.gdshader", {
		"albedo_tex": "palm_leaf.png", "mip_boost": 0.15, "sway": 0.16, "sway_height": 7.0})
	_materials["bush_leaf"] = _shader("foliage.gdshader", {
		"albedo_tex": "leaf_cluster.png", "sway": 0.03, "sway_height": 1.0})
	_materials["pine_leaf"] = _shader("foliage.gdshader", {
		"albedo_tex": "pine_cluster.png", "sway": 0.06, "sway_height": 6.0,
		"backlight": Vector3(0.25, 0.24, 0.08)})
	_materials["grass_blade"] = _shader("foliage.gdshader", {
		"albedo_tex": "grass_blades.png", "sway": 0.07, "sway_height": 0.55, "tint": Color(0.78, 0.82, 0.62), "mip_boost": 0.04,
		"backlight": Vector3(0.5, 0.42, 0.15)})
	_materials["rock"] = _std("rock_albedo.png", Color(0.9, 0.86, 0.84), 0.9)
	(_materials["rock"] as StandardMaterial3D).normal_enabled = true
	(_materials["rock"] as StandardMaterial3D).normal_texture = load(TEX + "rock_normal.png")

	_materials["pole"] = _std("", Color(0.09, 0.10, 0.12), 0.42, 0.85)
	var glow := _std("", Color(1.0, 0.86, 0.62), 0.4)
	glow.emission_enabled = true
	glow.emission = Color(1.0, 0.72, 0.38)
	glow.emission_energy_multiplier = 3.5
	_materials["lamp_glow"] = glow
	_materials["flag"] = _shader("flag.gdshader", {"albedo_tex": "banner_flag.png"})
	var banner := _std("banner_festival.png", Color.WHITE, 0.6)
	banner.emission_enabled = true
	banner.emission_texture = banner.albedo_texture
	banner.emission_energy_multiplier = 0.35
	_materials["banner"] = banner
	screen_material = _std("banner_festival.png", Color(0.05, 0.05, 0.06), 0.25)
	screen_material.emission_enabled = true
	screen_material.emission = Color.BLACK
	screen_material.emission_texture = load(TEX + "banner_festival.png")
	screen_material.emission_energy_multiplier = 1.4
	_materials["screen"] = screen_material
	_materials["truss"] = _std("metal_albedo.png", Color(0.85, 0.86, 0.9), 0.32, 0.9)
	_materials["tent_white"] = _std("", Color(0.85, 0.82, 0.77), 0.8)
	_materials["tent_coral"] = _std("", Color(0.82, 0.26, 0.20), 0.75)
	_materials["tent_teal"] = _std("", Color(0.08, 0.36, 0.40), 0.75)
	for key: String in ["tent_white", "tent_coral", "tent_teal"]:
		(_materials[key] as StandardMaterial3D).cull_mode = BaseMaterial3D.CULL_DISABLED
	_materials["concrete"] = _std("concrete_albedo.png", Color.WHITE, 0.85)
	_materials["barrier_ad"] = _std("barrier_ad.png", Color.WHITE, 0.45)
	_materials["chevron"] = _std("chevron.png", Color.WHITE, 0.5)
	var chevron := _materials["chevron"] as StandardMaterial3D
	chevron.emission_enabled = true
	chevron.emission_texture = chevron.albedo_texture
	chevron.emission_energy_multiplier = 0.25
	var island := _std("", Color(0.16, 0.14, 0.24), 1.0)
	island.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_materials["island"] = island


func _override_materials(instance: MeshInstance3D) -> void:
	for surface in instance.mesh.get_surface_count():
		var source := instance.mesh.surface_get_material(surface)
		if source and _materials.has(source.resource_name):
			instance.set_surface_override_material(surface, _materials[source.resource_name])


func _add_model(model: String, casts_shadow: bool) -> void:
	var node: Node3D = (load(MODELS + model + ".glb") as PackedScene).instantiate()
	node.name = model.capitalize()
	add_child(node)
	for child in node.find_children("*", "MeshInstance3D", true, false):
		var instance := child as MeshInstance3D
		_override_materials(instance)
		instance.cast_shadow = (GeometryInstance3D.SHADOW_CASTING_SETTING_ON if casts_shadow
				else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)


func _load_props() -> void:
	var node: Node3D = (load(MODELS + "props.glb") as PackedScene).instantiate()
	for child in node.find_children("*", "MeshInstance3D", true, false):
		var mesh := (child as MeshInstance3D).mesh
		for surface in mesh.get_surface_count():
			var source := mesh.surface_get_material(surface)
			if source and _materials.has(source.resource_name):
				mesh.surface_set_material(surface, _materials[source.resource_name])
		_meshes[String(child.name)] = mesh
	node.free()
	# placa espelhada para curvas à esquerda
	var mirrored: Mesh = _meshes["Chevron"].duplicate()
	for surface in mirrored.get_surface_count():
		if mirrored.surface_get_material(surface) == _materials["chevron"]:
			var flipped := (_materials["chevron"] as StandardMaterial3D).duplicate() as StandardMaterial3D
			flipped.uv1_scale = Vector3(-1, 1, 1)
			mirrored.surface_set_material(surface, flipped)
	_meshes["ChevronL"] = mirrored


func _scatter() -> void:
	var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(PLACEMENTS))
	for entry: Dictionary in _split_chevrons(data.get("Chevron", {})):
		data[entry["kind"]] = entry["sectors"]
	for kind: String in data:
		for sector: String in data[kind]:
			var list: Array = data[kind][sector]
			if kind == "Portal" or kind.begins_with("Island"):
				for item: Array in list:
					_add_single(kind, item)
			else:
				_add_multimesh(kind, sector, list)


func _split_chevrons(sectors: Dictionary) -> Array:
	var right := {}
	var left := {}
	for sector: String in sectors:
		for item: Array in sectors[sector]:
			var target := right if item[4] > 0.0 else left
			if not target.has(sector):
				target[sector] = []
			target[sector].append([item[0], item[1], item[2], item[3], 1.0])
	return [{"kind": "Chevron", "sectors": right}, {"kind": "ChevronL", "sectors": left}]


static func _item_transform(item: Array) -> Transform3D:
	var basis := Basis(Vector3.UP, item[3]).scaled(Vector3.ONE * float(item[4]))
	return Transform3D(basis, Vector3(item[0], item[1], item[2]))


func _add_single(kind: String, item: Array) -> void:
	var instance := MeshInstance3D.new()
	instance.name = kind
	instance.mesh = _meshes[kind]
	instance.transform = _item_transform(item)
	if kind.begins_with("Island"):
		instance.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(instance, true)
	instance_total += 1


func _add_multimesh(kind: String, sector: String, list: Array) -> void:
	if list.is_empty() or not _meshes.has(kind):
		return
	var multimesh := MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.mesh = _meshes[kind]
	multimesh.instance_count = list.size()
	for i in list.size():
		multimesh.set_instance_transform(i, _item_transform(list[i]))
	var node := MultiMeshInstance3D.new()
	node.name = "%s_%s" % [kind, sector]
	node.multimesh = multimesh
	var rule: Array = SCATTER.get(kind, [500.0, false])
	node.visibility_range_end = rule[0]
	node.visibility_range_end_margin = 12.0
	node.cast_shadow = (GeometryInstance3D.SHADOW_CASTING_SETTING_ON if rule[1]
			else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)
	add_child(node)
	instance_total += list.size()


func _add_sea() -> void:
	var sea := MeshInstance3D.new()
	sea.name = "Sea"
	var plane := PlaneMesh.new()
	plane.size = Vector2(9000, 9000)
	plane.material = _shader("water.gdshader", {"normal_tex": "water_normal.png"})
	sea.mesh = plane
	sea.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(sea)
