class_name CarEffects
extends Node3D
## Efeitos do carro: fumaça e marcas de pneu no drift, poeira fora do asfalto,
## respingo nas poças, faíscas em batidas e chama do nitro.

const EXHAUSTS: Array[Vector3] = [Vector3(-0.46, 0.315, 2.24), Vector3(0.46, 0.315, 2.24)]
const DUST := {
	TrackData.Surface.DIRT: Color(0.80, 0.58, 0.42, 0.50),
	TrackData.Surface.GRAVEL: Color(0.64, 0.55, 0.45, 0.45),
	TrackData.Surface.SAND: Color(0.86, 0.70, 0.50, 0.50),
	TrackData.Surface.GRASS: Color(0.52, 0.45, 0.28, 0.30),
}

var car: Car
var puffs := ParticlePool.new()
var sparks := ParticlePool.new()
var skids := SkidMarks.new()
var _flames: Array[MeshInstance3D] = []
var _smoke_due := PackedFloat32Array([0, 0, 0, 0])
var _dust_due := PackedFloat32Array([0, 0, 0, 0])
var _water_due := PackedFloat32Array([0, 0, 0, 0])


func setup(target: Car) -> void:
	car = target
	var puff := ShaderMaterial.new()
	puff.shader = preload("res://shaders/puff.gdshader")
	puff.set_shader_parameter("tex", preload("res://assets/textures/smoke.png"))
	var spark := ShaderMaterial.new()
	spark.shader = preload("res://shaders/spark.gdshader")
	puffs.name = "Puffs"
	sparks.name = "Sparks"
	skids.name = "Skids"
	puffs.setup(300, puff)
	sparks.setup(90, spark, true)
	for node: Node in [skids, puffs, sparks]:
		add_child(node)
	_make_flames()
	car.impact.connect(_on_impact)
	car.reset_done.connect(skids.lift_all)


func clear() -> void:
	puffs.clear()
	sparks.clear()
	skids.clear()


func _make_flames() -> void:
	var cone := CylinderMesh.new()
	cone.top_radius = 0.012
	cone.bottom_radius = 0.085
	cone.height = 0.72
	cone.radial_segments = 10
	cone.rings = 4
	cone.cap_top = false
	cone.cap_bottom = false
	for i in EXHAUSTS.size():
		var material := ShaderMaterial.new()
		material.shader = preload("res://shaders/flame.gdshader")
		material.set_shader_parameter("phase", i * 2.1)
		var flame := MeshInstance3D.new()
		flame.name = "Flame%d" % i
		flame.mesh = cone
		flame.material_override = material
		flame.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		# o eixo do cone (+Y) aponta para trás do carro
		flame.transform = Transform3D(Basis(Vector3.RIGHT, PI / 2.0), EXHAUSTS[i] + Vector3(0, 0, 0.36))
		flame.visible = false
		car.visual.add_child(flame)
		_flames.append(flame)


func _physics_process(delta: float) -> void:
	if car == null:
		return
	var speed := car.speed
	var carried := car.linear_velocity
	for i in 4:
		if not car.wheel_grounded[i]:
			skids.lift(i)
			continue
		var at := car.wheel_contact[i]
		var up := car.wheel_normal[i]
		var surface := car.wheel_surface[i]
		var slip := car.wheel_slip[i]
		var asphalt := surface == TrackData.Surface.ASPHALT
		var rear := i >= 2

		if asphalt and slip > 0.25:
			skids.drag(i, at, up, Color(0.02, 0.018, 0.017, clampf(slip * 0.95, 0.25, 0.78)))
			_smoke_due[i] += delta * 52.0 * slip * clampf(speed / 15.0, 0.35, 1.0) * (1.0 - car.wheel_water[i])
		elif not asphalt and speed > 3.0 and (rear or slip > 0.25):
			skids.drag(i, at, up, Color(0.10, 0.06, 0.035, clampf(0.22 + slip * 0.4, 0.0, 0.6)))
		else:
			skids.lift(i)

		if not asphalt and speed > 5.0:
			_dust_due[i] += delta * (30.0 if rear else 10.0) * clampf(speed / 24.0, 0.0, 1.0)
		if car.wheel_water[i] > 0.4 and speed > 5.0:
			_water_due[i] += delta * 90.0 * clampf(speed / 30.0, 0.2, 1.0)

		while _smoke_due[i] >= 1.0:
			_smoke_due[i] -= 1.0
			var shade := randf_range(0.9, 1.08)  # tons variados para a nuvem não parecer bolinhas
			puffs.emit(at + up * 0.2 + _jitter(0.25), carried * 0.25 + _jitter(0.9) + Vector3.UP * 0.5,
					randf_range(0.7, 1.3), randf_range(0.5, 0.85), randf_range(1.7, 2.5),
					Color(0.80 * shade, 0.73 * shade, 0.71 * shade, 0.26), -0.5, 1.6)
		while _dust_due[i] >= 1.0:
			_dust_due[i] -= 1.0
			puffs.emit(at + up * 0.18 + _jitter(0.25), carried * 0.5 + _jitter(1.1) + Vector3.UP * 0.8,
					randf_range(0.8, 1.4), randf_range(0.55, 0.85), randf_range(1.8, 2.8),
					DUST.get(surface, DUST[TrackData.Surface.DIRT]), -0.1, 0.9)
		while _water_due[i] >= 1.0:
			_water_due[i] -= 1.0
			var side := car.global_basis.x * randf_range(-1.6, 1.6)
			puffs.emit(at + up * 0.1 + _jitter(0.22), carried * 0.68 + side + Vector3.UP * randf_range(0.8, 3.6),
					randf_range(0.25, 0.55), randf_range(0.08, 0.16), randf_range(0.45, 0.9),
					Color(0.86, 0.89, 0.97, 0.30), 9.0, 0.5)


func _process(_delta: float) -> void:
	if car == null:
		return
	for flame in _flames:
		flame.visible = car.nitro_active


func _jitter(amount: float) -> Vector3:
	return Vector3(randf_range(-amount, amount), randf_range(-amount * 0.4, amount * 0.4),
			randf_range(-amount, amount))


func _on_impact(strength: float) -> void:
	if strength < 0.12:
		return
	# o ponto de contato fica do lado oposto ao empurrão recebido
	var push := car.impact_direction
	push.y = 0.0
	var at := car.global_position - push.normalized() * 1.5 + Vector3.UP * 0.45
	for i in int(10 + strength * 40.0):
		var away := (push.normalized() * randf_range(1.0, 5.0) + _jitter(3.5) + Vector3.UP * randf_range(0.5, 4.0))
		sparks.emit(at + _jitter(0.2), car.linear_velocity * 0.6 + away, randf_range(0.2, 0.55), 0.035, 0.015,
				Color(1.0, 0.72, 0.32, 1.0), 12.0, 0.8)
