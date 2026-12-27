// Mar: duas camadas de ondas em mapa normal, reflexo do céu e do sol pelo PBR.
shader_type spatial;
render_mode cull_back, diffuse_lambert, specular_schlick_ggx;

uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec3 deep_color : source_color = vec3(0.04, 0.16, 0.20);

varying vec3 world_pos;
varying float view_distance;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	view_distance = length((MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz);
}

void fragment() {
	vec2 p = world_pos.xz;
	vec3 a = texture(normal_tex, p / 47.0 + TIME * vec2(0.011, 0.006)).rgb;
	vec3 b = texture(normal_tex, p / 13.0 - TIME * vec2(0.021, -0.012)).rgb;
	float far = smoothstep(60.0, 900.0, view_distance);
	ALBEDO = deep_color;
	ROUGHNESS = mix(0.09, 0.28, far);
	METALLIC = 0.0;
	SPECULAR = 0.55;
	NORMAL_MAP = mix(a, b, 0.5);
	NORMAL_MAP_DEPTH = mix(1.1, 0.35, far);
}
