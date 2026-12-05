// GPU linear blend skinning: 4 joint matrices per vertex from the palette SSBO.
// palette already contains placement @ jointWorld @ inverseBind -> output is world space.
#include "common/common.glsl"
layout(location = 0) in vec3 a_pos; layout(location = 1) in vec3 a_nrm; layout(location = 2) in vec2 a_uv;
layout(location = 3) in uvec4 a_j; layout(location = 4) in vec4 a_w; layout(location = 7) in uint a_inst;
layout(std430, binding = 11) readonly buffer Palette { mat4 pal[]; };
#ifndef DEPTH_ONLY
out vec3 v_pos; out vec3 v_nrm; out vec2 v_uv; out vec3 v_lpos; flat out uint v_inst;
#else
uniform mat4 u_vp;
#endif
void main() {
    Inst I = inst[a_inst]; uint b = I.info.y;
    mat4 S = a_w.x * pal[b + a_j.x] + a_w.y * pal[b + a_j.y] + a_w.z * pal[b + a_j.z] + a_w.w * pal[b + a_j.w];
    vec4 wp = S * vec4(a_pos, 1.);
#ifndef DEPTH_ONLY
    v_pos = wp.xyz; v_nrm = mat3(S) * a_nrm; v_uv = a_uv; v_lpos = a_pos; v_inst = a_inst;
    gl_Position = vp * wp;
#else
    gl_Position = u_vp * wp;
#endif
}
