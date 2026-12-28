class_name CameraRig
extends Node3D
## Perseguição (com atraso nas curvas), distante, capô e cabine. FOV abre com a
## velocidade; treme em impactos (trauma) e levemente na terra.

enum Mode { CHASE, FAR, HOOD, COCKPIT }

const CHASE := {Mode.CHASE: [5.4, 1.95, 1.05], Mode.FAR: [7.8, 2.9, 1.0]}  ## distância, altura, mira

var car: Car
var mode: Mode = Mode.CHASE
var camera := Camera3D.new()
var _heading := Vector3.FORWARD
var _height := 0.0
var _trauma := 0.0
var _time := 0.0
var _noise := FastNoiseLite.new()
var _look := 0.0
var _query := PhysicsRayQueryParameters3D.new()


func _ready() -> void:
	_noise.frequency = 1.0
	camera.name = "Camera"
	camera.near = 0.12
	camera.far = 2600.0
	camera.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	add_child(camera)
	camera.make_current()


func setup(target: Car) -> void:
	car = target
	_query.exclude = [car.get_rid()]
	_query.collision_mask = 1
	car.impact.connect(add_trauma)
	car.reset_done.connect(snap)
	set_mode(mode)


func cycle() -> void:
	set_mode(((mode + 1) % Mode.size()) as Mode)


func set_mode(value: Mode) -> void:
	mode = value
	camera.near = 0.05 if mode == Mode.COCKPIT else 0.12
	if car:
		car.visual.set_interior_view(mode == Mode.COCKPIT)
	snap()


func snap() -> void:
	if car == null:
		return
	var forward := -car.global_basis.z
	forward.y = 0.0
	_heading = forward.normalized()
	_height = car.global_position.y


func add_trauma(amount: float) -> void:
	_trauma = minf(1.0, _trauma + amount)


func _process(delta: float) -> void:
	if car == null:
		return
	_time += delta
	var xf := car.get_global_transform_interpolated()
	var pace := clampf(car.speed / 68.0, 0.0, 1.0)
	_trauma = maxf(0.0, _trauma - delta * 1.5)
	var fov := 70.0
	match mode:
		Mode.CHASE, Mode.FAR:
			var setting: Array = CHASE[mode]
			var forward := -xf.basis.z
			forward.y = 0.0
			forward = forward.normalized()
			var wanted := forward
			var velocity := car.linear_velocity
			velocity.y = 0.0
			if velocity.length() > 6.0 and car.forward_speed > 0.0:
				wanted = forward.slerp(velocity.normalized(), 0.5)  # no drift, olha para onde vai
			_heading = _heading.slerp(wanted, 1.0 - exp(-delta * 5.0)).normalized()
			_height = lerpf(_height, xf.origin.y, 1.0 - exp(-delta * 9.0))
			var base := Vector3(xf.origin.x, _height, xf.origin.z)
			var target := base + Vector3(0.0, 1.15, 0.0)
			var desired := base - _heading * (float(setting[0]) + pace * 0.5) + Vector3(0.0, setting[1], 0.0)
			_query.from = target
			_query.to = desired
			var hit := get_world_3d().direct_space_state.intersect_ray(_query)
			if not hit.is_empty():  # não atravessa barranco nem guard-rail
				desired = hit["position"] + (target - desired).normalized() * 0.35
				desired.y = maxf(desired.y, base.y + 1.5)
			camera.global_position = desired
			camera.look_at(base + Vector3(0.0, setting[2], 0.0) + _heading * 3.0, Vector3.UP)
			fov = lerpf(64.0, 86.0, pow(pace, 1.1))
		Mode.HOOD:
			camera.global_transform = xf.translated_local(Vector3(0.0, 1.10, -0.62))
			fov = lerpf(70.0, 90.0, pace)
		Mode.COCKPIT:
			_look = lerpf(_look, -car.steer_angle * 0.28, 1.0 - exp(-delta * 4.0))
			var seat := xf.translated_local(Vector3(-0.38, 1.08, 0.18))
			camera.global_transform = seat.rotated_local(Vector3.UP, _look).rotated_local(Vector3.RIGHT, -0.075)
			fov = lerpf(78.0, 88.0, pace)
	if car.nitro_active:
		fov += 6.0
	camera.fov = lerpf(camera.fov, fov, 1.0 - exp(-delta * 6.0))

	# tremor: impactos (quadrático), piso irregular e velocidade
	var rumble := car.roughness_under * clampf(car.speed / 25.0, 0.0, 1.0)
	var shake := _trauma * _trauma
	var cabin := 0.45 if mode == Mode.COCKPIT else 1.0
	camera.rotate_object_local(Vector3.RIGHT, (_noise.get_noise_2d(_time * 23.0, 0.0) * (shake * 0.07 + rumble * 0.007)
			+ _noise.get_noise_2d(_time * 9.0, 7.0) * pace * pace * 0.0035) * cabin)
	camera.rotate_object_local(Vector3.FORWARD, _noise.get_noise_2d(0.0, _time * 19.0) * (shake * 0.06 + rumble * 0.004) * cabin)
	camera.h_offset = _noise.get_noise_2d(_time * 27.0, 3.0) * (shake * 0.18 + rumble * 0.022) * cabin
	camera.v_offset = _noise.get_noise_2d(_time * 31.0, 5.0) * (shake * 0.14 + rumble * 0.028) * cabin
