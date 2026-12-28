// Faróis, lanternas de freio e ré numa só superfície. UV2.x = tipo (0, 1, 2).
shader_type spatial;
render_mode cull_back, diffuse_lambert, specular_schlick_ggx;

uniform float head_energy = 1.6;
uniform float brake_energy = 0.9;
uniform float reverse_energy = 0.0;

void fragment() {
	ALBEDO = pow(COLOR.rgb, vec3(2.2));
	ROUGHNESS = 0.1;
	METALLIC = 0.2;
	vec3 glow = vec3(1.0, 0.85, 0.60) * head_energy;
	if (UV2.x > 1.5) {
		glow = vec3(1.0, 0.94, 0.80) * reverse_energy;
	} else if (UV2.x > 0.5) {
		glow = vec3(1.0, 0.015, 0.006) * brake_energy;
	}
	EMISSION = glow;
}
