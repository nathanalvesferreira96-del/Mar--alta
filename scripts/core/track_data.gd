class_name TrackData
extends RefCounted
## Traçado do circuito (assets/data/track.json) com busca do ponto mais próximo.
## Usado para superfície sob as rodas, voltas, minimapa e piloto automático.

enum Surface { ASPHALT, DIRT, GRAVEL, GRASS, SAND }

const PATH := "res://assets/data/track.json"
const CELL := 24.0
const SHOULDER := 1.5

var length := 0.0
var spacing := 2.0
var count := 0
var spawn_s := 0.0
var dirt_range := Vector2.ZERO
var points := PackedVector3Array()
var tangents := PackedVector3Array()
var rights := PackedVector3Array()
var half_width := PackedFloat32Array()
var bank := PackedFloat32Array()
var curvature := PackedFloat32Array()  ## positivo = curva à direita
var dirt := PackedFloat32Array()

var _grid: Dictionary[Vector2i, PackedInt32Array] = {}

static var _shared: TrackData


static func shared() -> TrackData:
	if _shared == null:
		_shared = TrackData.new()
		_shared.load_file(PATH)
	return _shared


func load_file(path: String) -> void:
	var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(path))
	length = data["length"]
	spacing = data["spacing"]
	count = int(data["count"])
	spawn_s = data["spawn_s"]
	dirt_range = Vector2(data["dirt_range"][0], data["dirt_range"][1])
	points.resize(count)
	tangents.resize(count)
	rights.resize(count)
	for i in count:
		points[i] = Vector3(data["x"][i], data["y"][i], data["z"][i])
		tangents[i] = Vector3(data["tx"][i], data["ty"][i], data["tz"][i]).normalized()
		rights[i] = tangents[i].cross(Vector3.UP).normalized()
		var key := _cell(points[i])
		if not _grid.has(key):
			_grid[key] = PackedInt32Array()
		_grid[key].append(i)
	half_width = PackedFloat32Array(data["half_width"])
	bank = PackedFloat32Array(data["bank"])
	curvature = PackedFloat32Array(data["curvature"])
	dirt = PackedFloat32Array(data["dirt"])


func _cell(p: Vector3) -> Vector2i:
	return Vector2i(floori(p.x / CELL), floori(p.z / CELL))


static func _flat_distance_sq(a: Vector3, b: Vector3) -> float:
	var dx := a.x - b.x
	var dz := a.z - b.z
	return dx * dx + dz * dz


## Índice da amostra mais próxima no plano XZ. `hint` (resultado anterior) acelera a busca.
func nearest(pos: Vector3, hint: int = -1) -> int:
	var best := -1
	var best_d := INF
	if hint >= 0:
		for k in range(-6, 7):
			var i := posmod(hint + k, count)
			var d := _flat_distance_sq(pos, points[i])
			if d < best_d:
				best_d = d
				best = i
		if best_d < 144.0 and best != posmod(hint - 6, count) and best != posmod(hint + 6, count):
			return best
	var center := _cell(pos)
	for ring in range(1, 6):
		for dx in range(-ring, ring + 1):
			for dz in range(-ring, ring + 1):
				var key := center + Vector2i(dx, dz)
				if not _grid.has(key):
					continue
				for i in _grid[key]:
					var d := _flat_distance_sq(pos, points[i])
					if d < best_d:
						best_d = d
						best = i
		if best >= 0 and sqrt(best_d) <= ring * CELL:
			return best
	for i in count:
		var d := _flat_distance_sq(pos, points[i])
		if d < best_d:
			best_d = d
			best = i
	return best


## Distância percorrida (0..length) e deslocamento lateral (+ = direita) de um ponto.
func project(pos: Vector3, index: int) -> Vector2:
	var rel := pos - points[index]
	var s := fposmod(index * spacing + rel.dot(tangents[index]), length)
	return Vector2(s, rel.dot(rights[index]))


func surface_at(pos: Vector3, index: int) -> Surface:
	var lat := absf((pos - points[index]).dot(rights[index]))
	if lat <= half_width[index]:
		return Surface.DIRT if dirt[index] > 0.5 else Surface.ASPHALT
	if lat <= half_width[index] + SHOULDER:
		return Surface.GRAVEL
	if dirt[index] > 0.5 and lat <= half_width[index] + 6.0:
		return Surface.DIRT
	return Surface.SAND if pos.y < 2.0 else Surface.GRASS


func point_at(s: float) -> Vector3:
	var f := fposmod(s, length) / spacing
	var i := int(f) % count
	return points[i].lerp(points[(i + 1) % count], f - floorf(f))


func tangent_at(s: float) -> Vector3:
	return tangents[int(fposmod(s, length) / spacing) % count]


## Transformação sobre a pista em `s`, deslocada `lateral` m, com -Z apontando para a frente.
func transform_at(s: float, lateral: float = 0.0, lift: float = 0.0) -> Transform3D:
	var i := int(fposmod(s, length) / spacing) % count
	var origin := point_at(s) + rights[i] * lateral
	origin.y += lift - lateral * tan(bank[i])
	return Transform3D(Basis.looking_at(tangents[i], Vector3.UP), origin)
