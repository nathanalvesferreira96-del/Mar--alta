// Lataria com verniz (clearcoat), pintura da equipe e sujeira progressiva, numa só superfície.
// COLOR.rgb = cor (sRGB)   COLOR.a = quanto aquela parte suja primeiro
// UV = (metálico, rugosidade)   UV2 = (verniz, recebe a pintura da equipe)
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform vec3 accent_color : source_color = vec3(0.94, 0.34, 0.22);
uniform vec3 stripe_color : source_color = vec3(0.95, 0.90, 0.78);
uniform vec3 dirt_color : source_color = vec3(0.30, 0.19, 0.11);
uniform float dirt_amount : hint_range(0, 1) = 0.0;
uniform sampler2D noise_tex : filter_linear_mipmap, repeat_enable;

varying vec3 obj_pos;
varying vec3 obj_normal;

void vertex() {
	obj_pos = VERTEX;
	obj_normal = NORMAL;
}

float band(float d, float half_width) {
	float aa = max(fwidth(d), 0.001);
	return 1.0 - smoothstep(half_width - aa, half_width + aa, abs(d));
}

void fragment() {
	vec3 color = pow(COLOR.rgb, vec3(2.2));
	if (UV2.y > 0.5) {
		float side = smoothstep(0.55, 0.75, abs(obj_normal.x));
		float top = smoothstep(0.6, 0.8, obj_normal.y);
		// "maré" subindo pela lateral e duas faixas fora do centro no capô, teto e traseira
		float wave = 0.47 + 0.20 * smoothstep(-0.5, 1.8, obj_pos.z) + 0.022 * sin(obj_pos.z * 3.3);
		float accent = max(side * band(obj_pos.y - wave, 0.048), top * band(obj_pos.x + 0.33, 0.085));
		float pin = max(side * band(obj_pos.y - wave - 0.088, 0.010), top * band(obj_pos.x + 0.185, 0.016));
		color = mix(color, accent_color, accent);
		color = mix(color, stripe_color, pin);
	}
	float grain = texture(noise_tex, obj_pos.zy * 0.55 + obj_pos.xz * 0.23).r;
	float fine = texture(noise_tex, obj_pos.zx * 2.3 + obj_pos.yz * 1.7).g;
	float grime = smoothstep(0.0, 0.55, dirt_amount * (COLOR.a * 1.5 + 0.22) - (1.0 - grain) * 0.55 - fine * 0.12);
	ALBEDO = mix(color, dirt_color * mix(0.75, 1.2, fine), grime);
	METALLIC = mix(UV.x, 0.0, grime);
	ROUGHNESS = mix(UV.y, 0.92, grime);
	CLEARCOAT = UV2.x * (1.0 - grime);
	CLEARCOAT_ROUGHNESS = 0.04;
}
