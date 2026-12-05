// laser = collimated beam: no 1/d^2 along its length, visible only through haze scattering.
// physically mm thin -> drawn as a ribbon with a >=1.2 px floor and energy compensation (like penlights).
#include "common/common.glsl"
#include "stage/laser.glsl"
out vec2 v_q; out vec3 v_col; out vec3 v_p;
void main() {
    Laser L = lz[gl_InstanceID]; vec2 c = vec2[](vec2(-1, 0), vec2(1, 0), vec2(1, 1), vec2(-1, 0), vec2(1, 1), vec2(-1, 1))[gl_VertexID];
    vec3 A = L.a.xyz, B = L.b.xyz, p = mix(A, B, c.y); vec3 Y = normalize(B - A);
    float d = length(p - cam.xyz); float px = 2. * d / (proj[1][1] * res.y);
    float w = 0.005, W = max(w, 1.2 * px);
    vec3 X = normalize(cross(Y, cam.xyz - p));
    v_q = c; v_p = p; v_col = L.col.rgb * (w / W) * hg(dot(Y, normalize(cam.xyz - p)), 0.75) * haze.x * 40.;
    gl_Position = vp * vec4(p + X * c.x * W * 1.5, 1.);
}
