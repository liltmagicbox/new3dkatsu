// hot core + soft halo; haze is never uniform -> drifting 3D noise along the beam makes it sparkle
#include "common/common.glsl"
in vec2 v_q; in vec3 v_col; in vec3 v_p; out vec4 o;
float vnoise3(vec3 p) { vec3 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
    return mix(mix(mix(hash13(i), hash13(i + vec3(1, 0, 0)), f.x), mix(hash13(i + vec3(0, 1, 0)), hash13(i + vec3(1, 1, 0)), f.x), f.y),
               mix(mix(hash13(i + vec3(0, 0, 1)), hash13(i + vec3(1, 0, 1)), f.x), mix(hash13(i + vec3(0, 1, 1)), hash13(i + vec3(1, 1, 1)), f.x), f.y), f.z); }
void main() {
    float x = v_q.x * 1.5; float prof = exp(-x * x * 6.) * 1.4 + exp(-x * x * 1.2) * 0.25;
    float n = vnoise3(v_p * 0.5 + vec3(cam.w * 0.2, -cam.w * 0.07, 0.)) * 1.2 + 0.4;
    o = vec4(v_col * prof * n * smoothstep(0., 0.01, v_q.y), 0.);
}
