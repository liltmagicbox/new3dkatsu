// pyro sparks: velocity-stretched streaks, additive, cool from white to orange
#include "common/common.glsl"
#include "fx/particles.glsl"
uniform int u_base;
out vec2 v_q; out vec3 v_col;
void main() {
    Part P = parts[u_base + gl_InstanceID]; vec2 c = vec2[](vec2(-1, 0), vec2(1, 0), vec2(1, 1), vec2(-1, 0), vec2(1, 1), vec2(-1, 1))[gl_VertexID];
    vec3 v = P.vel.xyz; vec3 A = P.pos.xyz - v * 0.035, B = P.pos.xyz; vec3 p = mix(A, B, c.y);
    float d = length(p - cam.xyz); float px = 2. * d / (proj[1][1] * res.y); float W = max(0.01, 1.2 * px);
    vec3 X = normalize(cross(normalize(v + vec3(0, 1e-4, 0)), cam.xyz - p));
    float life = clamp(P.pos.w / 1.4, 0., 1.);
    v_col = mix(vec3(1.0, 0.35, 0.05), vec3(1.0, 0.85, 0.55), life) * 30. * life * (0.01 / W); v_q = c;
    gl_Position = P.pos.w <= 0. ? vec4(0, 0, -2, 1) : vp * vec4(p + X * c.x * W, 1.);
}
