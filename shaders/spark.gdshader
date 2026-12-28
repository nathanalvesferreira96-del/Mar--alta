// Faíscas: traço aditivo alinhado ao movimento (eixo X da instância).
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled;

void vertex() {
	vec3 center = MODEL_MATRIX[3].xyz;
	vec3 axis = MODEL_MATRIX[0].xyz;
	float width = length(MODEL_MATRIX[1].xyz);
	vec3 side = normalize(cross(axis, INV_VIEW_MATRIX[3].xyz - center)) * width;
	POSITION = PROJECTION_MATRIX * (VIEW_MATRIX * vec4(center + axis * VERTEX.x + side * VERTEX.y, 1.0));
}

void fragment() {
	vec2 p = UV * 2.0 - 1.0;
	float core = (1.0 - abs(p.y)) * (1.0 - p.x * p.x);
	ALBEDO = COLOR.rgb * 4.0;
	ALPHA = COLOR.a * core;
}
