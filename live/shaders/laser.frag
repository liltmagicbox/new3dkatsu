in vec2 v_q; in vec3 v_col; out vec4 o;
void main() { float x = v_q.x * 1.5; o = vec4(v_col * exp(-x * x * 4.) * smoothstep(0., 0.02, v_q.y), 0.); }
