class_name Pilot
extends Node3D
## Piloto original "Nara": carrega o .glb (24 juntas), aplica o material PBR e monta as
## poses apontando cada osso numa direção, sem ângulos de Euler e sem ossos nos dedos.
##
## Espaço local: ela olha para +Z e a esquerda dela é +X. No carro (que anda para -Z)
## o nó é girado 180°, então car = (DRIVER_X - x, y, -z).

const MODEL := "res://assets/models/pilot.glb"
const BONE_COUNT := 24

## Banco e volante no espaço local (ver tools/gen_car.py).
const SEAT_HIPS := Vector3(0.0, 0.50, -0.10)
const SEAT_LEAN := 0.42  ## rad, encosto
const WHEEL_CENTER := Vector3(0.0, 0.80, 0.13)
const WHEEL_X := Vector3(-1.0, 0.0, 0.0)  ## "3 horas" visto pela motorista
const WHEEL_Y := Vector3(0.0, 0.9272, 0.3746)  ## "12 horas"
const WHEEL_FORWARD := Vector3(0.0, -0.3746, 0.9272)  ## do aro para longe da motorista
const WHEEL_RADIUS := 0.172
const HANDS_LIMIT := 1.75  ## rad: as mãos acompanham o volante até aqui

const UPPER_ARM_REST := Vector3(0.7071, -0.7071, 0.0)
const FOREARM_REST := Vector3(0.7040, -0.7040, 0.0920)

static var _material: ORMMaterial3D

var skeleton: Skeleton3D
var meshes: Dictionary[String, MeshInstance3D] = {}
var seated := false
var _index: Dictionary[String, int] = {}
var _rest: Dictionary[String, Vector3] = {}  ## posição de cada junta na A-pose
var _wheel_angle := INF
var _side_lean := INF


static func material() -> ORMMaterial3D:
	if _material == null:
		_material = ORMMaterial3D.new()
		_material.resource_name = "nara"
		_material.albedo_texture = load("res://assets/pilot/nara_albedo.png")
		_material.normal_enabled = true
		_material.normal_texture = load("res://assets/pilot/nara_normal.png")
		_material.orm_texture = load("res://assets/pilot/nara_orm.png")
		_material.ao_enabled = true
		_material.ao_light_affect = 0.35
		_material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return _material


func _ready() -> void:
	var model: Node3D = (load(MODEL) as PackedScene).instantiate()
	add_child(model)
	for node: Node in model.find_children("*", "", true, false):
		if node is Skeleton3D:
			skeleton = node
		elif node is MeshInstance3D:
			var mesh := node as MeshInstance3D
			mesh.material_override = material()
			meshes[String(mesh.name)] = mesh
	assert(skeleton != null and skeleton.get_bone_count() == BONE_COUNT)
	for i in skeleton.get_bone_count():
		var bone := skeleton.get_bone_name(i)
		_index[bone] = i
		_rest[bone] = skeleton.get_bone_global_rest(i).origin
	set_outfit(false)


## Com capacete (no carro) o cabelo fica escondido; sem ele, o capacete some.
func set_outfit(helmet: bool) -> void:
	meshes["Helmet"].visible = helmet
	meshes["Hair"].visible = not helmet


## Na câmera de cabine o olho do jogador fica dentro da cabeça: esconde tudo acima do pescoço.
func set_head_visible(value: bool) -> void:
	meshes["Face"].visible = value
	meshes["Helmet"].visible = value and seated
	meshes["Hair"].visible = value and not seated


## Posição atual de uma junta no espaço local do piloto.
func joint(bone: String) -> Vector3:
	return skeleton.get_bone_global_pose(_index[bone]).origin


# ------------------------------------------------------------------- poses

## Em pé e à vontade, para a tela do festival.
func pose_relaxed() -> void:
	seated = false
	skeleton.reset_bone_poses()
	set_outfit(false)
	_set_basis("Spine02", Basis(Vector3.UP, deg_to_rad(5.0)))
	_set_basis("neck", Basis(Vector3.UP, deg_to_rad(7.0)))
	_set_basis("Head", Basis(Vector3.UP, deg_to_rad(11.0)) * Basis(Vector3.BACK, deg_to_rad(-3.0)))
	for side: String in ["Left", "Right"]:
		var s := 1.0 if side == "Left" else -1.0
		aim(side + "Arm", side + "ForeArm", Vector3(0.27 * s, -1.0, 0.0))
		var forearm := Vector3(0.14 * s, -1.0, 0.23).normalized()
		var inward := Vector3(-s, 0.0, 0.25)
		_align(side + "ForeArm", FOREARM_REST * Vector3(s, 1, 1), _palm_rest(s), forearm, inward)
		_align(side + "Hand", FOREARM_REST * Vector3(s, 1, 1), _palm_rest(s), forearm, inward)


## Respiração e um leve virar de cabeça enquanto espera na tela do festival.
func idle(time: float) -> void:
	if seated:
		return
	var breath := sin(time * 1.6) * 0.010
	_set_basis("Spine01", Basis(Vector3.RIGHT, -breath))
	_set_basis("neck", Basis(Vector3.UP, deg_to_rad(7.0)))
	_set_basis("Head", Basis(Vector3.UP, deg_to_rad(11.0) + sin(time * 0.37) * 0.07)
			* Basis(Vector3.BACK, deg_to_rad(-3.0)))


## Sentada no banco, mãos no volante.
func pose_seated() -> void:
	seated = true
	skeleton.reset_bone_poses()
	set_outfit(true)
	skeleton.set_bone_pose_position(_index["Hips"], SEAT_HIPS)
	_set_basis("Hips", Basis(Vector3.RIGHT, -SEAT_LEAN))  # antes das pernas, que partem dele
	for side: String in ["Left", "Right"]:
		var s := 1.0 if side == "Left" else -1.0
		aim(side + "UpLeg", side + "Leg", Vector3(0.07 * s, 0.19, 0.98))
		aim(side + "Leg", side + "Foot", Vector3(0.0, -0.55, 0.83))
		aim(side + "Foot", side + "ToeBase", Vector3(0.02 * s, -0.12, 0.99))
	_wheel_angle = INF
	drive(0.0, 0.0)


## `wheel_angle`: giro do volante em rad (positivo = anti-horário visto pela motorista).
## `side_lean`: quanto o tronco cede à força lateral, em rad (positivo = para a esquerda dela).
func drive(wheel_angle: float, side_lean: float) -> void:
	if not seated:
		return
	var angle := clampf(wheel_angle, -HANDS_LIMIT, HANDS_LIMIT)
	if absf(angle - _wheel_angle) < 0.004 and absf(side_lean - _side_lean) < 0.003:
		return
	_wheel_angle = angle
	_side_lean = side_lean

	var torso := Basis(Vector3.BACK, -side_lean) * Basis(Vector3.RIGHT, -SEAT_LEAN)
	_set_basis("Spine", torso)
	_set_basis("Spine01", torso)
	_set_basis("Spine02", torso)
	# o pescoço compensa o encosto; a cabeça inclina e olha para dentro da curva
	_set_basis("neck", Basis(Vector3.BACK, -side_lean * 0.3) * Basis(Vector3.RIGHT, -SEAT_LEAN * 0.45))
	_set_basis("Head", Basis(Vector3.UP, angle * 0.14) * Basis(Vector3.BACK, -angle * 0.09)
			* Basis(Vector3.RIGHT, -0.03))

	_reach("Left", 1.0, PI + angle)
	_reach("Right", -1.0, angle)


## Braço em duas partes até o aro, com o cotovelo para baixo e para fora.
func _reach(side: String, s: float, psi: float) -> void:
	var radial := WHEEL_X * cos(psi) + WHEEL_Y * sin(psi)
	var tangent := WHEEL_Y * cos(psi) - WHEEL_X * sin(psi)
	var fingers := (WHEEL_FORWARD - radial * 0.3).normalized()
	var thumb := (tangent * -s - fingers * fingers.dot(tangent * -s)).normalized()
	var palm := fingers.cross(thumb) * s
	var rim := WHEEL_CENTER + radial * WHEEL_RADIUS
	var wrist := rim - fingers * 0.062 - palm * 0.028

	var shoulder := joint(side + "Arm")
	var upper := _rest[side + "Arm"].distance_to(_rest[side + "ForeArm"])
	var lower := _rest[side + "ForeArm"].distance_to(_rest[side + "Hand"])
	var reach := wrist - shoulder
	var distance := clampf(reach.length(), absf(upper - lower) + 0.01, upper + lower - 0.004)
	var direction := reach.normalized()
	var pole := Vector3(0.55 * s, -1.0, -0.1)
	pole = (pole - direction * pole.dot(direction)).normalized()
	var cosine := clampf((upper * upper + distance * distance - lower * lower) / (2.0 * upper * distance), -1.0, 1.0)
	var elbow := shoulder + (direction * cosine + pole * sqrt(1.0 - cosine * cosine)) * upper

	aim(side + "Arm", side + "ForeArm", elbow - shoulder)
	var forearm := (shoulder + direction * distance - elbow).normalized()
	_align(side + "ForeArm", FOREARM_REST * Vector3(s, 1, 1), _palm_rest(s), forearm, palm)
	_align(side + "Hand", FOREARM_REST * Vector3(s, 1, 1), _palm_rest(s), fingers, palm)


# ------------------------------------------------------------------- ossos

## Aponta o osso (rumo à junta filha) para `direction`, pelo caminho mais curto.
func aim(bone: String, child: String, direction: Vector3) -> void:
	var rest := (_rest[child] - _rest[bone]).normalized()
	_set_basis(bone, Basis(Quaternion(rest, direction.normalized())))


## Alinha o par (eixo, normal) da A-pose com o par desejado: define também o giro do osso.
func _align(bone: String, rest_axis: Vector3, rest_normal: Vector3, axis: Vector3, normal: Vector3) -> void:
	_set_basis(bone, _frame(axis, normal) * _frame(rest_axis, rest_normal).transposed())


static func _frame(axis: Vector3, normal: Vector3) -> Basis:
	var z := axis.normalized()
	var x := (normal - z * normal.dot(z)).normalized()
	return Basis(x, z.cross(x), z)


static func _palm_rest(s: float) -> Vector3:
	var fingers := (FOREARM_REST * Vector3(s, 1, 1)).normalized()
	var thumb := (Vector3.BACK - fingers * fingers.dot(Vector3.BACK)).normalized()
	return fingers.cross(thumb) * s


## Define a orientação do osso no espaço do esqueleto (na A-pose todas são identidade).
func _set_basis(bone: String, basis: Basis) -> void:
	var i := _index[bone]
	var parent := skeleton.get_bone_parent(i)
	var local := basis
	if parent >= 0:
		local = skeleton.get_bone_global_pose(parent).basis.inverse() * basis
	skeleton.set_bone_pose_rotation(i, local.get_rotation_quaternion())
