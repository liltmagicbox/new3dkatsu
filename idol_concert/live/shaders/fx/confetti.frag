#include "common/common.glsl"
#include "common/pbr.glsl"
#include "fx/particles.glsl"
in vec3 v_pos; in vec3 v_nrm; flat in uint v_id; layout(location = 0) out vec4 o; layout(location = 1) out vec4 o_surf;
uniform float u_metal, u_rough;
void main() {
    Part P = parts[v_id]; vec3 v = normalize(cam.xyz - v_pos); vec3 n = normalize(v_nrm); if (dot(n, v) < 0.) n = -n;
    vec3 c = shade(v_pos, n, v, P.info.rgb, u_metal, u_rough);
    c += P.info.rgb * amb.rgb * 2.5 * u_metal;   // metallic tape mirrors the bright room (cheap env)
    float dist = length(cam.xyz - v_pos); float T = exp(-haze.x * 0.007 * dist);
    o = vec4(c * T + amb.rgb * haze.z * (1. - T) * 0.2, 1.);
    o_surf = vec4(0);
}
