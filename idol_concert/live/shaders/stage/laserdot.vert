// the dot where a beam hits a wall / the ceiling / the deck: small, very bright, a little halo
#include "common/common.glsl"
#include "stage/laser.glsl"
out vec2 v_q; out vec3 v_col;
void main() {
    Laser L = lz[gl_InstanceID]; vec2 c = vec2[](vec2(-1, -1), vec2(1, -1), vec2(1, 1), vec2(-1, -1), vec2(1, 1), vec2(-1, 1))[gl_VertexID];
    vec3 p = L.b.xyz - normalize(L.b.xyz - L.a.xyz) * 0.05; float d = length(p - cam.xyz); float px = 2. * d / (proj[1][1] * res.y);
    float R = max(0.07, 2.0 * px); vec3 X = normalize(cross(vec3(0, 1, 0.01), p - cam.xyz)), Y = normalize(cross(p - cam.xyz, X));
    v_q = c; v_col = L.col.rgb * 2.5 * (0.07 / R) * (0.07 / R) * L.a.w;
    gl_Position = vp * vec4(p + (X * c.x + Y * c.y) * R, 1.);
}
