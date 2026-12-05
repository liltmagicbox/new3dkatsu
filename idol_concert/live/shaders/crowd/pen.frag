#include "common/common.glsl"
in vec2 v_q; in vec3 v_col; in float v_gain; out vec4 o;
uniform float u_bright = 14.;
void main() {
    float x = v_q.x * 1.6; float prof = exp(-x * x * 3.5);              // soft core across the stick
    float tipfade = smoothstep(0., 0.12, v_q.y) * (0.75 + 0.25 * v_q.y); // brighter toward the tip
    o = vec4(v_col * u_bright * prof * tipfade * v_gain + v_col * prof * 0.6 * v_gain, 0.);
}
