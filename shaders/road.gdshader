// Asfalto PBR com pintura de pista, largada e transição para a terra.
// UV: ladrilho de 5 m. UV2.x: posição lateral (-1..1 = bordas), UV2.y: metros ao longo da pista.
// COLOR.r: quanto o trecho é de terra.
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rough_tex : hint_roughness_r, filter_linear_mipmap, repeat_enable;
uniform sampler2D dirt_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D noise_tex : filter_linear_mipmap, repeat_enable;
uniform float track_length = 2500.0;
uniform float half_width = 5.6;
uniform sampler2D puddle_tex : filter_linear_mipmap, repeat_disable;  // scripts/world/puddles.gd
uniform float wetness : hint_range(0, 1) = 0.7;                      // película de chuva recente

float band(float x, float center, float half_size) {
	float aa = max(fwidth(x), 0.0005);
	return 1.0 - smoothstep(half_size - aa, half_size + aa, abs(x - center));
}

void fragment() {
	float lat = UV2.x * half_width;    // metros a partir do eixo
	float s = UV2.y;
	vec3 albedo = texture(albedo_tex, UV).rgb;
	float rough = texture(rough_tex, UV).r;
	float wear = texture(noise_tex, vec2(lat * 0.23, s * 0.037)).g;

	// pintura: bordas brancas e eixo amarelo tracejado
	float edge = band(abs(lat), half_width - 0.42, 0.075);
	float dash = band(fract(s / 9.0), 0.27, 0.27);
	float center = band(lat, 0.0, 0.07) * dash;
	// largada quadriculada e posições de grid
	float line_s = mod(s + 1.2, track_length) - 1.2;
	float in_line = step(0.0, line_s) * step(line_s, 1.2);
	float checker = mod(floor(line_s / 0.6) + floor(lat / 0.6), 2.0);
	float back = track_length - s;
	float grid = step(4.0, back) * step(back, 34.0) * (
			band(mod(back, 8.0), 5.0, 0.08) * step(abs(abs(lat) - 2.4), 1.0)
			+ band(abs(abs(lat) - 2.4), 1.0, 0.07) * step(5.0, mod(back, 8.0)) * step(mod(back, 8.0), 6.2));

	float paint_mask = smoothstep(0.18, 0.55, wear + 0.2);
	float white = clamp(edge + grid + in_line * step(0.5, checker), 0.0, 1.0) * paint_mask;
	float black = in_line * step(checker, 0.5);
	albedo = mix(albedo, vec3(0.62, 0.60, 0.55), white);
	albedo = mix(albedo, vec3(0.70, 0.40, 0.03), center * paint_mask);
	albedo = mix(albedo, vec3(0.012), black);
	rough = mix(rough, 0.55, max(white, center));

	// trilho de borracha na linha de corrida
	float rubber = smoothstep(1.1, 0.0, abs(abs(lat) - 2.3)) * (0.5 + 0.5 * wear);
	albedo *= 1.0 - rubber * 0.16;

	float dirt = smoothstep(0.02, 0.98, COLOR.r + (texture(noise_tex, UV * 0.21).b - 0.5) * 0.5);
	dirt *= step(0.001, COLOR.r);
	albedo = mix(albedo, texture(dirt_tex, UV).rgb, dirt);

	// molhado: película irregular no asfalto e poças que espelham o céu
	float damp = wetness * (0.45 + 0.55 * texture(noise_tex, vec2(lat * 0.071, s * 0.0091)).r) * (1.0 - dirt * 0.7);
	float puddle = texture(puddle_tex, vec2(UV2.x * 0.5 + 0.5, s / track_length)).r;
	puddle = smoothstep(0.15, 0.9, puddle + (texture(noise_tex, UV * 0.9).g - 0.5) * 0.6) * (1.0 - dirt);
	float rim = smoothstep(0.02, 0.6, texture(puddle_tex, vec2(UV2.x * 0.5 + 0.5, s / track_length), 1.5).r);

	albedo *= mix(1.0, 0.72, max(damp, rim * 0.9));
	albedo *= mix(1.0, 0.45, puddle);
	rough = mix(mix(rough, 0.95, dirt), rough * 0.52, max(damp, rim));
	// vento e grãos quebram o espelho: a rugosidade varia dentro da poça
	rough = mix(rough, 0.02 + 0.16 * smoothstep(0.35, 0.8, texture(noise_tex, UV * 0.37).b), puddle);

	ALBEDO = albedo;
	ROUGHNESS = rough;
	METALLIC = 0.0;
	SPECULAR = mix(0.5, 0.6, puddle);
	// a água cobre o relevo do asfalto: na poça a normal fica lisa
	NORMAL_MAP = mix(texture(normal_tex, UV).rgb, vec3(0.5, 0.5, 1.0), puddle);
	NORMAL_MAP_DEPTH = (0.55 - max(white, center) * 0.3) * (1.0 - 0.35 * damp);
}
