// Estrada de terra e acostamento de cascalho.
// COLOR.g = 1 no acostamento. UV2.x: posição lateral (-1..1 = bordas).
shader_type spatial;
render_mode cull_back, diffuse_lambert, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D noise_tex : filter_linear_mipmap, repeat_enable;

void fragment() {
	float shoulder = COLOR.g;
	vec3 albedo = texture(albedo_tex, UV).rgb;
	float n = texture(noise_tex, UV * 0.13).r;
	// sulcos dos pneus no trecho de terra
	float rut = (1.0 - shoulder) * smoothstep(0.2, 0.02, abs(abs(UV2.x) - 0.42 - (n - 0.5) * 0.1));
	albedo *= 1.0 - rut * 0.30;
	albedo *= mix(0.82, 1.15, n);
	albedo = mix(albedo, vec3(dot(albedo, vec3(0.33))) * vec3(0.62, 0.60, 0.58), shoulder * 0.75);
	ALBEDO = albedo;
	ROUGHNESS = mix(0.95, 0.78, rut);
	SPECULAR = 0.35;
	NORMAL_MAP = texture(normal_tex, UV).rgb;
	NORMAL_MAP_DEPTH = 1.0 - rut * 0.6;
}
