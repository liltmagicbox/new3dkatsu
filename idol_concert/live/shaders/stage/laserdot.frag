in vec2 v_q; in vec3 v_col; out vec4 o;
void main() { float r2 = dot(v_q, v_q); o = vec4(v_col * (exp(-r2 * 9.) * 3. + exp(-r2 * 2.5) * 0.3), 0.); }
