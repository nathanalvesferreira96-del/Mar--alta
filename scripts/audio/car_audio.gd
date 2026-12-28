class_name CarAudio
extends Node
## Som do carro em camadas: motor por rotação (três laços em fusão cruzada), pneus,
## cascalho, água, vento, nitro e batidas.

const DIR := "res://assets/audio/"
## laço -> barramento
const LOOPS := {
	&"engine_low": &"Engine", &"engine_mid": &"Engine", &"engine_high": &"Engine",
	&"skid": &"SFX", &"gravel": &"SFX", &"water": &"SFX", &"nitro": &"SFX", &"wind": &"Ambience",
}

var car: Car
var _players: Dictionary[StringName, AudioStreamPlayer] = {}
var _levels: Dictionary[StringName, float] = {}
var _crash := AudioStreamPlayer.new()
var _boost := AudioStreamPlayer.new()
var _filter: AudioEffectLowPassFilter
var _rpm := 900.0
var _load := 0.0
var _boosting := false


func setup(target: Car) -> void:
	car = target
	for key: StringName in LOOPS:
		var player := AudioStreamPlayer.new()
		player.name = String(key)
		player.stream = load(DIR + key + ".wav")
		player.bus = LOOPS[key]
		player.volume_db = -80.0
		add_child(player)
		if not Audio.silent:
			player.play()
		_players[key] = player
		_levels[key] = 0.0
	_crash.bus = &"SFX"
	_crash.max_polyphony = 3
	_boost.bus = &"SFX"
	_boost.stream = load(DIR + "nitro_start.wav")
	add_child(_crash)
	add_child(_boost)
	var engine_bus := AudioServer.get_bus_index(&"Engine")
	if engine_bus >= 0 and AudioServer.get_bus_effect_count(engine_bus) > 0:
		_filter = AudioServer.get_bus_effect(engine_bus, 0) as AudioEffectLowPassFilter
	car.impact.connect(_on_impact)


func _exit_tree() -> void:
	for player: AudioStreamPlayer in _players.values():
		player.stop()


## Volume atual (0..1) de um laço, para os testes.
func level(key: StringName) -> float:
	return _levels.get(key, 0.0)


func _set_loop(key: StringName, target: float, pitch: float, delta: float, rate := 14.0) -> void:
	var value := lerpf(_levels[key], target, 1.0 - exp(-rate * delta))
	_levels[key] = value
	var player := _players[key]
	player.volume_db = linear_to_db(maxf(value, 0.0001))
	player.pitch_scale = clampf(pitch, 0.4, 2.4)


func _process(delta: float) -> void:
	if car == null:
		return
	var speed := car.speed
	_rpm = lerpf(_rpm, car.rpm, 1.0 - exp(-20.0 * delta))
	_load = lerpf(_load, car.throttle_applied, 1.0 - exp(-9.0 * delta))

	# motor: fusão de potência constante entre as três gravações
	var low := clampf((3300.0 - _rpm) / 1500.0, 0.0, 1.0)
	var high := clampf((_rpm - 4300.0) / 1700.0, 0.0, 1.0)
	var mid := maxf(0.0, 1.0 - low - high)
	var gain := 0.45 + 0.55 * _load
	if car.shifting > 0.0:
		gain *= 0.55
	_set_loop(&"engine_low", sqrt(low) * gain * 0.55, _rpm / 1800.0, delta)
	_set_loop(&"engine_mid", sqrt(mid) * gain * 0.72, _rpm / 4000.0, delta)
	_set_loop(&"engine_high", sqrt(high) * gain * 0.78, _rpm / 6500.0, delta)
	if _filter:
		_filter.cutoff_hz = lerpf(1900.0, 14000.0, _load * _load) + _rpm * 0.3

	var slip := 0.0
	var loose := 0
	var wet := 0.0
	for i in 4:
		if not car.wheel_grounded[i]:
			continue
		if car.wheel_surface[i] == TrackData.Surface.ASPHALT:
			slip = maxf(slip, car.wheel_slip[i] * (1.0 - car.wheel_water[i] * 0.8))
		else:
			loose += 1
		wet = maxf(wet, car.wheel_water[i])
	var rolling := clampf(speed / 6.0, 0.0, 1.0)
	_set_loop(&"skid", pow(clampf((slip - 0.18) / 0.82, 0.0, 1.0), 1.3) * 0.7 * rolling,
			0.86 + slip * 0.12 + speed / 400.0, delta, 18.0)
	_set_loop(&"gravel", loose / 4.0 * clampf(speed / 22.0, 0.0, 1.0), 0.75 + speed / 90.0, delta)
	_set_loop(&"water", wet * clampf(speed / 28.0, 0.0, 1.0) * 0.8, 0.85 + speed / 150.0, delta, 22.0)
	_set_loop(&"wind", pow(clampf(speed / 68.0, 0.0, 1.0), 2.0) * 0.9, 0.8 + speed / 140.0, delta, 6.0)
	_set_loop(&"nitro", 0.8 if car.nitro_active else 0.0, 1.0 + speed / 400.0, delta, 10.0)
	if car.nitro_active and not _boosting and not Audio.silent:
		_boost.play()
	_boosting = car.nitro_active


func _on_impact(strength: float) -> void:
	if Audio.silent:
		return
	_crash.stream = load(DIR + "impact_%d.wav" % randi_range(1, 3))
	_crash.volume_db = linear_to_db(clampf(0.25 + strength, 0.0, 1.0))
	_crash.pitch_scale = randf_range(0.9, 1.1)
	_crash.play()
