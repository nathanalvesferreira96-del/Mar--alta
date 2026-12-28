// Marca de pneu no chão: faixa escura com sulcos e bordas suaves.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

void fragment() {
	float edge = smoothstep(0.0, 0.18, UV.x) * smoothstep(1.0, 0.82, UV.x);
	float tread = 0.82 + 0.18 * step(0.35, fract(UV.x * 3.5));
	ALBEDO = COLOR.rgb;
	ALPHA = COLOR.a * edge * tread;
}
