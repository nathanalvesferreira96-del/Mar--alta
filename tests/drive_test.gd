extends SceneTree
## Teste de dirigibilidade sem tela: piloto automático dá uma volta e a física é medida.
## Uso: godot --headless --fixed-fps 120 --path . --script res://tests/drive_test.gd [-- segundos]

var car: Car


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var limit := args[0].to_float() if args.size() > 0 else 220.0
	var world: Node3D = (load("res://scenes/world.tscn") as PackedScene).instantiate()
	root.add_child(world)
	car = (load("res://scenes/car.tscn") as PackedScene).instantiate() as Car
	root.add_child(car)
	await physics_frame
	await physics_frame
	var track := TrackData.shared()
	car.place(track.transform_at(track.spawn_s, 0.0, 0.05))
	var resets := [0]
	var hits: Array[float] = []
	car.reset_done.connect(func() -> void: resets[0] += 1)
	car.impact.connect(func(strength: float) -> void: hits.append(strength))

	# 1) repouso: altura e apoio
	for i in 180:
		await physics_frame
	var rest_y := car.global_position.y - track.point_at(car.track_s).y
	print("repouso: altura=%.3f m, rodas apoiadas=%d, compressão=%s" % [
			rest_y, car.grounded_count, car.wheel_compression])

	# 2) arrancada 0-100 km/h na reta
	car.throttle = 1.0
	var t := 0.0
	while car.speed * 3.6 < 100.0 and t < 15.0:
		await physics_frame
		t += 1.0 / Engine.physics_ticks_per_second
	print("0-100 km/h: %.2f s (marcha %d)" % [t, car.gear])
	# 3) frenagem até parar
	var from := car.global_position
	car.throttle = 0.0
	car.brake = 1.0
	while car.forward_speed > 1.0 and t < 40.0:
		await physics_frame
		t += 1.0 / Engine.physics_ticks_per_second
	print("frenagem 100-0: %.1f m" % from.distance_to(car.global_position))
	car.brake = 0.0

	# 4) volta completa com piloto automático
	car.place(track.transform_at(track.spawn_s, 0.0, 0.05))
	var pilot := Autopilot.new()
	var elapsed := 0.0
	var travelled := 0.0
	var last_s := car.track_s
	var top := 0.0
	var worst_tilt := 1.0
	var worst_lateral := 0.0
	var airborne := 0.0
	var lap_time := 0.0
	var step := 1.0 / Engine.physics_ticks_per_second
	while elapsed < limit and lap_time == 0.0:
		pilot.drive(car)
		await physics_frame
		elapsed += step
		var ds := wrapf(car.track_s - last_s, -track.length * 0.5, track.length * 0.5)
		travelled += ds
		last_s = car.track_s
		top = maxf(top, car.speed * 3.6)
		worst_tilt = minf(worst_tilt, car.global_basis.y.y)
		worst_lateral = maxf(worst_lateral, absf(car.track_lateral))
		if car.grounded_count == 0:
			airborne += step
		if int(elapsed / step) % 1200 == 0:
			print("  t=%5.1f s  s=%6.1f  v=%5.1f km/h  marcha %d  lateral %+.1f  nitro %.2f" % [
					elapsed, car.track_s, car.speed * 3.6, car.gear, car.track_lateral, car.nitro_charge])
		if travelled >= track.length:
			lap_time = elapsed
	print("volta: %s  percorrido=%.0f m  máx=%.0f km/h  desvio máx=%.1f m" % [
			"%.1f s" % lap_time if lap_time > 0.0 else "NÃO COMPLETOU", travelled, top, worst_lateral])
	print("resets=%d  impactos=%d (máx %.2f)  inclinação mín (up.y)=%.2f  tempo no ar=%.2f s  sujeira=%.2f" % [
			resets[0], hits.size(), hits.max() if hits.size() > 0 else 0.0, worst_tilt, airborne, car.visual.dirt])

	# 5) drift com freio de mão a ~80 km/h
	car.place(track.transform_at(150.0, -1.0, 0.05))
	car.throttle = 1.0
	car.steer = 0.0
	car.brake = 0.0
	car.handbrake = false
	car.nitro = false
	for i in 1200:
		await physics_frame
		if car.speed * 3.6 > 80.0:
			break
	var max_drift := 0.0
	car.steer = 0.8
	car.handbrake = true
	for i in 60:
		await physics_frame
		max_drift = maxf(max_drift, absf(car.drift_angle))
	car.handbrake = false
	car.steer = 0.35
	for i in 90:
		await physics_frame
		max_drift = maxf(max_drift, absf(car.drift_angle))
	car.steer = 0.0
	for i in 240:
		await physics_frame
	print("drift: ângulo máx=%.0f°  após soltar=%.0f°  em pé=%.2f  v=%.0f km/h" % [
			rad_to_deg(max_drift), rad_to_deg(absf(car.drift_angle)), car.global_basis.y.y, car.speed * 3.6])
	var ok: bool = lap_time > 0.0 and resets[0] == 0 and car.global_basis.y.y > 0.8 and rest_y < 0.06 and rest_y > -0.06
	print("DRIVE TEST: ", "OK" if ok else "FALHOU")
	quit(0 if ok else 1)
