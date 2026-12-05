// volumetric beam through haze. drawn as back faces of a cone (works with the camera inside the beam too).
// in-scatter = sigma * I / d^2 * edge(cone) * phase(HG) * haze_noise, integrated along the view ray inside the cone,
// clipped by the scene depth (so beams stop at the floor / performers / audience heads).
#include "common/common.glsl"
#include "stage/beam.glsl"
in vec3 v_pos; flat in uint v_id; out vec4 o;
layout(binding = 7) uniform sampler2D depth_tex;
uniform int steps = 20;
float hg(float c, float g) { float g2 = g * g; return (1. - g2) / (4. * PI * pow(1. + g2 - 2. * g * c, 1.5)); }
float vnoise3(vec3 p) { vec3 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
    return mix(mix(mix(hash13(i), hash13(i + vec3(1, 0, 0)), f.x), mix(hash13(i + vec3(0, 1, 0)), hash13(i + vec3(1, 1, 0)), f.x), f.y),
               mix(mix(hash13(i + vec3(0, 0, 1)), hash13(i + vec3(1, 0, 1)), f.x), mix(hash13(i + vec3(0, 1, 1)), hash13(i + vec3(1, 1, 1)), f.x), f.y), f.z); }
void main() {
    Beam b = beams[v_id]; vec3 A = b.apex.xyz, D = b.dir.xyz; float len = b.apex.w;
    vec3 ro = cam.xyz; vec3 rd = normalize(v_pos - ro); float t_exit = length(v_pos - ro);
    vec3 fwd = -vec3(view[0][2], view[1][2], view[2][2]);
    float d = texelFetch(depth_tex, ivec2(gl_FragCoord.xy), 0).r;
    float t_scene = d <= 0. ? 1e9 : lin_depth(d) / max(dot(rd, fwd), 1e-4);
    // entry: ray vs infinite cone (cos^2 of a slightly wider angle than the visible edge)
    float c2 = b.cone.x * b.cone.x; vec3 co = ro - A; float rdD = dot(rd, D), coD = dot(co, D);
    float qa = rdD * rdD - c2, qb = 2. * (rdD * coD - c2 * dot(rd, co)), qc = coD * coD - c2 * dot(co, co);
    float t0 = 0.; float disc = qb * qb - 4. * qa * qc;
    bool inside = qc > 0. && coD > 0.;
    if (!inside && disc > 0. && abs(qa) > 1e-6) {
        float sq = sqrt(disc), r1 = (-qb - sq) / (2. * qa), r2 = (-qb + sq) / (2. * qa);
        float lo = min(r1, r2), hi = max(r1, r2);
        if (lo > 0. && dot(co + rd * lo, D) > 0.) t0 = lo; else if (hi > 0. && hi < t_exit && dot(co + rd * hi, D) > 0.) t0 = hi;
    }
    float t1 = min(t_exit, t_scene); if (t1 <= t0) discard;
    float dt = (t1 - t0) / float(steps); float j = hash12(gl_FragCoord.xy + fract(cam.w * 7.3) * 97.);
    float acc = 0.; float r2 = b.col.w * b.col.w;
    for (int i = 0; i < steps; i++) {
        vec3 p = ro + rd * (t0 + (float(i) + j) * dt); vec3 lp = p - A; float ax = dot(lp, D);
        if (ax <= 0. || ax > len) continue;
        float dl2 = dot(lp, lp); float ca = ax * inversesqrt(dl2);
        float edge = smoothstep(b.cone.x, b.cone.y, ca);
        float n = vnoise3(p * 0.45 + vec3(cam.w * 0.15, -cam.w * 0.05, b.cone.z)) * 1.3 + 0.35;   // drifting haze
        float ph = hg(dot(lp * inversesqrt(dl2), -rd), haze.y);
        acc += edge * n * ph / (dl2 + r2) * (1. - smoothstep(len * 0.7, len, ax));
    }
    o = vec4(b.col.rgb * acc * dt * haze.x * 0.06, 0.);
}
