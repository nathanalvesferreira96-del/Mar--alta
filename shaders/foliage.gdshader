// Folhas e capim: recorte alfa, vento no vértice e luz atravessando (contraluz do pôr do sol).
shader_type spatial;
render_mode cull_disabled, diffuse_lambert, specular_disabled;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec3 tint : source_color = vec3(1.0);
uniform vec3 backlight : source_color = vec3(0.42, 0.36, 0.12);
uniform float sway = 0.12;
uniform float sway_height = 5.0;
uniform float mip_boost = 0.26;  // recupera a cobertura perdida nos mipmaps

void vertex() {
	float phase = MODEL_MATRIX[3].x * 0.13 + MODEL_MATRIX[3].z * 0.17;
	float h = clamp(VERTEX.y / sway_height, 0.0, 1.3);
	float gust = 0.7 + 0.3 * sin(TIME * 0.6 + phase * 0.3);
	VERTEX.x += sin(TIME * 1.7 + phase + VERTEX.z * 0.8) * sway * h * h * gust;
	VERTEX.z += cos(TIME * 1.3 + phase * 1.7 + VERTEX.x * 0.6) * sway * 0.6 * h * h * gust;
	VERTEX.y += sin(TIME * 2.9 + phase + VERTEX.x * 1.9 + VERTEX.z * 1.3) * sway * 0.25 * h;
}

void fragment() {
	vec4 tex = texture(albedo_tex, UV);
	ALBEDO = tex.rgb * tint;
	// sem isto a folhagem fina some ao longe, porque o mipmap dilui o alfa
	vec2 texel = fwidth(UV * vec2(textureSize(albedo_tex, 0)));
	float mip = max(0.0, log2(max(texel.x, texel.y)));
	ALPHA = tex.a * (1.0 + mip * mip_boost);
	ALPHA_SCISSOR_THRESHOLD = 0.42;
	ROUGHNESS = 1.0;
	BACKLIGHT = backlight;
}
