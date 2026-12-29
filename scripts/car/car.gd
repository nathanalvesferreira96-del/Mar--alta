class_name Car
extends RigidBody3D
## Carro com suspensão por raycast: mola e amortecedor por roda, barra estabilizadora,
## pneus por ângulo de deriva dentro de um círculo de aderência, tração integral 35/65,
## câmbio automático, freio de mão para drift, contra-esterço assistido e nitro.
## Frente em -Z. Quem dirige escreve em throttle/brake/steer/handbrake/nitro.

signal impact(strength: float)
signal reset_done

const MASS := 1350.0
const RADIUS := 0.34
const REST := 0.35
const HARDPOINT_Y := 0.638  ## topo do amortecedor; em repouso o centro da roda fica em 0,34
const STIFFNESS := 64000.0
const DAMP_BUMP := 5200.0
const DAMP_REBOUND := 6800.0
const ANTI_ROLL := [15000.0, 12000.0]
const GEARS: Array[float] = [3.2, 2.1, 1.55, 1.2, 0.98, 0.82]
const REVERSE_RATIO := 3.0
const FINAL_DRIVE := 3.9
const EFFICIENCY := 0.86
const IDLE_RPM := 900.0
const MAX_RPM := 7800.0
const TORQUE_CURVE: Array[Vector2] = [Vector2(900, 260), Vector2(2500, 370), Vector2(4500, 440),
	Vector2(6000, 430), Vector2(7000, 390), Vector2(7800, 310)]
const BRAKE_FORCE := 15500.0
const NITRO_FORCE := 5600.0
const PEAK_SLIP := [0.115, 0.125]  ## rad, dianteira e traseira
const DRAG := 0.40
## aderência por piso (TrackData.Surface) e rigidez relativa da mola na terra
const GRIP: Array[float] = [1.12, 0.82, 0.74, 0.62, 0.52]
const ROLLING: Array[float] = [0.012, 0.030, 0.045, 0.070, 0.12]
const ROUGHNESS: Array[float] = [0.0, 1.0, 0.8, 0.9, 0.7]
const WET_LOSS := 0.2  ## fração de aderência perdida dentro de uma poça

# entradas
var throttle := 0.0
var brake := 0.0
var steer := 0.0      ## -1 esquerda .. 1 direita
var handbrake := false
var nitro := false
var controls_locked := false  ## contagem regressiva

# estado legível por câmera, HUD, som e efeitos
var speed := 0.0          ## m/s
var forward_speed := 0.0
var rpm := IDLE_RPM
var gear := 1             ## -1 = ré
var drift_angle := 0.0    ## rad, + = velocidade à direita do nariz
var steer_angle := 0.0
var _sway := 0.0
var nitro_charge := 0.6
var nitro_active := false
var throttle_applied := 0.0
var shifting := 0.0
var braking := false
var grounded_count := 0
var roughness_under := 0.0
var wheel_compression := PackedFloat32Array([0, 0, 0, 0])
var wheel_grounded: Array[bool] = [false, false, false, false]
var wheel_contact := PackedVector3Array([Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO])
var wheel_normal := PackedVector3Array([Vector3.UP, Vector3.UP, Vector3.UP, Vector3.UP])
var wheel_surface := PackedInt32Array([0, 0, 0, 0])
var wheel_slip := PackedFloat32Array([0, 0, 0, 0])  ## 0..1, para fumaça e marcas
var wheel_water := PackedFloat32Array([0, 0, 0, 0])  ## 0..1, poça sob a roda
var track_s := 0.0
var track_lateral := 0.0
var impact_direction := Vector3.ZERO  ## para onde a última batida empurrou o carro

var track: TrackData
var puddles: Puddles
var visual: CarVisual
var _hint := -1
var _wheel_hint := PackedInt32Array([-1, -1, -1, -1])
var _spin := PackedFloat32Array([0, 0, 0, 0])
var _steer_state := 0.0
var _rear_grip := 1.0
var _flip_time := 0.0
var _stuck_time := 0.0
var _previous_velocity := Vector3.ZERO
var _grace := 0.0
var _query := PhysicsRayQueryParameters3D.new()


func _ready() -> void:
	track = TrackData.shared()
	puddles = Puddles.shared()
	visual = $Visual as CarVisual
	visual.add_driver()
	mass = MASS
	center_of_mass_mode = RigidBody3D.CENTER_OF_MASS_MODE_CUSTOM
	center_of_mass = Vector3(0.0, 0.40, 0.05)
	inertia = Vector3(2000.0, 2300.0, 750.0)
	can_sleep = false
	continuous_cd = true
	_query.exclude = [get_rid()]
	_query.collision_mask = 1


func wheel_local(index: int) -> Vector3:
	var p := CarVisual.WHEEL_POSITIONS[index]
	return Vector3(p.x, HARDPOINT_Y, p.z)


func _torque(value: float) -> float:
	if value <= TORQUE_CURVE[0].x:
		return TORQUE_CURVE[0].y
	for i in range(1, TORQUE_CURVE.size()):
		if value <= TORQUE_CURVE[i].x:
			var a := TORQUE_CURVE[i - 1]
			var b := TORQUE_CURVE[i]
			return lerpf(a.y, b.y, (value - a.x) / (b.x - a.x))
	return TORQUE_CURVE[-1].y


func _physics_process(delta: float) -> void:
	var xf := global_transform
	var up := xf.basis.y.normalized()
	var forward := -xf.basis.z.normalized()
	var right := xf.basis.x.normalized()
	var com := xf * center_of_mass
	var velocity := linear_velocity
	speed = velocity.length()
	forward_speed = velocity.dot(forward)
	_detect_impacts(velocity)

	_hint = track.nearest(global_position, _hint)
	var projected := track.project(global_position, _hint)
	track_s = projected.x
	track_lateral = projected.y

	var gas := 0.0 if controls_locked else clampf(throttle, 0.0, 1.0)
	var stop := 1.0 if controls_locked else clampf(brake, 0.0, 1.0)
	var hand := handbrake or controls_locked

	_update_steering(delta, velocity, right)
	_update_drivetrain(delta, gas, stop)
	_suspension(delta, up, velocity, com)
	_tires(delta, up, forward, velocity, com, hand)
	_body_forces(delta, up, forward, velocity, hand)
	_update_visual(delta)
	_check_recovery(delta, up, gas)


func _detect_impacts(velocity: Vector3) -> void:
	if _grace > 0.0:
		_grace -= get_physics_process_delta_time()
	else:
		var change := (velocity - _previous_velocity).length()
		if change > 1.6:
			impact_direction = (velocity - _previous_velocity) / change
			impact.emit(clampf((change - 1.6) / 9.0, 0.05, 1.0))
	_previous_velocity = velocity


func _update_steering(delta: float, velocity: Vector3, right: Vector3) -> void:
	var limit := lerpf(0.58, 0.14, clampf(speed / 55.0, 0.0, 1.0))
	var rate := 3.4 if absf(steer) > absf(_steer_state) and steer * _steer_state >= 0.0 else 6.0
	_steer_state = move_toward(_steer_state, clampf(steer, -1.0, 1.0), delta * rate)
	drift_angle = atan2(velocity.dot(right), maxf(forward_speed, 2.0)) if forward_speed > 4.0 else 0.0
	var assist := 0.0
	if absf(drift_angle) > 0.06:  # contra-esterço: aponta as rodas para onde o carro vai
		assist = clampf((drift_angle - signf(drift_angle) * 0.06) * 0.85, -0.45, 0.45)
	steer_angle = clampf(_steer_state * limit + assist, -0.66, 0.66)


func _update_drivetrain(delta: float, gas: float, stop: float) -> void:
	shifting = maxf(0.0, shifting - delta)
	# frear parado engata a ré; acelerar em ré volta para a primeira
	if gear > 0 and stop > 0.3 and forward_speed < 0.6 and gas < 0.1 and not controls_locked:
		gear = -1
	elif gear < 0 and gas > 0.3 and forward_speed > -0.6:
		gear = 1
	braking = (stop > 0.05 and gear > 0) or (gear < 0 and gas > 0.05)
	throttle_applied = gas if gear > 0 else stop

	var ratio := REVERSE_RATIO if gear < 0 else GEARS[gear - 1]
	var wheel_rpm := absf(forward_speed) / RADIUS * ratio * FINAL_DRIVE * 60.0 / TAU
	var free_rpm := IDLE_RPM + throttle_applied * 3600.0  # embreagem patinando na saída
	var target := maxf(wheel_rpm, free_rpm if absf(forward_speed) < 9.0 else IDLE_RPM)
	if grounded_count == 0:
		target = IDLE_RPM + throttle_applied * (MAX_RPM - IDLE_RPM)
	rpm = lerpf(rpm, clampf(target, IDLE_RPM, MAX_RPM + 80.0), 1.0 - exp(-delta * 14.0))

	if gear > 0 and shifting <= 0.0 and grounded_count > 1:
		if gear < GEARS.size() and wheel_rpm > 7300.0 and throttle_applied > 0.2:
			gear += 1
			shifting = 0.18
		elif gear > 1:
			var lower_rpm := absf(forward_speed) / RADIUS * GEARS[gear - 2] * FINAL_DRIVE * 60.0 / TAU
			var kickdown := 6000.0 if throttle_applied > 0.9 else 4600.0
			if wheel_rpm < 3600.0 and lower_rpm < kickdown or lower_rpm < 3400.0:
				gear -= 1
				shifting = 0.14


func _engine_force() -> float:
	if shifting > 0.0 or rpm >= MAX_RPM + 40.0:
		return 0.0
	var ratio := REVERSE_RATIO if gear < 0 else GEARS[gear - 1]
	var force := _torque(rpm) * ratio * FINAL_DRIVE * EFFICIENCY / RADIUS * throttle_applied
	if gear < 0:
		return -force * 0.55 if forward_speed > -12.0 else 0.0
	return force


func _suspension(_delta: float, up: Vector3, velocity: Vector3, com: Vector3) -> void:
	var space := get_world_3d().direct_space_state
	var compression := PackedFloat32Array([0, 0, 0, 0])
	var compress_speed := PackedFloat32Array([0, 0, 0, 0])
	grounded_count = 0
	var rough := 0.0
	for i in 4:
		var from := global_transform * wheel_local(i)
		_query.from = from
		_query.to = from - up * (REST + RADIUS)
		var hit := space.intersect_ray(_query)
		wheel_grounded[i] = not hit.is_empty()
		if hit.is_empty():
			wheel_water[i] = 0.0
			continue
		var point: Vector3 = hit["position"]
		var normal: Vector3 = hit["normal"]
		if normal.dot(up) < 0.4:  # parede: não apoia a roda
			wheel_grounded[i] = false
			continue
		grounded_count += 1
		wheel_contact[i] = point
		wheel_normal[i] = normal
		compression[i] = clampf(REST + RADIUS - from.distance_to(point), 0.0, REST + 0.1)
		var point_velocity := velocity + angular_velocity.cross(point - com)
		compress_speed[i] = -point_velocity.dot(normal)
		_wheel_hint[i] = track.nearest(point, _wheel_hint[i] if _wheel_hint[i] >= 0 else _hint)
		wheel_surface[i] = track.surface_at(point, _wheel_hint[i])
		wheel_water[i] = 0.0
		if wheel_surface[i] == TrackData.Surface.ASPHALT:
			var at := track.project(point, _wheel_hint[i])
			wheel_water[i] = puddles.wetness_at(at.x, at.y, track.half_width[_wheel_hint[i]])
		rough += ROUGHNESS[wheel_surface[i]]
	roughness_under = rough / maxf(grounded_count, 1.0)

	for i in 4:
		wheel_compression[i] = compression[i]
		if not wheel_grounded[i]:
			continue
		var axle := 0 if i < 2 else 1
		var other := i ^ 1
		var soft := 1.0 - 0.18 * ROUGHNESS[wheel_surface[i]]  # ajuste mais macio fora do asfalto
		var damping := DAMP_BUMP if compress_speed[i] > 0.0 else DAMP_REBOUND
		var force := STIFFNESS * soft * compression[i] + damping * compress_speed[i]
		force += (compression[i] - compression[other]) * ANTI_ROLL[axle] * soft
		if compression[i] > REST - 0.09:  # batente
			force += (compression[i] - (REST - 0.09)) * 220000.0
		force = clampf(force, 0.0, MASS * 9.81 * 2.0)
		apply_force(up * force, global_transform * wheel_local(i) - global_position)
		wheel_slip[i] = force  # guardado como carga até o cálculo do pneu


func _tires(delta: float, up: Vector3, forward: Vector3, velocity: Vector3, com: Vector3, hand: bool) -> void:
	var engine := _engine_force()
	# depois do freio de mão a aderência traseira volta aos poucos, para o drift fluir
	var grip_target := 0.46 if hand else 1.0
	_rear_grip = move_toward(_rear_grip, grip_target, delta * (6.0 if grip_target < _rear_grip else 1.3))
	for i in 4:
		if not wheel_grounded[i]:
			wheel_slip[i] = 0.0
			continue
		var load := wheel_slip[i]
		var front := i < 2
		var surface := wheel_surface[i]
		var normal := wheel_normal[i]
		var heading := forward.rotated(up, -steer_angle) if front else forward
		heading = (heading - normal * heading.dot(normal)).normalized()
		var side := heading.cross(normal).normalized()
		var point := wheel_contact[i]
		var point_velocity := velocity + angular_velocity.cross(point - com)
		var v_long := point_velocity.dot(heading)
		var v_lat := point_velocity.dot(side)

		var grip := GRIP[surface] * (1.0 - WET_LOSS * wheel_water[i])
		if not front:
			grip *= _rear_grip * 1.06
			if absf(drift_angle) > 0.18:
				grip *= 1.0 - 0.16 * throttle_applied
		var slip := atan2(v_lat, maxf(absf(v_long), 3.0))
		var x := slip / float(PEAK_SLIP[0 if front else 1])
		var curve := x if absf(x) < 1.0 else signf(x) * maxf(0.84, 1.0 - (absf(x) - 1.0) * 0.07)
		var cancel_lat := absf(v_lat) * MASS * 0.25 / delta * 0.45  # sem passar do ponto
		var lat := clampf(-curve * grip * load, -cancel_lat, cancel_lat)

		var drive := engine * (0.175 if front else 0.325)
		var brake_part := 0.0
		if braking:
			var amount := brake if gear > 0 else throttle
			brake_part = BRAKE_FORCE * clampf(amount, 0.0, 1.0) * (0.31 if front else 0.19)
		if hand and not front:
			brake_part += 2300.0
		if controls_locked:
			brake_part = 6000.0
		var resist := load * ROLLING[surface] + brake_part
		var cancel_long := absf(v_long) * MASS * 0.25 / delta * 0.45
		var long := drive - signf(v_long) * minf(resist, cancel_long)

		var limit := grip * load * 1.06 if not (hand and not front) else GRIP[surface] * load * 0.8
		var total := Vector2(long, lat).length()
		var saturation := total / maxf(limit, 1.0)
		if saturation > 1.0:
			long /= saturation
			lat /= saturation
		var arm := up * 0.22
		apply_force(heading * long + side * lat, point + arm - global_position)

		var sliding := clampf((absf(slip) - 0.13) / 0.25, 0.0, 1.0) * clampf(speed / 9.0, 0.0, 1.0)
		var spinning := clampf((saturation - 1.15) / 0.8, 0.0, 1.0) * clampf(throttle_applied, 0.0, 1.0)
		if hand and not front and speed > 6.0:
			sliding = maxf(sliding, 0.6)
		wheel_slip[i] = maxf(sliding, spinning * (0.0 if front else 1.0))


func _body_forces(delta: float, up: Vector3, forward: Vector3, velocity: Vector3, hand: bool) -> void:
	apply_central_force(-velocity * velocity.length() * DRAG)
	if grounded_count > 0:
		apply_central_force(-up * minf(speed * speed * 1.3, 6000.0))
		# estabilidade: segura a guinada quando não há intenção de drift
		if not hand:
			var yaw := angular_velocity.dot(up)
			var calm := 1.0 - clampf((absf(drift_angle) - 0.45) / 0.4, 0.0, 1.0)
			var wanted := -steer_angle * forward_speed / 2.7
			wanted = clampf(wanted, -1.5, 1.5)
			apply_torque(up * (wanted - yaw) * (900.0 + 2600.0 * (1.0 - calm)))
			if absf(drift_angle) > 0.75:
				apply_torque(up * -signf(drift_angle) * 5000.0)
	else:  # no ar: tende a ficar de pé
		apply_torque(up.cross(Vector3.UP) * 5200.0 - angular_velocity * 900.0)

	nitro_active = nitro and nitro_charge > 0.0 and forward_speed > 1.0 and not controls_locked
	if nitro_active:
		apply_central_force(forward * NITRO_FORCE)
		nitro_charge = maxf(0.0, nitro_charge - delta * 0.27)
	elif not controls_locked:
		var drifting := absf(drift_angle) > 0.17 and speed > 10.0 and grounded_count >= 3
		nitro_charge = minf(1.0, nitro_charge + delta * (0.17 if drifting else 0.012))


func _update_visual(delta: float) -> void:
	for i in 4:
		var spring := REST - wheel_compression[i] if wheel_grounded[i] else REST
		var center_y := HARDPOINT_Y - clampf(spring, 0.06, REST)
		var spin_speed := forward_speed / RADIUS
		if handbrake and i >= 2:
			spin_speed = 0.0
		elif i >= 2 and wheel_slip[i] > 0.3 and throttle_applied > 0.6:
			spin_speed *= 1.5
		_spin[i] = wrapf(_spin[i] - spin_speed * delta, -PI, PI)
		visual.set_wheel(i, center_y - RADIUS, steer_angle if i < 2 else 0.0, _spin[i])
	# o corpo da piloto cede para fora da curva
	var sway := clampf(-angular_velocity.y * forward_speed * 0.009, -0.12, 0.12)
	_sway = lerpf(_sway, sway, 1.0 - exp(-6.0 * delta))
	visual.set_steering(steer_angle, _sway)
	visual.set_brake_lights(braking or (handbrake and speed > 1.0))
	visual.set_reverse_lights(gear < 0)
	# sujeira: cresce fora do asfalto, devagar
	if grounded_count > 0 and speed > 4.0:
		var rate := 0.0006 + 0.028 * roughness_under
		visual.dirt += rate * delta * clampf(speed / 30.0, 0.2, 1.4)


func _check_recovery(delta: float, up: Vector3, gas: float) -> void:
	_flip_time = _flip_time + delta if up.y < 0.35 else 0.0
	_stuck_time = _stuck_time + delta if gas > 0.6 and speed < 0.7 and not controls_locked else 0.0
	if _flip_time > 1.6 or _stuck_time > 3.5 or global_position.y < -0.4:
		reset_to_track()


## Recoloca o carro no meio da pista, no ponto mais próximo.
func reset_to_track(at_s: float = -1.0) -> void:
	var s := track_s if at_s < 0.0 else at_s
	place(track.transform_at(s, 0.0, 0.06))
	reset_done.emit()


func place(where: Transform3D) -> void:
	global_transform = where
	linear_velocity = Vector3.ZERO
	angular_velocity = Vector3.ZERO
	_previous_velocity = Vector3.ZERO
	_grace = 0.5
	_flip_time = 0.0
	_stuck_time = 0.0
	_steer_state = 0.0
	_hint = -1
	_wheel_hint = PackedInt32Array([-1, -1, -1, -1])
	gear = 1
	rpm = IDLE_RPM
	reset_physics_interpolation()
