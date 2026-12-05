// flames (type 3) and CO2 (type 4): soft camera-facing sprites that grow with age
#include "common/common.glsl"
#include "fx/particles.glsl"
uniform int u_base;
out vec2 v_q; out vec3 v_col;
void main() {
    Part P = parts[u_base + gl_InstanceID]; vec2 c = vec2[](vec2(-1, -1), vec2(1, -1), vec2(1, 1), vec2(-1, -1), vec2(1, 1), vec2(-1, 1))[gl_VertexID];
    float age = P.rot.w, life = max(P.pos.w, 0.), type = P.vel.w, seed = P.info.w;
    vec3 to = normalize(cam.xyz - P.pos.xyz), X = normalize(cross(vec3(0, 1, 0), to)), Y = cross(to, X);
    float rr, a = seed * 6.28 + age * 2.; vec2 cr = mat2(cos(a), -sin(a), sin(a), cos(a)) * c;
    if (type < 3.5) {   // fire: white-yellow core -> orange -> deep red, fades out
        float k = clamp(age / 0.9, 0., 1.); rr = 0.22 + age * 1.3;
        v_col = mix(mix(vec3(1., .85, .45), vec3(1., .42, .08), smoothstep(0., .35, k)), vec3(.55, .07, .02), smoothstep(.35, .9, k)) * 4.5 * (1. - k) * (1. - k);
    } else {            // CO2: white fog lit by the room
        float k = clamp(age / 2.6, 0., 1.); rr = 0.3 + age * 1.6;
        v_col = (amb.rgb * 1.2 + vec3(0.03)) * 0.09 * (1. - k) * smoothstep(0., .15, age);
    }
    v_q = c; gl_Position = life <= 0. ? vec4(0, 0, -2, 1) : vp * vec4(P.pos.xyz + (X * cr.x + Y * cr.y) * rr, 1.);
}
