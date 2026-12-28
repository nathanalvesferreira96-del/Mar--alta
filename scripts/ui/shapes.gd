class_name Shapes
extends RefCounted
## Junta todas as formas de um controle num único conjunto de triângulos (uma draw call),
## com borda suavizada. Sem isto, cada círculo e arco do painel vira uma draw call.

const FEATHER := 1.2

var transform := Transform2D.IDENTITY
var _points := PackedVector2Array()
var _colors := PackedColorArray()
var _indices := PackedInt32Array()


func _vertex(point: Vector2, color: Color) -> void:
	_points.append(transform * point)
	_colors.append(color)


func _quad(a: int, b: int, c: int, d: int) -> void:
	_indices.append_array(PackedInt32Array([a, b, c, a, c, d]))


## Une `count` pares de anéis de vértices: cada anel tem `lanes` pontos.
func _stitch(first: int, count: int, lanes: int) -> void:
	for i in count - 1:
		var base := first + i * lanes
		for lane in lanes - 1:
			_quad(base + lane, base + lane + lanes, base + lane + lanes + 1, base + lane + 1)


func arc(center: Vector2, radius: float, width: float, from: float, to: float, color: Color, segments := 48) -> void:
	var first := _points.size()
	var clear := Color(color, 0.0)
	var half := width * 0.5
	var steps := maxi(2, int(segments * absf(to - from) / TAU) + 2)
	for i in steps:
		var dir := Vector2.from_angle(lerpf(from, to, i / float(steps - 1)))
		_vertex(center + dir * (radius - half - FEATHER), clear)
		_vertex(center + dir * (radius - half), color)
		_vertex(center + dir * (radius + half), color)
		_vertex(center + dir * (radius + half + FEATHER), clear)
	_stitch(first, steps, 4)


func disc(center: Vector2, radius: float, color: Color, segments := 40) -> void:
	var first := _points.size()
	var clear := Color(color, 0.0)
	_vertex(center, color)
	for i in segments:
		var dir := Vector2.from_angle(TAU * i / segments)
		_vertex(center + dir * radius, color)
		_vertex(center + dir * (radius + FEATHER), clear)
	for i in segments:
		var a := first + 1 + i * 2
		var b := first + 1 + ((i + 1) % segments) * 2
		_indices.append_array(PackedInt32Array([first, a, b]))
		_quad(a, a + 1, b + 1, b)


## Linha grossa por uma sequência de pontos (cantos em esquadria limitada).
func path(points: PackedVector2Array, width: float, color: Color, closed := false) -> void:
	var count := points.size()
	if count < 2:
		return
	var first := _points.size()
	var clear := Color(color, 0.0)
	var half := width * 0.5
	var total := count + 1 if closed else count
	for i in total:
		var here := points[i % count]
		var before := points[(i - 1 + count) % count] if closed or i > 0 else here
		var after := points[(i + 1) % count] if closed or i < count - 1 else here
		var a := (here - before).normalized()
		var b := (after - here).normalized()
		var tangent := (a + b).normalized()
		if tangent == Vector2.ZERO:
			tangent = a if a != Vector2.ZERO else b
		var normal := tangent.orthogonal()
		var reference := (a if a != Vector2.ZERO else b).orthogonal()
		var miter := 1.0 / maxf(normal.dot(reference), 0.45)
		_vertex(here + normal * (half + FEATHER) * miter, clear)
		_vertex(here + normal * half * miter, color)
		_vertex(here - normal * half * miter, color)
		_vertex(here - normal * (half + FEATHER) * miter, clear)
	_stitch(first, total, 4)


func polygon(points: PackedVector2Array, color: Color) -> void:
	var first := _points.size()
	var local := Geometry2D.triangulate_polygon(points)
	for p in points:
		_vertex(p, color)
	for index in local:
		_indices.append(first + index)


func rect(area: Rect2, color: Color) -> void:
	polygon(PackedVector2Array([area.position, Vector2(area.end.x, area.position.y), area.end,
			Vector2(area.position.x, area.end.y)]), color)


func rounded_rect(area: Rect2, radius: float, color: Color) -> void:
	var points := PackedVector2Array()
	var corners := [area.position + Vector2(radius, radius), Vector2(area.end.x - radius, area.position.y + radius),
			area.end - Vector2(radius, radius), Vector2(area.position.x + radius, area.end.y - radius)]
	for c in 4:
		for i in 7:
			points.append((corners[c] as Vector2) + Vector2.from_angle(PI + c * PI / 2.0 + i * PI / 12.0) * radius)
	polygon(points, color)


## Envia tudo para o controle e esvazia.
func flush(item: CanvasItem) -> void:
	if not _indices.is_empty():
		RenderingServer.canvas_item_add_triangle_array(item.get_canvas_item(), _indices, _points, _colors)
	_points.clear()
	_colors.clear()
	_indices.clear()
	transform = Transform2D.IDENTITY
