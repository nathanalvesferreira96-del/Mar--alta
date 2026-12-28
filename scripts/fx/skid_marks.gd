class_name SkidMarks
extends MultiMeshInstance3D
## Marcas de pneu: anel de segmentos num único MultiMesh; o mais antigo é reaproveitado.

const CAPACITY := 720
const WIDTH := 0.27
const STEP := 0.3

var _next := 0
var _used := 0
var _last: Array[Vector3] = [Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO]
var _active: Array[bool] = [false, false, false, false]


func _init() -> void:
	var plane := PlaneMesh.new()
	plane.size = Vector2.ONE
	var material := ShaderMaterial.new()
	material.shader = preload("res://shaders/skid.gdshader")
	material.render_priority = -1  # antes da fumaça
	plane.material = material
	multimesh = MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.use_colors = true
	multimesh.mesh = plane
	multimesh.instance_count = CAPACITY
	multimesh.visible_instance_count = 0
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	custom_aabb = AABB(Vector3(-2000, -100, -2000), Vector3(4000, 400, 4000))


func segment_count() -> int:
	return _used


func clear() -> void:
	_next = 0
	_used = 0
	multimesh.visible_instance_count = 0
	lift_all()


func lift_all() -> void:
	for i in 4:
		_active[i] = false


func lift(wheel: int) -> void:
	_active[wheel] = false


## Prolonga a marca da roda até `point`. `color` já traz a opacidade no alfa.
func drag(wheel: int, point: Vector3, normal: Vector3, color: Color) -> void:
	if not _active[wheel] or point.distance_squared_to(_last[wheel]) > 9.0:
		_active[wheel] = true
		_last[wheel] = point
		return
	var step := point - _last[wheel]
	var length := step.length()
	if length < STEP:
		return
	var along := step / length
	var side := normal.cross(along).normalized()
	var basis := Basis(side * WIDTH, normal, along * length)
	var center := (point + _last[wheel]) * 0.5 + normal * 0.018
	multimesh.set_instance_transform(_next, Transform3D(basis, center))
	multimesh.set_instance_color(_next, color.srgb_to_linear())
	_last[wheel] = point
	_next = (_next + 1) % CAPACITY
	_used = mini(_used + 1, CAPACITY)
	multimesh.visible_instance_count = _used
