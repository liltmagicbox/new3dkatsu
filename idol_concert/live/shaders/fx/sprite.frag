in vec2 v_q; in vec3 v_col; out vec4 o;
void main() { float r2 = dot(v_q, v_q); if (r2 > 1.) discard; o = vec4(v_col * exp(-r2 * 3.), 0.); }
