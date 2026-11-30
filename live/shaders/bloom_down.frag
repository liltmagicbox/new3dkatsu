// 13-tap downsample (Jimenez, CoD:AW). first pass uses Karis average to kill fireflies.
in vec2 v_uv; out vec4 o; uniform sampler2D src; uniform vec2 texel; uniform int first; uniform float threshold;
vec3 S(vec2 o) { return texture(src, v_uv + o * texel).rgb; }
float w(vec3 c) { return 1. / (1. + dot(c, vec3(.2126, .7152, .0722)) * .25); }
void main() {
    vec3 a = S(vec2(-2, 2)), b = S(vec2(0, 2)), c = S(vec2(2, 2)), d = S(vec2(-2, 0)), e = S(vec2(0)), f = S(vec2(2, 0));
    vec3 g = S(vec2(-2, -2)), h = S(vec2(0, -2)), i = S(vec2(2, -2)), j = S(vec2(-1, 1)), k = S(vec2(1, 1)), l = S(vec2(-1, -1)), m = S(vec2(1, -1));
    vec3 r;
    if (first == 1) {
        vec3 g0 = (j + k + l + m) * .25, g1 = (a + b + d + e) * .25, g2 = (b + c + e + f) * .25, g3 = (d + e + g + h) * .25, g4 = (e + f + h + i) * .25;
        float w0 = w(g0) * .5, w1 = w(g1) * .125, w2 = w(g2) * .125, w3 = w(g3) * .125, w4 = w(g4) * .125;
        r = (g0 * w0 + g1 * w1 + g2 * w2 + g3 * w3 + g4 * w4) / (w0 + w1 + w2 + w3 + w4);
        r = max(r - threshold, 0.);
    } else r = e * .125 + (a + c + g + i) * .03125 + (b + d + f + h) * .0625 + (j + k + l + m) * .125;
    o = vec4(r, 1.);
}
