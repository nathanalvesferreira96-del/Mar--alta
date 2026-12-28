class_name Hud
extends Control
## Velocímetro, marcha, giro, nitro, minimapa do circuito e tempos de volta.

const FONT := preload("res://assets/fonts/Montserrat-Italic.ttf")
const MAP_SIZE := Vector2(230, 176)

var car: Car
var lap := 1
var lap_time := 0.0
var last_lap := 0.0
var message := ""
var message_time := 0.0
var fps_visible := false
var compact := false  ## visão de cabine: velocímetro no alto, sem cobrir o painel

var _bold := FontVariation.new()
var _medium := FontVariation.new()
var _shapes := Shapes.new()
var _map := PackedVector2Array()
var _map_origin := Vector2.ZERO
var _map_scale := 1.0
var _bounds := Rect2()


func _ready() -> void:
	var weight := TextServerManager.get_primary_interface().name_to_tag("wght")
	_bold.base_font = FONT
	_bold.variation_opentype = {weight: 850}
	_medium.base_font = FONT
	_medium.variation_opentype = {weight: 600}
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var track := TrackData.shared()
	var low := Vector2(INF, INF)
	var high := -low
	for point in track.points:
		var p := Vector2(point.x, point.z)
		low = low.min(p)
		high = high.max(p)
	_bounds = Rect2(low, high - low)
	_map_scale = minf((MAP_SIZE.x - 24.0) / _bounds.size.x, (MAP_SIZE.y - 24.0) / _bounds.size.y)
	for i in range(0, track.count, 4):
		_map.append(_to_map(track.points[i]))
	_map.append(_map[0])


func _to_map(point: Vector3) -> Vector2:
	return (Vector2(point.x, point.z) - _bounds.get_center()) * _map_scale + MAP_SIZE / 2.0


func show_message(text: String, seconds: float) -> void:
	message = text
	message_time = seconds


func _process(delta: float) -> void:
	message_time = maxf(0.0, message_time - delta)
	queue_redraw()


static func clock(seconds: float) -> String:
	if seconds <= 0.0:
		return "--:--.--"
	return "%d:%05.2f" % [int(seconds) / 60, fmod(seconds, 60.0)]


func _text(font: Font, text: String, at: Vector2, size_px: int, color := Color.WHITE,
		align := HORIZONTAL_ALIGNMENT_LEFT) -> void:
	var extent := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size_px)
	var offset := 0.0
	if align == HORIZONTAL_ALIGNMENT_CENTER:
		offset = -extent.x / 2.0
	elif align == HORIZONTAL_ALIGNMENT_RIGHT:
		offset = -extent.x
	draw_string_outline(font, at + Vector2(offset, 0), text, HORIZONTAL_ALIGNMENT_LEFT, -1, size_px, 6, Color(0, 0, 0, 0.45))
	draw_string(font, at + Vector2(offset, 0), text, HORIZONTAL_ALIGNMENT_LEFT, -1, size_px, color)


func _draw() -> void:
	if car == null:
		return
	var safe := TouchControls.safe_rect(self)
	var map_at := safe.position + Vector2(18, 18)
	var dial_at := Vector2(safe.get_center().x, safe.position.y + 154) if compact else Vector2(safe.get_center().x, safe.end.y - 96)
	var zoom := 0.66 if compact else 1.0
	# primeiro todas as formas (uma draw call), depois os textos
	_map_shapes(map_at)
	_dial_shapes(dial_at, zoom)
	_shapes.flush(self)
	_dial_texts(dial_at, zoom)

	var top := Vector2(safe.get_center().x, safe.position.y + 40)
	_text(_bold, clock(lap_time), top + Vector2(0, 6), 34, Color.WHITE, HORIZONTAL_ALIGNMENT_CENTER)
	var line := "VOLTA %d" % lap
	if last_lap > 0.0:
		line += "   ÚLTIMA %s" % clock(last_lap)
	if Settings.best_lap > 0.0:
		line += "   MELHOR %s" % clock(Settings.best_lap)
	_text(_medium, line, top + Vector2(0, 34), 17, Color(1.0, 0.86, 0.7), HORIZONTAL_ALIGNMENT_CENTER)

	if message_time > 0.0:
		var big := 110 if message.length() < 5 else 44
		_text(_bold, message, Vector2(safe.get_center().x, safe.position.y + size.y * 0.34), big,
				Color(1.0, 0.95, 0.85, minf(1.0, message_time * 3.0)), HORIZONTAL_ALIGNMENT_CENTER)
	if fps_visible:
		_text(_medium, "%d fps" % Engine.get_frames_per_second(), safe.position + Vector2(20, MAP_SIZE.y + 44), 16)


func _map_shapes(at: Vector2) -> void:
	_shapes.transform = Transform2D(0.0, at)
	_shapes.rounded_rect(Rect2(Vector2.ZERO, MAP_SIZE), 14.0, Color(0.02, 0.05, 0.09, 0.42))
	_shapes.path(_map, 8.0, Color(0, 0, 0, 0.6), true)
	_shapes.path(_map, 3.5, Color(1, 1, 1, 0.92), true)
	var start := _to_map(car.track.points[0])
	_shapes.rect(Rect2(start - Vector2(3, 8), Vector2(6, 16)), Color(1.0, 0.82, 0.3))
	var here := _to_map(car.global_position)
	var forward := -car.global_basis.z
	var dir := Vector2(forward.x, forward.z).normalized()
	var side := dir.orthogonal()
	_shapes.polygon(PackedVector2Array([here + dir * 11.0, here - dir * 7.0 + side * 7.0,
			here - dir * 7.0 - side * 7.0]), Color(1.0, 0.40, 0.25))
	_shapes.transform = Transform2D.IDENTITY


func _dial_shapes(at: Vector2, zoom: float) -> void:
	_shapes.transform = Transform2D(0.0, Vector2.ONE * zoom, 0.0, at)
	var start := deg_to_rad(150.0)
	var span := deg_to_rad(240.0)
	var fraction := clampf(car.rpm / 8000.0, 0.02, 1.0)
	_shapes.disc(Vector2.ZERO, 92.0, Color(0.02, 0.05, 0.09, 0.42))
	_shapes.arc(Vector2.ZERO, 80.0, 10.0, start, start + span, Color(1, 1, 1, 0.22))
	_shapes.arc(Vector2.ZERO, 80.0, 10.0, start + span * 0.88, start + span, Color(1.0, 0.25, 0.2, 0.8))
	var color := Color(0.25, 0.9, 0.95) if car.rpm < 7000.0 else Color(1.0, 0.45, 0.25)
	_shapes.arc(Vector2.ZERO, 80.0, 10.0, start, start + span * fraction, color)
	# nitro
	var bar := Rect2(104, -46, 14, 92)
	_shapes.rect(bar, Color(0, 0, 0, 0.45))
	var fill := car.nitro_charge
	_shapes.rect(Rect2(bar.position + Vector2(2, 2 + (bar.size.y - 4) * (1.0 - fill)), Vector2(10, (bar.size.y - 4) * fill)),
			Color(0.9, 0.98, 1.0) if car.nitro_active else Color(0.2, 0.86, 0.95))
	_shapes.transform = Transform2D.IDENTITY


func _dial_texts(at: Vector2, zoom: float) -> void:
	draw_set_transform(at, 0.0, Vector2.ONE * zoom)
	_text(_bold, "%d" % roundi(car.speed * 3.6), Vector2(0, 12), 52, Color.WHITE, HORIZONTAL_ALIGNMENT_CENTER)
	_text(_medium, "km/h", Vector2(0, 34), 16, Color(0.8, 0.88, 0.92), HORIZONTAL_ALIGNMENT_CENTER)
	var gear := "R" if car.gear < 0 else str(car.gear)
	_text(_bold, gear, Vector2(0, 70), 30, Color(1.0, 0.82, 0.45), HORIZONTAL_ALIGNMENT_CENTER)
	_text(_medium, "N₂O", Vector2(111, 66), 13, Color(0.7, 0.95, 1.0), HORIZONTAL_ALIGNMENT_CENTER)
	draw_set_transform(Vector2.ZERO)
