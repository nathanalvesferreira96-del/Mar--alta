extends Node3D
## A corrida: liga mundo, carro, câmera e interface; lê os controles; conta voltas.
## Argumentos após "--": --autopilot (dirige sozinho), --no-countdown, --touch.

const COUNTDOWN := 3.0
const TITLE_SCENE := "res://scenes/title.tscn"

@onready var world: Node3D = $World
@onready var car: Car = $Car
@onready var rig: CameraRig = $CameraRig
@onready var hud: Hud = $UI/Hud
@onready var touch: TouchControls = $UI/Touch
@onready var menu: PauseMenu = $UI/PauseMenu

var autopilot: Autopilot
var effects := CarEffects.new()
var sound := CarAudio.new()
var lap_running := false
var _countdown := COUNTDOWN
var _last_step := 99
var _half_done := false
var _last_s := 0.0


func _ready() -> void:
	process_physics_priority = -10  # entradas antes da física do carro
	var args := OS.get_cmdline_user_args()
	if "--autopilot" in args:
		autopilot = Autopilot.new()
		Settings.persist = false
	if "--no-countdown" in args:
		_countdown = 0.0
	hud.car = car
	effects.name = "Effects"
	add_child(effects)
	effects.setup(car)
	sound.name = "Sound"
	add_child(sound)
	sound.setup(car)
	Audio.start_music()
	rig.setup(car)
	rig.set_mode(Settings.camera as CameraRig.Mode)
	touch.visible = "--touch" in args or DisplayServer.is_touchscreen_available()
	touch.camera_pressed.connect(_next_camera)
	touch.reset_pressed.connect(car.reset_to_track)
	touch.pause_pressed.connect(_pause)
	menu.resume_requested.connect(_resume)
	menu.restart_requested.connect(func() -> void:
		_resume()
		restart())
	menu.quit_requested.connect(func() -> void:
		get_tree().paused = false
		if ResourceLoader.exists(TITLE_SCENE):
			get_tree().change_scene_to_file(TITLE_SCENE)
		else:
			get_tree().quit())
	menu.hide()
	Settings.changed.connect(_apply_settings)
	_apply_settings()
	restart()


func restart() -> void:
	var track := TrackData.shared()
	car.place(track.transform_at(track.spawn_s, -1.6, 0.05))
	car.nitro_charge = 0.6
	car.visual.dirt = 0.0
	effects.clear()
	rig.snap()
	_countdown = 0.0 if "--no-countdown" in OS.get_cmdline_user_args() else COUNTDOWN
	_last_step = 99
	lap_running = false
	_half_done = false
	_last_s = track.spawn_s
	hud.lap = 1
	hud.lap_time = 0.0
	hud.last_lap = 0.0


func _apply_settings() -> void:
	rig.set_mode(Settings.camera as CameraRig.Mode)
	var high := Settings.quality == 1
	var viewport := get_viewport()
	viewport.msaa_3d = Viewport.MSAA_2X if high else Viewport.MSAA_DISABLED
	viewport.scaling_3d_scale = 1.0 if high else 0.72
	var sun := world.get_node("Sun") as DirectionalLight3D
	sun.directional_shadow_max_distance = 85.0 if high else 42.0
	sun.directional_shadow_mode = (DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS if high
			else DirectionalLight3D.SHADOW_ORTHOGONAL)
	var environment := (world.get_node("WorldEnvironment") as WorldEnvironment).environment
	environment.glow_enabled = high


func _next_camera() -> void:
	Settings.camera = (Settings.camera + 1) % Settings.CAMERA_NAMES.size()
	Settings.save()
	hud.show_message(Settings.CAMERA_NAMES[Settings.camera], 1.0)


func _pause() -> void:
	touch.release_all()
	menu.show()
	get_tree().paused = true


func _resume() -> void:
	menu.hide()
	get_tree().paused = false


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("pause"):
		_pause()
	elif event.is_action_pressed("camera"):
		_next_camera()
	elif event.is_action_pressed("reset"):
		car.reset_to_track()
	elif event is InputEventKey and event.pressed and event.physical_keycode == KEY_F3:
		hud.fps_visible = not hud.fps_visible


func _notification(what: int) -> void:
	# ligação recebida ou app em segundo plano: pausa em vez de seguir correndo
	if what == NOTIFICATION_APPLICATION_PAUSED or what == NOTIFICATION_WM_GO_BACK_REQUEST:
		if is_node_ready() and not get_tree().paused:
			_pause()


func _physics_process(delta: float) -> void:
	_run_countdown(delta)
	if autopilot:
		autopilot.drive(car)
	else:
		car.throttle = maxf(Input.get_action_strength("accelerate"), touch.throttle if touch.visible else 0.0)
		car.brake = maxf(Input.get_action_strength("brake"), touch.brake if touch.visible else 0.0)
		var axis := Input.get_axis("steer_left", "steer_right")
		car.steer = axis if not touch.visible or absf(axis) > 0.01 else touch.steer
		car.handbrake = Input.is_action_pressed("handbrake") or (touch.visible and touch.handbrake)
		car.nitro = Input.is_action_pressed("nitro") or (touch.visible and touch.nitro)
	touch.nitro_charge = car.nitro_charge
	hud.compact = rig.mode == CameraRig.Mode.COCKPIT
	_count_laps(delta)


func _run_countdown(delta: float) -> void:
	car.controls_locked = _countdown > 0.0
	if _countdown <= 0.0:
		return
	var step := ceili(_countdown)
	if step != _last_step:
		_last_step = step
		hud.show_message(str(step), 0.9)
		Audio.play(&"beep")
	_countdown -= delta
	if _countdown <= 0.0:
		hud.show_message("VAI!", 1.0)
		Audio.play(&"go")


func _count_laps(delta: float) -> void:
	var track := car.track
	var s := car.track_s
	var half := track.length * 0.5
	if absf(s - half) < track.length * 0.1:
		_half_done = true
	var crossed := _last_s > track.length - 60.0 and s < 60.0
	_last_s = s
	if lap_running:
		hud.lap_time += delta
	if not crossed:
		return
	if not lap_running:
		lap_running = true
		hud.lap_time = 0.0
		_half_done = false
	elif _half_done:
		hud.last_lap = hud.lap_time
		if Settings.best_lap <= 0.0 or hud.lap_time < Settings.best_lap:
			Settings.best_lap = hud.lap_time
			Settings.save()
			hud.show_message("MELHOR VOLTA  %s" % Hud.clock(hud.lap_time), 3.0)
			Audio.play(&"record")
		else:
			hud.show_message("VOLTA  %s" % Hud.clock(hud.lap_time), 2.5)
		hud.lap += 1
		hud.lap_time = 0.0
		_half_done = false
