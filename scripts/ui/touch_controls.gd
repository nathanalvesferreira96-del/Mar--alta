class_name TouchControls
extends Control
## Botões de toque com vários dedos: pedais à direita, direção à esquerda
## (setas, volante virtual ou inclinação do aparelho) e ações no alto.

signal camera_pressed
signal pause_pressed
signal reset_pressed

const WHEEL_RANGE := 1.9  ## rad de giro do volante virtual para esterço total
const FONT := preload("res://assets/fonts/Montserrat.ttf")

var throttle := 0.0
var brake := 0.0
var steer := 0.0
var handbrake := false
var nitro := false
var nitro_charge := 0.0

var _fingers: Dictionary[int, StringName] = {}
var _buttons: Dictionary[StringName, Vector3] = {}  ## centro (x, y) e raio (z)
var _wheel_angle := 0.0
var _wheel_last := 0.0
var _safe := Rect2()
var _font := FontVariation.new()
var _shapes := Shapes.new()


func _ready() -> void:
	_font.base_font = FONT
	_font.variation_opentype = {TextServerManager.get_primary_interface().name_to_tag("wght"): 800}
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_preset(Control.PRESET_FULL_RECT)
	resized.connect(_layout)
	Settings.changed.connect(_layout)
	_layout()


## Área livre de recortes e cantos arredondados, em coordenadas da interface.
static func safe_rect(node: Control) -> Rect2:
	var full := Rect2(Vector2.ZERO, node.size)
	if not OS.has_feature("mobile"):
		return full
	var screen := Vector2(DisplayServer.screen_get_size())
	var safe := DisplayServer.get_display_safe_area()
	if screen.x <= 0.0 or safe.size.x <= 0:
		return full
	var scale_to_ui := node.size / screen
	return Rect2(Vector2(safe.position) * scale_to_ui, Vector2(safe.size) * scale_to_ui).intersection(full)


func _layout() -> void:
	_safe = safe_rect(self)
	var left := _safe.position.x
	var top := _safe.position.y
	var right := _safe.end.x
	var bottom := _safe.end.y
	_buttons = {
		&"gas": Vector3(right - 122, bottom - 140, 92),
		&"brake": Vector3(right - 318, bottom - 100, 72),
		&"drift": Vector3(right - 282, bottom - 270, 64),
		&"nitro": Vector3(right - 102, bottom - 334, 58),
		&"pause": Vector3(right - 52, top + 52, 34),
		&"camera": Vector3(right - 136, top + 52, 34),
		&"reset": Vector3(right - 220, top + 52, 34),
	}
	if Settings.steering == "arrows":
		_buttons[&"left"] = Vector3(left + 112, bottom - 128, 82)
		_buttons[&"right"] = Vector3(left + 298, bottom - 128, 82)
	elif Settings.steering == "wheel":
		_buttons[&"wheel"] = Vector3(left + 190, bottom - 178, 140)
	release_all()


func release_all() -> void:
	_fingers.clear()
	_wheel_angle = 0.0
	_apply()


func _button_at(point: Vector2) -> StringName:
	var best: StringName = &""
	var best_d := 1.0
	for key in _buttons:
		var b := _buttons[key]
		var d := point.distance_to(Vector2(b.x, b.y)) / (b.z * 1.22)  # folga para o polegar
		if d < best_d:
			best_d = d
			best = key
	return best


func _input(event: InputEvent) -> void:
	if not is_visible_in_tree():
		return
	if event is InputEventScreenTouch:
		_touch(event.index, event.position, event.pressed)
	elif event is InputEventScreenDrag:
		_drag(event.index, event.position)
	elif event is InputEventMouseButton and event.device != InputEvent.DEVICE_ID_EMULATION:
		if event.button_index == MOUSE_BUTTON_LEFT:
			_touch(99, event.position, event.pressed)
	elif event is InputEventMouseMotion and event.device != InputEvent.DEVICE_ID_EMULATION:
		if event.button_mask & MOUSE_BUTTON_MASK_LEFT:
			_drag(99, event.position)


func _touch(finger: int, point: Vector2, pressed: bool) -> void:
	var local := get_global_transform_with_canvas().affine_inverse() * point
	if not pressed:
		if _fingers.get(finger) == &"wheel":
			_wheel_angle = 0.0
		_fingers.erase(finger)
		_apply()
		return
	var key := _button_at(local)
	if key == &"":
		return
	_fingers[finger] = key
	match key:
		&"pause": pause_pressed.emit()
		&"camera": camera_pressed.emit()
		&"reset": reset_pressed.emit()
		&"wheel":
			_wheel_last = _wheel_angle_at(local)
	_apply()


## Ângulo do dedo em volta do volante; NAN perto do centro, onde o ângulo saltaria.
func _wheel_angle_at(local: Vector2) -> float:
	var b := _buttons[&"wheel"]
	var offset := local - Vector2(b.x, b.y)
	return NAN if offset.length() < b.z * 0.25 else offset.angle()


func _drag(finger: int, point: Vector2) -> void:
	if not _fingers.has(finger):
		return
	var local := get_global_transform_with_canvas().affine_inverse() * point
	var key := _fingers[finger]
	if key == &"wheel":
		var angle := _wheel_angle_at(local)
		if not is_nan(angle) and not is_nan(_wheel_last):
			_wheel_angle = clampf(_wheel_angle + angle_difference(_wheel_last, angle), -WHEEL_RANGE, WHEEL_RANGE)
		_wheel_last = angle
	elif key in [&"left", &"right", &"gas", &"brake", &"drift", &"nitro"]:
		# o dedo pode deslizar de um botão para outro sem levantar
		var under := _button_at(local)
		if under in [&"left", &"right", &"gas", &"brake", &"drift", &"nitro"]:
			_fingers[finger] = under
	_apply()


func _apply() -> void:
	var held := _fingers.values()
	throttle = 1.0 if &"gas" in held or &"nitro" in held else 0.0
	brake = 1.0 if &"brake" in held else 0.0
	handbrake = &"drift" in held
	nitro = &"nitro" in held
	if Settings.steering == "arrows":
		steer = (1.0 if &"right" in held else 0.0) - (1.0 if &"left" in held else 0.0)
	elif Settings.steering == "wheel":
		steer = _wheel_angle / WHEEL_RANGE
	queue_redraw()


func _process(_delta: float) -> void:
	if Settings.steering == "tilt" and is_visible_in_tree():
		var gravity := Input.get_gravity()
		if gravity.length() < 1.0:
			gravity = Input.get_accelerometer()
		var lean := clampf(gravity.x / 4.2, -1.0, 1.0) * (-1.0 if Settings.invert_tilt else 1.0)
		steer = 0.0 if absf(lean) < 0.04 else lean
		queue_redraw()


func _draw() -> void:
	var held := _fingers.values()
	var labels: Array = []
	for key in _buttons:
		var b := _buttons[key]
		var center := Vector2(b.x, b.y)
		var on := key in held
		var accent := Color(1.0, 0.42, 0.28) if key != &"nitro" else Color(0.2, 0.86, 0.9)
		if key == &"wheel":
			_draw_wheel(center, b.z, on)
			continue
		_shapes.disc(center, b.z, Color(accent, 0.55) if on else Color(0.02, 0.05, 0.08, 0.36))
		_shapes.arc(center, b.z, 3.0, 0.0, TAU, Color(1, 1, 1, 0.95 if on else 0.5))
		if key == &"nitro" and nitro_charge > 0.01:
			_shapes.arc(center, b.z - 8.0, 7.0, -PI / 2.0, -PI / 2.0 + TAU * nitro_charge, accent)
		_draw_icon(key, center, b.z, labels)
	if Settings.steering == "tilt":
		var at := Vector2(_safe.position.x + 190, _safe.end.y - 90)
		_shapes.rect(Rect2(at + Vector2(-110, -2), Vector2(220, 4)), Color(1, 1, 1, 0.35))
		_shapes.disc(at + Vector2(steer * 110.0, 0), 14.0, Color(1.0, 0.42, 0.28))
		labels.append(["INCLINE O APARELHO", at + Vector2(0, -34), 18])
	_shapes.flush(self)
	for label: Array in labels:  # o texto vai depois, por cima das formas
		_text(label[0], label[1], label[2])


func _draw_wheel(center: Vector2, radius: float, on: bool) -> void:
	_shapes.disc(center, radius, Color(0.02, 0.05, 0.08, 0.30))
	_shapes.arc(center, radius - 9.0, 18.0, 0.0, TAU, Color(1, 1, 1, 0.85 if on else 0.55), 64)
	for spoke: float in [0.0, PI, PI / 2.0]:
		var dir := Vector2.from_angle(spoke + _wheel_angle)
		_shapes.path(PackedVector2Array([center + dir * 26.0, center + dir * (radius - 16.0)]), 14.0, Color(1, 1, 1, 0.6))
	_shapes.disc(center, 30.0, Color(1, 1, 1, 0.6))
	_shapes.disc(center + Vector2.from_angle(_wheel_angle - PI / 2.0) * (radius - 9.0), 10.0, Color(1.0, 0.42, 0.28))


func _draw_icon(key: StringName, c: Vector2, r: float, labels: Array) -> void:
	var white := Color(1, 1, 1, 0.94)
	var s := r * 0.42
	match key:
		&"left", &"right":
			var d := -1.0 if key == &"left" else 1.0
			_shapes.polygon(PackedVector2Array([c + Vector2(d * s, 0), c + Vector2(-d * s * 0.7, -s),
					c + Vector2(-d * s * 0.7, s)]), white)
		&"gas": labels.append(["ACELERA", c, 26])
		&"brake": labels.append(["FREIO/RÉ", c, 19])
		&"drift": labels.append(["DRIFT", c, 21])
		&"nitro": labels.append(["NITRO", c, 19])
		&"pause":
			_shapes.rect(Rect2(c + Vector2(-10, -12), Vector2(7, 24)), white)
			_shapes.rect(Rect2(c + Vector2(3, -12), Vector2(7, 24)), white)
		&"camera":
			_shapes.path(PackedVector2Array([c + Vector2(-15, -8), c + Vector2(15, -8), c + Vector2(15, 11),
					c + Vector2(-15, 11)]), 3.0, white, true)
			_shapes.arc(c + Vector2(0, 1.5), 5.5, 3.0, 0.0, TAU, white, 20)
			_shapes.rect(Rect2(c + Vector2(-6, -14), Vector2(12, 5)), white)
		&"reset":
			_shapes.arc(c, 12.0, 3.5, 0.6, TAU - 0.4, white, 28)
			_shapes.polygon(PackedVector2Array([c + Vector2(6, -13), c + Vector2(17, -8), c + Vector2(7, -1)]), white)


func _text(text: String, center: Vector2, size_px: int) -> void:
	var extent := _font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size_px)
	draw_string(_font, center + Vector2(-extent.x / 2.0, size_px * 0.36), text, HORIZONTAL_ALIGNMENT_LEFT, -1, size_px,
			Color(1, 1, 1, 0.94))
