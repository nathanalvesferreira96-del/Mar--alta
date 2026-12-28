class_name Puddles
extends RefCounted
## Poças do circuito. Um único mapa (largura da pista × comprimento) serve o shader
## do asfalto e a física, para a poça que se vê ser a mesma em que o carro escorrega.

const COLS := 64
const ROWS := 2048
const SEED := 7

static var _shared: Puddles

var image: Image
var texture: ImageTexture
var _track: TrackData


static func shared() -> Puddles:
	if _shared == null:
		_shared = Puddles.new(TrackData.shared())
	return _shared


func _init(track: TrackData) -> void:
	_track = track
	image = Image.create_empty(COLS, ROWS, false, Image.FORMAT_L8)
	var rng := RandomNumberGenerator.new()
	rng.seed = SEED
	var noise := FastNoiseLite.new()
	noise.seed = SEED
	noise.frequency = 0.45
	var row_m := track.length / ROWS
	# a primeira poça fica logo depois da largada, para aparecer já na primeira curva
	var s := 24.0
	while s < track.length - 60.0:
		var i := int(s / track.spacing) % track.count
		var half_length := rng.randf_range(3.0, 8.5)
		var half_width := rng.randf_range(0.9, 2.0)
		var limit := track.half_width[i]
		# acumula nas bordas e, em curva inclinada, do lado mais baixo
		var side := 1.0 if rng.randf() < 0.5 else -1.0
		if absf(track.bank[i]) > 0.012:
			side = signf(track.bank[i])
		var lateral := side * rng.randf_range(limit * 0.35, limit - 0.9)
		if rng.randf() < 0.3:
			lateral = rng.randf_range(-2.0, 2.0)  # algumas bem na linha
		if track.dirt[i] < 0.3:
			_stamp(noise, s, lateral, half_length, half_width, limit, row_m)
			if rng.randf() < 0.55:  # poça menor ao lado, do outro lado da pista
				_stamp(noise, s + rng.randf_range(-7.0, 12.0), -lateral * rng.randf_range(0.4, 0.9),
						half_length * 0.5, half_width * 0.6, limit, row_m)
		s += half_length * 2.0 + rng.randf_range(8.0, 30.0)
	var mip := image.duplicate() as Image
	mip.generate_mipmaps()
	texture = ImageTexture.create_from_image(mip)


func _stamp(noise: FastNoiseLite, s: float, lateral: float, half_length: float, half_width: float,
		limit: float, row_m: float) -> void:
	var col_m := limit * 2.0 / COLS
	var center_col := (lateral + limit) / col_m
	var center_row := s / row_m
	var reach_col := int(half_width * 1.5 / col_m) + 1
	var reach_row := int(half_length * 1.4 / row_m) + 1
	for row in range(int(center_row) - reach_row, int(center_row) + reach_row + 1):
		for col in range(maxi(0, int(center_col) - reach_col), mini(COLS, int(center_col) + reach_col + 1)):
			var across := (col + 0.5 - center_col) * col_m / half_width
			var along := (row + 0.5 - center_row) * row_m / half_length
			var edge := noise.get_noise_2d(col * col_m, row * row_m) * 0.85  # contorno irregular
			var value := 1.0 - smoothstep(0.72, 1.08, Vector2(across, along).length() + edge)
			var y := posmod(row, ROWS)
			if value > image.get_pixel(col, y).r:
				image.set_pixel(col, y, Color(value, value, value))


## Quanto há de poça (0..1) em `s` metros, a `lateral` metros do eixo.
func wetness_at(s: float, lateral: float, road_half_width: float) -> float:
	var u := lateral / road_half_width * 0.5 + 0.5
	if u < 0.0 or u >= 1.0:
		return 0.0
	var row := int(fposmod(s, _track.length) / _track.length * ROWS) % ROWS
	return image.get_pixel(int(u * COLS), row).r
