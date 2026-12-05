// bodies (u_part 0) and arms (u_part 1) straight from the Fan/Pose SSBOs. no CPU transforms.
#include "common/common.glsl"
#include "crowd/crowd.glsl"
layout(location = 0) in vec3 a_pos; layout(location = 1) in vec3 a_nrm; layout(location = 7) in uint a_inst;
uniform int u_part;
out vec3 v_pos; out vec3 v_nrm; out vec3 v_loc; flat out uint v_fan;
void main() {
    uint fi = u_part == 0 ? a_inst : a_inst / 2u; Fan f = fans[fi]; Pose P = poses[fi];
    vec3 fw = normalize(vec3(f.face.x, 0, f.face.z)), up = vec3(0, 1, 0), rt = normalize(cross(fw, up));
    vec3 wp, n;
    if (u_part == 0) {   // body mesh is 1.0 tall, local -z = forward (face)
        mat3 R = mat3(rt, up, -fw); wp = f.pos.xyz + vec3(0, P.body.x, 0) + R * (a_pos * vec3(1., f.pos.w, 1.)); n = R * a_nrm; v_loc = a_pos;
    } else {             // arm: capsule from shoulder to hand
        bool second = (a_inst & 1u) == 1u; vec4 hand = second ? P.h1 : P.h0;
        vec3 sh = f.pos.xyz + vec3(0, P.body.x, 0) + up * (f.pos.w * 0.82) + rt * (second ? -0.19 : 0.19);
        vec3 ax = hand.xyz - sh; float L = length(ax); vec3 Y = ax / max(L, 1e-4); vec3 X = normalize(cross(Y, abs(Y.y) < .9 ? up : rt)); vec3 Z = cross(X, Y);
        vec3 lp = a_pos * vec3(0.042, L, 0.042);   // unit cylinder y in [0,1]
        wp = sh + X * lp.x + Y * lp.y + Z * lp.z; n = X * a_nrm.x + Y * a_nrm.y + Z * a_nrm.z; v_loc = vec3(0, -1, 0);
        if (hand.w < 0.5) wp = vec3(0, -100, 0);
    }
    v_pos = wp; v_nrm = n; v_fan = fi; gl_Position = vp * vec4(wp, 1.);
}
