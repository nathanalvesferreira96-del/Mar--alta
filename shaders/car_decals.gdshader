// Placa, instrumentos e multimídia. UV2.x = 1 onde a textura acende (telas).
shader_type spatial;
render_mode cull_back, diffuse_lambert, specular_schlick_ggx;

uniform sampler2D atlas : source_color, filter_linear_mipmap_anisotropic;

void fragment() {
	vec3 color = texture(atlas, UV).rgb;
	ALBEDO = color * mix(1.0, 0.15, UV2.x);
	ROUGHNESS = 0.3;
	EMISSION = color * UV2.x * 1.2;
}
