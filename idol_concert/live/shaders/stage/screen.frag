// LED wall. content texture -> display range -> diode grid. the grid is only drawn while a cell is bigger than ~2 px,
// otherwise it's averaged out (no moire from far seats). the black surface still reflects stage lights (PBR).
#include "common/common.glsl"
#include "common/pbr.glsl"
in vec3 v_pos; in vec3 v_nrm; in vec2 v_uv; in vec3 v_lpos; flat in uint v_inst;
layout(location = 0) out vec4 o; layout(location = 1) out vec4 o_surf;
uniform float u_nits = 3.0;
void main() {
    Inst I = inst[v_inst]; int src = int(I.info.y); vec2 grid = I.tint.xy; float crop = I.tint.z;
    vec2 uv = vec2(0.5 + (v_uv.x - 0.5) * crop, v_uv.y);
    vec2 g = uv * grid; float fw = max(length(dFdx(g)), length(dFdy(g)));
    float close = 1. - smoothstep(0.25, 0.6, fw);                       // 1 when a cell spans > ~2 px
    vec2 uvc = mix(uv, (floor(g) + 0.5) / grid, close);                  // pixelated up close
    vec3 c = src == 0 ? texture(spill_tex0, uvc).rgb : texture(spill_tex1, uvc).rgb;
    c = c / (1. + 0.6 * c);                                              // content HDR -> panel range
    vec2 f = fract(g) - 0.5; float diode = smoothstep(0.48, 0.30, length(f * vec2(1., 1.15)));
    float mask = mix(1., diode * 1.9, close);
    vec3 n = normalize(v_nrm); vec3 v = normalize(cam.xyz - v_pos);
    vec3 surf = shade(v_pos, n, v, vec3(0.012), 0., 0.35);
    float dist = length(cam.xyz - v_pos); float T = exp(-haze.x * 0.007 * dist);
    o = vec4((c * mask * u_nits * I.tint.w + surf) * T + amb.rgb * haze.z * (1. - T) * 0.2, 1.);
    o_surf = vec4(0);
}
