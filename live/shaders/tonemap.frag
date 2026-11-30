// HDR -> display. exposure, bloom mix, ACES (Hill fit), sRGB, vignette, grain.
in vec2 v_uv; out vec4 o; uniform sampler2D hdr; uniform sampler2D bloom; uniform float bloom_mix; uniform float exposure; uniform float time;
const mat3 ACESIn = mat3(0.59719, 0.07600, 0.02840, 0.35458, 0.90834, 0.13383, 0.04823, 0.01566, 0.83777);
const mat3 ACESOut = mat3(1.60475, -0.10208, -0.00327, -0.53108, 1.10813, -0.07276, -0.07367, -0.00605, 1.07602);
vec3 RRTODT(vec3 v) { vec3 a = v * (v + 0.0245786) - 0.000090537; vec3 b = v * (0.983729 * v + 0.4329510) + 0.238081; return a / b; }
vec3 aces(vec3 c) { return clamp(ACESOut * RRTODT(ACESIn * c), 0., 1.); }
vec3 srgb(vec3 c) { return mix(c * 12.92, 1.055 * pow(c, vec3(1. / 2.4)) - 0.055, step(0.0031308, c)); }
void main() {
    vec3 c = texture(hdr, v_uv).rgb; vec3 b = texture(bloom, v_uv).rgb;
    c = mix(c, b, bloom_mix) * exposure;
    vec2 q = v_uv - .5; c *= 1. - dot(q, q) * 0.5;
    c = srgb(aces(c));
    c += (fract(sin(dot(v_uv * 1000. + time, vec2(12.9898, 78.233))) * 43758.5453) - .5) / 255.;   // dither, kills banding in dark haze
    o = vec4(c, 1.);
}
