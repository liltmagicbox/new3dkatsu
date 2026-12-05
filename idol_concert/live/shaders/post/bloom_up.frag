// 3x3 tent upsample, additively blended onto the next bigger mip
in vec2 v_uv; out vec4 o; uniform sampler2D src; uniform vec2 texel; uniform float radius;
void main() { vec2 t = texel * radius; vec3 s = vec3(0);
    s += texture(src, v_uv + vec2(-t.x, t.y)).rgb + texture(src, v_uv + vec2(t.x, t.y)).rgb + texture(src, v_uv + vec2(-t.x, -t.y)).rgb + texture(src, v_uv + vec2(t.x, -t.y)).rgb;
    s += 2. * (texture(src, v_uv + vec2(0, t.y)).rgb + texture(src, v_uv + vec2(0, -t.y)).rgb + texture(src, v_uv + vec2(t.x, 0)).rgb + texture(src, v_uv + vec2(-t.x, 0)).rgb);
    s += 4. * texture(src, v_uv).rgb; o = vec4(s / 16., 1.); }
