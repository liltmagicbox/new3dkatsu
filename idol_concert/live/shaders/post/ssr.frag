// screen-space reflections for glossy surfaces (stage deck). world-space march, depth compare, binary refine.
// audience looks at the deck at grazing angles -> Fresnel makes even 4% black glass a strong mirror.
#include "common/common.glsl"
in vec2 v_uv; out vec4 o;
layout(binding = 0) uniform sampler2D hdr; layout(binding = 2) uniform sampler2D surf; layout(binding = 7) uniform sampler2D depth_tex;
uniform float u_strength = 1.0;
vec3 proj_uv(vec3 w) { vec4 c = vp * vec4(w, 1.); return vec3(c.xy / c.w * .5 + .5, c.z / c.w); }
void main() {
    vec4 S = texture(surf, v_uv); if (S.a < 0.5) { o = vec4(0); return; }
    float d = texture(depth_tex, v_uv).r; if (d <= 0.) { o = vec4(0); return; }
    vec3 P = world_from_depth(v_uv, d), N = oct_dec(S.xy), V = normalize(P - cam.xyz), R = reflect(V, N);
    float rough = S.b; float cosv = max(dot(-V, N), 0.); float F = 0.04 + 0.96 * pow(1. - cosv, 5.);
    float j = hash12(gl_FragCoord.xy + fract(cam.w) * 31.);
    float t = 0.05 + 0.08 * j, step = 0.12; vec3 hitc = vec3(0); float hit = 0.;
    vec3 prev = P;
    for (int i = 0; i < 56; i++) {
        vec3 q = P + R * t; vec3 s = proj_uv(q);
        if (s.x < 0. || s.x > 1. || s.y < 0. || s.y > 1. || s.z <= 0.) break;
        float sd = texture(depth_tex, s.xy).r; float zs = lin_depth(sd), zq = lin_depth(s.z);
        if (zq > zs && zq - zs < 0.35 + 0.04 * t) {   // went behind a surface, thin enough to be that surface
            float a = t - step, b = t;
            for (int k = 0; k < 5; k++) { float m = (a + b) * .5; vec3 sm = proj_uv(P + R * m); if (lin_depth(sm.z) > lin_depth(texture(depth_tex, sm.xy).r)) b = m; else a = m; }
            vec3 sh = proj_uv(P + R * b); vec2 e = smoothstep(0., 0.08, sh.xy) * smoothstep(1., 0.92, sh.xy);
            hitc = textureLod(hdr, sh.xy, 0.).rgb; hit = e.x * e.y * (1. - smoothstep(25., 45., b)); break;
        }
        step *= 1.12; t += step;
    }
    float gloss = (1. - smoothstep(0.15, 0.6, rough));
    o = vec4(min(hitc, vec3(40.)) * F * hit * gloss * u_strength, 1.);
}
