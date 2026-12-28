class_name ParticlePool
extends MultiMeshInstance3D
## Partículas simples na CPU num único MultiMesh (uma draw call, zero quando vazio).
## Sem compute na GPU: não há compilação de shader de partícula no meio da corrida.

var _capacity := 0
var _alive := 0
var _oldest := 0
var _stretch := false
var _position := PackedVector3Array()
var _velocity := PackedVector3Array()
var _age := PackedFloat32Array()
var _life := PackedFloat32Array()
var _from := PackedFloat32Array()
var _to := PackedFloat32Array()
var _gravity := PackedFloat32Array()
var _drag := PackedFloat32Array()
var _spin := PackedFloat32Array()
var _color := PackedColorArray()


## `stretch` estica cada partícula na direção do movimento (faíscas).
func setup(capacity: int, material: Material, stretch := false) -> void:
	_capacity = capacity
	_stretch = stretch
	var quad := QuadMesh.new()
	quad.size = Vector2.ONE
	quad.material = material
	multimesh = MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.use_colors = true
	multimesh.use_custom_data = true
	multimesh.mesh = quad
	multimesh.instance_count = capacity
	multimesh.visible_instance_count = 0
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	custom_aabb = AABB(Vector3(-2000, -100, -2000), Vector3(4000, 400, 4000))
	visible = false
	_position.resize(capacity)
	_velocity.resize(capacity)
	_age.resize(capacity)
	_life.resize(capacity)
	_from.resize(capacity)
	_to.resize(capacity)
	_gravity.resize(capacity)
	_drag.resize(capacity)
	_spin.resize(capacity)
	_color.resize(capacity)


func alive_count() -> int:
	return _alive


func clear() -> void:
	_alive = 0
	visible = false
	multimesh.visible_instance_count = 0


## `color` em sRGB; o tamanho vai de `size_from` a `size_to` ao longo da vida.
func emit(at: Vector3, speed: Vector3, life: float, size_from: float, size_to: float, color: Color,
		gravity := 0.0, drag := 0.0) -> void:
	var i := _alive
	if _alive < _capacity:
		_alive += 1
	else:  # cheio: recicla em rodízio
		i = _oldest
		_oldest = (_oldest + 1) % _capacity
	_position[i] = at
	_velocity[i] = speed
	_age[i] = 0.0
	_life[i] = life
	_from[i] = size_from
	_to[i] = size_to
	_gravity[i] = gravity
	_drag[i] = drag
	_spin[i] = randf() * TAU
	_color[i] = color.srgb_to_linear()


func _remove(i: int) -> void:
	var last := _alive - 1
	if i != last:
		_position[i] = _position[last]
		_velocity[i] = _velocity[last]
		_age[i] = _age[last]
		_life[i] = _life[last]
		_from[i] = _from[last]
		_to[i] = _to[last]
		_gravity[i] = _gravity[last]
		_drag[i] = _drag[last]
		_spin[i] = _spin[last]
		_color[i] = _color[last]
	_alive = last


func _process(delta: float) -> void:
	var i := 0
	while i < _alive:
		_age[i] += delta
		if _age[i] >= _life[i]:
			_remove(i)
			continue
		var speed := _velocity[i] * exp(-_drag[i] * delta)
		speed.y -= _gravity[i] * delta
		_velocity[i] = speed
		_position[i] += speed * delta
		var t := _age[i] / _life[i]
		var size := lerpf(_from[i], _to[i], t)
		var basis := Basis.IDENTITY.scaled(Vector3.ONE * size)
		if _stretch:
			var length := clampf(speed.length() * 0.028, size, size * 9.0)
			var along := speed.normalized() if speed.length_squared() > 0.01 else Vector3.UP
			var across := along.cross(Vector3.UP if absf(along.y) < 0.95 else Vector3.RIGHT).normalized()
			basis = Basis(along * length, across * size, along.cross(across) * size)
		multimesh.set_instance_transform(i, Transform3D(basis, _position[i]))
		var color := _color[i]
		color.a *= minf(1.0, t * 8.0) * (1.0 - t)
		multimesh.set_instance_color(i, color)
		multimesh.set_instance_custom_data(i, Color(_spin[i] + t * 0.8, 0.0, 0.0, 0.0))
		i += 1
	multimesh.visible_instance_count = _alive
	visible = _alive > 0
