// composite: add a (half-res) texture onto the current target
in vec2 v_uv; out vec4 o; layout(binding = 3) uniform sampler2D src;
void main() { o = vec4(texture(src, v_uv).rgb, 0.); }
