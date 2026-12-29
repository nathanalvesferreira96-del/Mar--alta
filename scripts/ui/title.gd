extends Node3D
## Tela do festival: o carro na largada, a Nara ao lado dele e o telão do pórtico.
## Luz de apresentação: chave fria, preenchimento quente e dois recortes.
## Argumentos após "--": --race ou --autopilot vão direto para a corrida.

const RACE_SCENE := "res://scenes/race.tscn"
const FONT := preload("res://assets/fonts/Montserrat-Italic.ttf")
const CORAL := Color(0.94, 0.38, 0.30)
const CREAM := Color(0.96, 0.91, 0.80)
const NAVY := Color(0.07, 0.08, 0.17)

@onready var world: Node3D = $World
@onready var camera: Camera3D = $Camera

var pilot := Pilot.new()
var car := CarVisual.new()
var start_button: Button

var _steering_button: Button
var _quality_button: Button
var _camera_home := Transform3D.IDENTITY
var _target := Vector3.ZERO
var _time := 0.0
var _leaving := false


func _ready() -> void:
	var args := OS.get_cmdline_user_args()
	if "--race" in args or "--autopilot" in args:
		set_process(false)
		_go_to_race.call_deferred()
		return
	var holder := world.get_node("WorldEnvironment") as WorldEnvironment
	holder.environment = holder.environment.duplicate()  # a corrida não herda este ajuste
	holder.environment.tonemap_exposure = 0.92
	_place_subjects()
	_add_lights()
	_build_ui()
	Settings.changed.connect(_apply_settings)
	_apply_settings()
	Audio.start_music()
	_process(0.0)


func _exit_tree() -> void:
	if Settings.changed.is_connected(_apply_settings):
		Settings.changed.disconnect(_apply_settings)


func _process(delta: float) -> void:
	_time += delta
	var sway := _camera_home.basis.x * sin(_time * 0.21) * 0.14 + Vector3.UP * sin(_time * 0.33) * 0.03
	camera.look_at_from_position(_camera_home.origin + sway, _target, Vector3.UP)
	pilot.idle(_time)


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_GO_BACK_REQUEST:
		get_tree().quit()


## Posições em coordenadas da pista, pouco antes do pórtico da largada.
func _place_subjects() -> void:
	var track := TrackData.shared()
	var base := track.length - 27.0
	_camera_home = track.transform_at(base, -0.2, 1.25)
	_target = track.transform_at(base + 8.0, -0.05, 1.9).origin

	add_child(pilot)
	var stand := track.transform_at(base + 4.2, 0.55, 0.0)
	pilot.transform = Transform3D(stand.basis * Basis(Vector3.UP, deg_to_rad(-12.0)), stand.origin)
	pilot.pose_relaxed()

	add_child(car)
	var park := track.transform_at(base + 6.6, 2.75, 0.03)
	car.transform = Transform3D(park.basis * Basis(Vector3.UP, deg_to_rad(143.0)), park.origin)


func _add_lights() -> void:
	# no espaço da piloto: +Z é a frente dela (lado da câmera), +X a esquerda dela
	var chest := pilot.transform * Vector3(0.0, 1.2, 0.0)
	_spot(pilot.transform * Vector3(1.5, 2.8, 1.9), chest, Color(0.78, 0.86, 1.0), 5.0, true)    # chave fria
	_spot(pilot.transform * Vector3(1.5, 2.3, -1.5), chest, Color(1.0, 0.42, 0.32), 9.0, false)  # recorte coral
	_spot(pilot.transform * Vector3(-1.5, 2.3, -1.5), chest, Color(0.32, 0.82, 0.95), 7.0, false) # recorte azul
	var fill := OmniLight3D.new()  # preenchimento quente
	fill.position = pilot.transform * Vector3(-1.5, 1.0, 1.6)
	fill.light_color = Color(1.0, 0.70, 0.48)
	fill.light_energy = 1.1
	fill.omni_range = 5.0
	add_child(fill)


func _spot(from: Vector3, to: Vector3, color: Color, energy: float, shadow: bool) -> void:
	var light := SpotLight3D.new()
	light.light_color = color
	light.light_energy = energy
	light.spot_range = 7.0
	light.spot_angle = 34.0
	light.spot_attenuation = 0.8
	light.shadow_enabled = shadow
	light.shadow_blur = 2.0
	add_child(light)
	light.look_at_from_position(from, to, Vector3.UP)


# ---------------------------------------------------------------- interface

func _build_ui() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)

	var gradient := Gradient.new()
	gradient.offsets = PackedFloat32Array([0.0, 0.55, 1.0])
	gradient.colors = PackedColorArray([Color(NAVY, 0.90), Color(NAVY, 0.50), Color(NAVY, 0.0)])
	var texture := GradientTexture2D.new()
	texture.gradient = gradient
	texture.width = 256
	texture.height = 4
	var shade := TextureRect.new()
	shade.texture = texture
	shade.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	shade.anchor_right = 0.55
	shade.anchor_bottom = 1.0
	shade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(shade)

	var box := VBoxContainer.new()
	box.name = "Menu"
	box.position = Vector2(72, 56)
	box.add_theme_constant_override("separation", 8)
	layer.add_child(box)
	_label(box, "MARÉ ALTA", 60, 900, CREAM)
	_label(box, "FESTIVAL", 36, 800, CORAL)
	_label(box, "Circuito da Costa · 2,5 km", 21, 600, CREAM)
	var record := ("Melhor volta  %s" % Hud.clock(Settings.best_lap)
			if Settings.best_lap > 0.0 else "Piloto: Nara · carro #07")
	_label(box, record, 19, 600, Color(CREAM, 0.75))
	var gap := Control.new()
	gap.custom_minimum_size.y = 26
	box.add_child(gap)
	start_button = _button(box, "CORRER", true, _start)
	_steering_button = _button(box, "", false, Settings.cycle_steering)
	_quality_button = _button(box, "", false, func() -> void:
		Settings.quality = 1 - Settings.quality
		Settings.save())
	start_button.grab_focus()


func _font(weight: int) -> FontVariation:
	var font := FontVariation.new()
	font.base_font = FONT
	font.variation_opentype = {TextServerManager.get_primary_interface().name_to_tag("wght"): weight}
	return font


func _label(box: Container, text: String, size_px: int, weight: int, color: Color) -> void:
	var label := Label.new()
	label.text = text
	label.add_theme_font_override("font", _font(weight))
	label.add_theme_font_size_override("font_size", size_px)
	label.add_theme_color_override("font_color", color)
	label.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.45))
	label.add_theme_constant_override("shadow_offset_y", 3)
	box.add_child(label)


func _button(box: Container, text: String, primary: bool, action: Callable) -> Button:
	var button := Button.new()
	button.text = text
	button.custom_minimum_size = Vector2(380, 88 if primary else 60)
	button.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	button.add_theme_font_override("font", _font(900 if primary else 700))
	button.add_theme_font_size_override("font_size", 40 if primary else 22)
	var fill := CORAL if primary else Color(NAVY, 0.78)
	var font_color := NAVY if primary else CREAM
	for state: String in ["normal", "hover", "pressed", "focus"]:
		var style := StyleBoxFlat.new()
		style.set_corner_radius_all(14)
		style.bg_color = fill.darkened(0.18) if state == "pressed" else fill
		if state == "focus":  # só a borda, por cima do estado normal
			style.draw_center = false
			style.set_border_width_all(3)
			style.border_color = CREAM
		button.add_theme_stylebox_override(state, style)
	for key: String in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color",
			"font_hover_pressed_color"]:
		button.add_theme_color_override(key, font_color)
	button.pressed.connect(func() -> void: Audio.play(&"ui_click"))
	button.pressed.connect(action)
	box.add_child(button)
	return button


func _apply_settings() -> void:
	Settings.apply_graphics(world)
	_steering_button.text = "Controles: %s" % Settings.STEERING_NAMES[Settings.steering]
	_quality_button.text = "Gráficos: %s" % ("alta qualidade" if Settings.quality == 1 else "desempenho")


func _start() -> void:
	if _leaving:
		return
	_leaving = true
	start_button.text = "Carregando…"
	await get_tree().process_frame
	await get_tree().process_frame
	_go_to_race()


func _go_to_race() -> void:
	get_tree().change_scene_to_file(RACE_SCENE)
