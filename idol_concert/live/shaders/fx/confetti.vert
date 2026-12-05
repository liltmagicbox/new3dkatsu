// tapes: 8-segment twisted strip (triangle strip); confetti: single quad. both two-sided, PBR lit.
#include "common/common.glsl"
#include "fx/particles.glsl"
uniform int u_base, u_segs; uniform float u_len, u_wid;
out vec3 v_pos; out vec3 v_nrm; flat out uint v_id;
mat3 rotm(vec3 e) { float cx = cos(e.x), sx = sin(e.x), cy = cos(e.y), sy = sin(e.y), cz = cos(e.z), sz = sin(e.z);
    return mat3(cz, sz, 0, -sz, cz, 0, 0, 0, 1) * mat3(1, 0, 0, 0, cx, sx, 0, -sx, cx) * mat3(cy, 0, -sy, 0, 1, 0, sy, 0, cy); }
void main() {
    uint id = uint(u_base + gl_InstanceID); Part P = parts[id];
    int seg = gl_VertexID / 2; float side = float(gl_VertexID % 2) - 0.5; float t = float(seg) / float(u_segs) - 0.5;
    float seed = P.info.w; float tw = (u_segs > 1 ? t * 6.0 * (0.5 + fract(seed * 3.)) : 0.) + P.rot.x;   // twist along the tape (flat confetti)
    vec3 lp = vec3(side * u_wid * cos(tw), t * u_len, side * u_wid * sin(tw) + 0.12 * u_len * sin(t * 3. + cam.w * 2. + seed * 9.) * float(u_segs > 1));
    vec3 ln = normalize(vec3(-sin(tw), 0., cos(tw)));
    mat3 R = rotm(P.rot.xyz * vec3(1., 1., 1.)); vec3 wp = P.pos.xyz + R * lp;
    v_pos = wp; v_nrm = R * ln; v_id = id;
    gl_Position = P.pos.w <= 0. ? vec4(0, 0, -2, 1) : vp * vec4(wp, 1.);
}
