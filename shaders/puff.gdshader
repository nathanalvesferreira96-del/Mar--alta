// Fumaça, poeira e respingo: quadrado virado para a câmera, um por instância.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

uniform sampler2D tex : source_color, filter_linear_mipmap;

void vertex() {
	float size = length(MODEL_MATRIX[0].xyz);
	float a = INSTANCE_CUSTOM.x;
	vec3 right = INV_VIEW_MATRIX[0].xyz * cos(a) + INV_VIEW_MATRIX[1].xyz * sin(a);
	vec3 up = INV_VIEW_MATRIX[1].xyz * cos(a) - INV_VIEW_MATRIX[0].xyz * sin(a);
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(vec4(right * size, 0.0), vec4(up * size, 0.0),
			vec4(INV_VIEW_MATRIX[2].xyz * size, 0.0), MODEL_MATRIX[3]);
}

void fragment() {
	vec4 t = texture(tex, UV);
	ALBEDO = COLOR.rgb * t.rgb;
	// some perto da lente, para a nuvem não cobrir a tela
	ALPHA = COLOR.a * t.a * smoothstep(0.7, 2.6, -VERTEX.z);
}
