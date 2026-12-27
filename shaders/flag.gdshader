// Bandeirola ondulando; COLOR.r cresce do mastro para a ponta.
shader_type spatial;
render_mode cull_disabled, diffuse_lambert;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap;

void vertex() {
	float phase = MODEL_MATRIX[3].x * 0.37 + MODEL_MATRIX[3].z * 0.21;
	float amp = COLOR.r;
	VERTEX.z += sin(TIME * 4.2 - VERTEX.y * 1.9 + COLOR.r * 5.0 + phase) * 0.15 * amp;
	VERTEX.x -= amp * amp * 0.05;
}

void fragment() {
	vec3 albedo = texture(albedo_tex, UV).rgb;
	ALBEDO = albedo;
	ROUGHNESS = 0.8;
	BACKLIGHT = albedo * 0.45;
}
