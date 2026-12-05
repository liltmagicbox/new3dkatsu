#include "common/common.glsl"
layout(location = 0) in vec3 a_pos; layout(location = 1) in vec3 a_nrm; layout(location = 2) in vec2 a_uv;
layout(location = 7) in uint a_inst;   // global instance id = baseInstance + gl_InstanceID (divisor trick)
out vec3 v_pos; out vec3 v_nrm; out vec2 v_uv; out vec3 v_lpos; flat out uint v_inst;
void main() {
    Inst I = inst[a_inst]; vec4 wp = I.M * vec4(a_pos, 1.);
    // normal matrix for M = T*R*S without inverse(): R*S^-1 == mat3(M) * (1/s^2)
    vec3 s2 = vec3(dot(I.M[0].xyz, I.M[0].xyz), dot(I.M[1].xyz, I.M[1].xyz), dot(I.M[2].xyz, I.M[2].xyz));
    v_nrm = mat3(I.M) * (a_nrm / s2); v_pos = wp.xyz; v_uv = a_uv; v_lpos = a_pos * sqrt(s2); v_inst = a_inst;
    gl_Position = vp * wp;
}
