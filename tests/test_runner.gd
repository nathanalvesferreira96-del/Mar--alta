extends SceneTree
## Testes sem tela. Sai com código 1 se algo falhar.
##   godot --headless --path . --fixed-fps 60 --script res://tests/test_runner.gd

var passed := 0
var failed := 0
var race: Node
var car: Variant
var touch: Variant


func _initialize() -> void:
	await process_frame
	var settings := root.get_node("Settings")
	settings.persist = false
	settings.steering = "arrows"
	for test: String in ["test_track", "test_puddles", "test_audio_assets", "test_race_starts",
			"test_driving_and_engine", "test_drift_effects", "test_touch_controls", "test_wheel_control", "test_pause",
			"test_pilot", "test_title"]:
		var finished: Variant = await call(test)
		if finished != true:  # um erro de script interrompe a função e não devolve true
			check(false, "%s não terminou" % test)
	print("Resultado: %d passaram, %d falharam" % [passed, failed])
	quit(1 if failed > 0 else 0)


func check(ok: bool, label: String) -> void:
	if ok:
		passed += 1
		print("  ok   %s" % label)
	else:
		failed += 1
		printerr("  FALHOU %s" % label)


func frames(count: int) -> void:
	for i in count:
		await process_frame


func test_track() -> bool:
	var track: Variant = load("res://scripts/core/track_data.gd").shared()
	check(track.length > 2450.0 and track.length < 2550.0, "circuito de %.0f m (meta 2500)" % track.length)
	check(track.points[0].distance_to(track.points[track.count - 1]) < track.spacing * 1.6, "circuito fechado")
	return true


func test_puddles() -> bool:
	var track: Variant = load("res://scripts/core/track_data.gd").shared()
	var puddles: Variant = load("res://scripts/world/puddles.gd").shared()
	var wet := 0
	var wet_on_dirt := 0
	for row in 2048:
		var i := int(row / 2048.0 * track.count) % int(track.count)
		for col in 64:
			if puddles.image.get_pixel(col, row).r > 0.5:
				wet += 1
				if track.dirt[i] > 0.9:
					wet_on_dirt += 1
	var share := wet * 100.0 / (2048 * 64)
	check(share > 2.0 and share < 14.0, "poças cobrem %.1f%% da pista" % share)
	check(wet_on_dirt < wet * 0.03, "quase nenhuma poça na terra (%d de %d)" % [wet_on_dirt, wet])
	return true


func test_audio_assets() -> bool:
	var loops := ["engine_low", "engine_mid", "engine_high", "skid", "gravel", "water", "nitro", "wind"]
	for name: String in loops:
		var stream := load("res://assets/audio/%s.wav" % name) as AudioStreamWAV
		check(stream != null and stream.loop_mode != AudioStreamWAV.LOOP_DISABLED and stream.get_length() > 1.0,
				"laço %s" % name)
	for name: String in ["impact_1", "impact_2", "impact_3", "nitro_start", "ui_click", "beep", "go", "record"]:
		check(load("res://assets/audio/%s.wav" % name) != null, "som %s" % name)
	check(load("res://assets/audio/music.ogg") != null, "música")
	for bus: String in ["Music", "SFX", "Engine", "Ambience"]:
		check(AudioServer.get_bus_index(bus) > 0, "barramento %s" % bus)
	return true


func test_race_starts() -> bool:
	race = (load("res://scenes/race.tscn") as PackedScene).instantiate()
	root.add_child(race)
	await frames(30)
	car = race.get_node("Car")
	touch = race.get_node("UI/Touch")
	check(car.controls_locked, "carro travado na contagem regressiva")
	check(car.grounded_count == 4, "quatro rodas apoiadas na largada")
	await frames(200)
	check(not car.controls_locked, "liberado depois de 3 s")
	return true


func test_driving_and_engine() -> bool:
	race.autopilot = load("res://scripts/car/autopilot.gd").new()
	await frames(360)
	var sound: Variant = race.get_node("Sound")
	check(car.speed > 15.0, "piloto automático acelera (%.0f km/h)" % (car.speed * 3.6))
	var engine: float = sound.level(&"engine_low") + sound.level(&"engine_mid") + sound.level(&"engine_high")
	check(engine > 0.3, "motor audível (%.2f)" % engine)
	check(sound.level(&"wind") > 0.02, "vento cresce com a velocidade (%.2f)" % sound.level(&"wind"))
	check(car.global_basis.y.y > 0.9, "carro em pé")
	return true


func test_drift_effects() -> bool:
	var effects: Variant = race.get_node("Effects")
	var sound: Variant = race.get_node("Sound")
	effects.clear()
	car.place(car.track.transform_at(420.0, 0.0, 0.05))
	car.linear_velocity = -car.global_basis.z * 26.0
	car.gear = 3
	race.autopilot = null
	race.set_physics_process(false)
	var loudest := 0.0
	var most_puffs := 0
	for i in 75:
		car.steer = 0.55 if i > 8 else 0.0
		car.handbrake = i > 8
		car.throttle = 0.8
		await process_frame
		loudest = maxf(loudest, sound.level(&"skid"))
		most_puffs = maxi(most_puffs, effects.puffs.alive_count())
	check(effects.skids.segment_count() > 20, "marcas de pneu (%d segmentos)" % effects.skids.segment_count())
	check(most_puffs > 15, "fumaça (%d partículas)" % most_puffs)
	check(loudest > 0.2, "som de derrapagem (%.2f)" % loudest)
	car.handbrake = false
	car.steer = 0.0
	car.throttle = 0.0
	car.impact_direction = Vector3.RIGHT
	car.impact.emit(0.8)
	await frames(1)
	check(effects.sparks.alive_count() > 10, "faíscas na batida")
	race.set_physics_process(true)
	return true


func _press(key: StringName, finger: int, down: bool) -> void:
	var button: Vector3 = touch._buttons[key]
	var event := InputEventScreenTouch.new()
	event.index = finger
	event.position = touch.get_global_transform_with_canvas() * Vector2(button.x, button.y)
	event.pressed = down
	touch._input(event)


func test_touch_controls() -> bool:
	touch.visible = true
	car.place(car.track.transform_at(40.0, 0.0, 0.05))
	_press(&"gas", 0, true)
	_press(&"right", 1, true)
	await frames(20)
	check(car.throttle > 0.9 and car.steer > 0.5, "acelerar e virar com dois dedos")
	_press(&"nitro", 2, true)
	_press(&"drift", 3, true)
	await frames(3)
	check(car.nitro and car.handbrake, "nitro e freio de mão")
	for pair: Array in [[&"gas", 0], [&"right", 1], [&"nitro", 2], [&"drift", 3]]:
		_press(pair[0], pair[1], false)
	await frames(40)
	check(car.throttle == 0.0 and absf(car.steer) < 0.05 and not car.nitro and not car.handbrake, "soltar zera os comandos")
	_press(&"brake", 0, true)
	await frames(3)
	check(car.brake > 0.9, "freio/ré")
	_press(&"brake", 0, false)
	var mode: int = race.get_node("CameraRig").mode
	_press(&"camera", 0, true)
	_press(&"camera", 0, false)
	check(race.get_node("CameraRig").mode == (mode + 1) % 4, "botão de câmera")
	return true


func test_wheel_control() -> bool:
	root.get_node("Settings").steering = "wheel"
	root.get_node("Settings").save()  # não grava (persist = false), só avisa a interface
	await frames(2)
	_press(&"wheel", 5, true)  # o dedo encosta no centro e vai até o aro
	var button: Vector3 = touch._buttons[&"wheel"]
	var drag := InputEventScreenDrag.new()
	drag.index = 5
	for step in 9:
		var angle := -PI / 2.0 + step * 0.2  # do topo, girando no sentido horário
		drag.position = touch.get_global_transform_with_canvas() * (Vector2(button.x, button.y)
				+ Vector2.from_angle(angle) * button.z * 0.8)
		touch._input(drag)
		await frames(1)
	await frames(10)
	check(car.steer > 0.3, "volante virtual vira à direita (%.2f)" % car.steer)
	_press(&"wheel", 5, false)
	await frames(30)
	check(absf(car.steer) < 0.05, "volante volta ao centro")
	root.get_node("Settings").steering = "arrows"
	root.get_node("Settings").save()
	return true


func test_pause() -> bool:
	_press(&"pause", 0, true)
	_press(&"pause", 0, false)
	check(paused and race.get_node("UI/PauseMenu").visible, "botão de pausa")
	var before: Vector3 = car.global_position
	await frames(30)
	check(car.global_position == before, "carro parado durante a pausa")
	var fps_button: Button = race.get_node("UI/PauseMenu")._labels[&"fps"]
	fps_button.pressed.emit()
	check(race.get_node("UI/Hud").fps_visible, "menu liga o contador de FPS")
	fps_button.pressed.emit()
	check(not race.get_node("UI/Hud").fps_visible, "menu desliga o contador de FPS")
	race.get_node("UI/PauseMenu").resume_requested.emit()
	await frames(2)
	check(not paused, "retomar")
	return true


func test_pilot() -> bool:
	var pilot_script: Variant = load("res://scripts/pilot/pilot.gd")
	var driver: Variant = car.visual.driver
	check(driver != null and driver.seated, "piloto sentada no carro")
	var skeleton: Skeleton3D = driver.skeleton
	check(skeleton.get_bone_count() == 24, "esqueleto com %d juntas" % skeleton.get_bone_count())
	var missing := PackedStringArray()
	for bone: String in ["Hips", "Spine", "Spine01", "Spine02", "neck", "Head", "head_end", "headfront",
			"LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand", "RightShoulder", "RightArm", "RightForeArm",
			"RightHand", "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase", "RightUpLeg", "RightLeg",
			"RightFoot", "RightToeBase"]:
		if skeleton.find_bone(bone) < 0:
			missing.append(bone)
	check(missing.is_empty(), "nomes das juntas (faltam: %s)" % ", ".join(missing))
	for angle: float in [0.0, 1.5, -1.5]:
		driver.drive(angle, 0.0)
		var worst := 0.0
		for side: Array in [["LeftHand", PI + angle], ["RightHand", angle]]:
			var radial: Vector3 = pilot_script.WHEEL_X * cos(side[1]) + pilot_script.WHEEL_Y * sin(side[1])
			var rim: Vector3 = pilot_script.WHEEL_CENTER + radial * pilot_script.WHEEL_RADIUS
			worst = maxf(worst, driver.joint(side[0]).distance_to(rim))
		check(worst < 0.10, "mãos no aro com o volante em %.1f rad (pulso a %.0f cm)" % [angle, worst * 100.0])
		check(driver.joint("Head").y < 1.04, "capacete abaixo do teto")
	driver.drive(0.0, 0.0)
	car.visual.set_interior_view(true)
	check(not driver.meshes["Face"].visible and not driver.meshes["Helmet"].visible, "cabine esconde a cabeça")
	car.visual.set_interior_view(false)
	check(driver.meshes["Face"].visible and driver.meshes["Helmet"].visible, "fora da cabine a cabeça volta")
	return true


func test_title() -> bool:
	race.free()
	change_scene_to_file("res://scenes/title.tscn")
	await frames(10)
	var title: Variant = current_scene
	check(title != null and title.name == "Title", "tela do festival abre")
	check(title.start_button.text == "CORRER", "botão CORRER")
	check(not title.pilot.seated and title.pilot.meshes["Hair"].visible, "piloto em pé, sem capacete")
	var hand: Vector3 = title.pilot.joint("LeftHand")
	check(hand.y < 1.0 and absf(hand.x) < 0.36, "pose relaxada, braços junto ao corpo")
	title.start_button.pressed.emit()
	await frames(12)
	check(current_scene != null and current_scene.name == "Race", "CORRER leva à corrida")
	var running: Variant = current_scene
	running.menu.quit_requested.emit()
	await frames(10)
	check(current_scene != null and current_scene.name == "Title" and not paused, "menu volta ao festival")
	current_scene.free()
	await frames(2)
	return true
