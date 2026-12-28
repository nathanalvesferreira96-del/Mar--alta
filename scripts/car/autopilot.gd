class_name Autopilot
extends RefCounted
## Segue o traçado sozinho (perseguição de ponto), para testes e medições.

var top_speed := 62.0
var lateral_offset := 0.0


func drive(car: Car) -> void:
	var track := car.track
	var speed := maxf(car.forward_speed, 0.0)
	var look := 9.0 + speed * 0.55
	var goal := track.transform_at(car.track_s + look, lateral_offset).origin
	var local := car.global_transform.affine_inverse() * goal
	var angle := atan2(local.x, -local.z)
	# curvatura do arco até o alvo -> ângulo de esterço -> fração do volante
	var wheel := atan(2.0 * 2.7 * sin(angle) / maxf(Vector2(local.x, local.z).length(), 1.0))
	var limit := lerpf(0.58, 0.14, clampf(speed / 55.0, 0.0, 1.0))
	car.steer = clampf(wheel / limit * 1.15, -1.0, 1.0)

	# velocidade alvo: a mais lenta curva à frente que ainda dá tempo de frear
	var target := top_speed
	var reach := 12.0 + speed * speed / (2.0 * 7.0)
	var d := 0.0
	while d <= reach:
		var i := int(fposmod(car.track_s + d, track.length) / track.spacing) % track.count
		var bend := absf(track.curvature[i])
		if bend > 0.0005:
			var grip := 0.62 if track.dirt[i] > 0.5 else 0.86
			var corner := sqrt(grip * 9.81 / bend)
			target = minf(target, sqrt(corner * corner + 2.0 * 7.0 * maxf(d - 6.0, 0.0)))
		d += 4.0
	car.throttle = clampf((target - speed) * 0.35 + 0.15, 0.0, 1.0)
	car.brake = clampf((speed - target - 1.0) * 0.25, 0.0, 1.0)
	if car.brake > 0.0:
		car.throttle = 0.0
	car.handbrake = false
	car.nitro = speed > 30.0 and target >= top_speed - 1.0 and absf(angle) < 0.04
