// Relevo costeiro: mistura por cor de vértice (r capim, g rocha, b areia, a terra).
shader_type spatial;
render_mode cull_back, diffuse_lambert, specular_schlick_ggx;

uniform sampler2D grass_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D rock_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D rock_normal : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D sand_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D dirt_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D noise_tex : filter_linear_mipmap, repeat_enable;

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 p = world_pos.xz;
	vec4 macro = texture(noise_tex, p * 0.0031);
	vec4 w = COLOR;
	// bordas irregulares entre os materiais
	w.gba *= 1.0 + (macro.g - 0.5) * 2.2;
	w = clamp(w, 0.0, 1.0);
	w /= max(w.r + w.g + w.b + w.a, 0.001);
	vec2 cliff_uv = vec2((world_pos.x + world_pos.z) * 0.11, world_pos.y * 0.14);
	// ao longe o detalhe vira a cor média, para o ladrilho não aparecer
	float far_fade = smoothstep(35.0, 220.0, length(VERTEX)) * 0.85;
	vec3 grass = mix(texture(grass_tex, p * 0.14).rgb, textureLod(grass_tex, vec2(0.5), 12.0).rgb, far_fade);
	float patches = texture(noise_tex, p * 0.0117 + vec2(0.19, 0.53)).g;
	vec3 albedo = grass * mix(0.65, 1.35, macro.r) * mix(0.82, 1.18, patches) * w.r;
	albedo += texture(rock_tex, cliff_uv).rgb * mix(0.8, 1.15, macro.b) * w.g;
	albedo += texture(sand_tex, p * 0.19).rgb * w.b;
	albedo += texture(dirt_tex, p * 0.17).rgb * w.a;
	// areia molhada perto da água
	float wet = 1.0 - smoothstep(0.15, 0.75, world_pos.y);
	ALBEDO = albedo * (1.0 - wet * 0.45);
	ROUGHNESS = mix(0.94, 0.3, wet);
	SPECULAR = 0.3;
	NORMAL_MAP = texture(rock_normal, cliff_uv).rgb;
	NORMAL_MAP_DEPTH = w.g;
}
