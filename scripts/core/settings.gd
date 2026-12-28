extends Node
## Preferências do jogador (autoload "Settings"), salvas em user://ajustes.cfg.

signal changed

const PATH := "user://ajustes.cfg"
const STEERING_NAMES := {"arrows": "Setas", "wheel": "Volante", "tilt": "Inclinação"}
const CAMERA_NAMES := ["Perseguição", "Distante", "Capô", "Cabine"]

var steering := "arrows"
var invert_tilt := false
var quality := 1       ## 1 = alta, 0 = desempenho
var camera := 0
var volume := 0.8
var best_lap := 0.0    ## segundos; 0 = ainda sem volta
var persist := true    ## testes desligam para não tocar no arquivo do jogador


func _ready() -> void:
	var file := ConfigFile.new()
	if file.load(PATH) != OK:
		return
	steering = file.get_value("controls", "steering", steering)
	invert_tilt = file.get_value("controls", "invert_tilt", invert_tilt)
	quality = file.get_value("video", "quality", quality)
	camera = file.get_value("video", "camera", camera)
	volume = file.get_value("audio", "volume", volume)
	best_lap = file.get_value("race", "best_lap", best_lap)


func save() -> void:
	if persist:
		var file := ConfigFile.new()
		file.set_value("controls", "steering", steering)
		file.set_value("controls", "invert_tilt", invert_tilt)
		file.set_value("video", "quality", quality)
		file.set_value("video", "camera", camera)
		file.set_value("audio", "volume", volume)
		file.set_value("race", "best_lap", best_lap)
		file.save(PATH)
	changed.emit()


func cycle_steering() -> void:
	var keys := STEERING_NAMES.keys()
	steering = keys[(keys.find(steering) + 1) % keys.size()]
	save()
