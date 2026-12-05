#include "common/common.glsl"
#include "common/pbr.glsl"
#include "crowd/crowd.glsl"
in vec3 v_pos; in vec3 v_nrm; in vec3 v_loc; flat in uint v_fan; layout(location = 0) out vec4 o; layout(location = 1) out vec4 o_surf;
void main() {
    Fan f = fans[v_fan]; Pose P = poses[v_fan];
    vec3 n = normalize(v_nrm), v = normalize(cam.xyz - v_pos);
    float h = v_loc.y; bool arm = h < -0.5; vec3 skin = vec3(0.36, 0.25, 0.2) * (0.8 + 0.4 * fract(f.face.w * 31.));
    vec3 hair = vec3(0.035, 0.025, 0.02) * (1. + 2. * step(0.9, fract(f.face.w * 17.)));   // a few dyed
    vec3 albedo = arm ? mix(skin * 0.7, f.look.rgb, step(0.8, fract(f.face.w * 5.3))) : h > 0.82 ? ((h > 0.9 || v_loc.z > -0.03) ? hair : skin) : f.look.rgb;
    vec3 c = shade(v_pos, n, v, albedo, 0., 0.75) * 0.6;
    // backlit silhouette: stage light wraps around the edges (the classic concert-crowd photo look)
    float rim = pow(1. - max(dot(n, v), 0.), 3.) * max(-normalize(v_pos - vec3(0, 6, -6)).z, 0.); c += rim * amb.rgb * 3.5;
    // own penlight glow on face / upper body (cheap local light)
    vec3 hd = P.h0.xyz - v_pos; c += albedo * P.col.rgb * 0.012 * max(dot(n, normalize(hd)), 0.) / (dot(hd, hd) + 0.02) * (arm ? 1. : smoothstep(0.45, 0.8, h));
    float dist = length(cam.xyz - v_pos); float T = exp(-haze.x * 0.007 * dist);
    o = vec4(c * T + amb.rgb * haze.z * (1. - T) * 0.2, 1.);
    o_surf = vec4(0);
}
