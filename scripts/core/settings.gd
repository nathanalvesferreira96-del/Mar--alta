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
var show_fps := false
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
	show_fps = file.get_value("video", "show_fps", show_fps)
	best_lap = file.get_value("race", "best_lap", best_lap)


func save() -> void:
	if persist:
		var file := ConfigFile.new()
		file.set_value("controls", "steering", steering)
		file.set_value("controls", "invert_tilt", invert_tilt)
		file.set_value("video", "quality", quality)
		file.set_value("video", "camera", camera)
		file.set_value("audio", "volume", volume)
		file.set_value("video", "show_fps", show_fps)
		file.set_value("race", "best_lap", best_lap)
		file.save(PATH)
	changed.emit()


## Aplica a qualidade escolhida ao viewport e à luz do mundo (corrida e tela do festival).
func apply_graphics(world: Node3D) -> void:
	var high := quality == 1
	var viewport := world.get_viewport()
	viewport.msaa_3d = Viewport.MSAA_2X if high else Viewport.MSAA_DISABLED
	viewport.scaling_3d_scale = 1.0 if high else 0.72
	var sun := world.get_node("Sun") as DirectionalLight3D
	sun.directional_shadow_max_distance = 85.0 if high else 42.0
	sun.directional_shadow_mode = (DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS if high
			else DirectionalLight3D.SHADOW_ORTHOGONAL)
	(world.get_node("WorldEnvironment") as WorldEnvironment).environment.glow_enabled = high


func cycle_steering() -> void:
	var keys := STEERING_NAMES.keys()
	steering = keys[(keys.find(steering) + 1) % keys.size()]
	save()
