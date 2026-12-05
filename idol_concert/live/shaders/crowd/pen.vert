// penlight = camera-facing ribbon from hand to tip. never thinner than ~1.3 px: far lights widen and dim
// (same total light) instead of flickering in and out of pixels. this is what keeps the 'sea' stable at distance.
#include "common/common.glsl"
#include "crowd/crowd.glsl"
out vec2 v_q; out vec3 v_col; out float v_gain;
void main() {
    uint id = uint(gl_InstanceID); uint fi = id / 2u; bool second = (id & 1u) == 1u; Pose P = poses[fi];
    vec4 h = second ? P.h1 : P.h0; vec3 t = (second ? P.t1 : P.t0).xyz;
    vec2 c = vec2[](vec2(-1, 0), vec2(1, 0), vec2(1, 1), vec2(-1, 0), vec2(1, 1), vec2(-1, 1))[gl_VertexID];
    vec3 ax = t - h.xyz; vec3 mid = (h.xyz + t) * 0.5; float d = length(mid - cam.xyz);
    float px = 2. * d / (proj[1][1] * res.y);           // world size of one pixel at that distance
    float w = 0.018, wmin = 1.3 * px; float W = max(w, wmin); float L = length(ax); float Lm = max(L, 2.0 * px);
    v_gain = (w / W) * (L / Lm);
    vec3 Y = ax / max(L, 1e-5); vec3 X = normalize(cross(Y, cam.xyz - mid));
    vec3 p = h.xyz - Y * (Lm - L) * 0.5 + Y * (c.y * Lm) + X * (c.x * W * 1.6);
    v_q = c; v_col = P.col.rgb;
    gl_Position = h.w < 0.5 ? vec4(0, 0, -2, 1) : vp * vec4(p, 1.);
}
