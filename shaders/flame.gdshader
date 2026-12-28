// Chama do nitro: cone aditivo com núcleo azul e ponta alaranjada que tremula.
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled;

uniform float phase = 0.0;

varying float along;

void vertex() {
	along = clamp(VERTEX.y / 0.72 + 0.5, 0.0, 1.0);  // 0 no escapamento, 1 na ponta
	float flicker = sin(TIME * 47.0 + phase) * 0.5 + sin(TIME * 83.0 + phase * 2.3) * 0.5;
	VERTEX.y += along * flicker * 0.09;
	VERTEX.xz *= 1.0 + flicker * 0.12;
}

void fragment() {
	vec3 core = vec3(0.10, 0.36, 1.0);
	vec3 tip = vec3(1.0, 0.30, 0.04);
	float rim = pow(abs(dot(NORMAL, VIEW)), 1.4);
	ALBEDO = mix(core, tip, smoothstep(0.2, 0.65, along)) * 1.9;
	ALPHA = (1.0 - smoothstep(0.35, 1.0, along)) * (0.35 + 0.65 * rim);
}
