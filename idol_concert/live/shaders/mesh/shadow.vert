// depth-only pass from a spot light (same instance layout as mesh.vert)
#include "common/common.glsl"
layout(location = 0) in vec3 a_pos; layout(location = 7) in uint a_inst;
uniform mat4 u_vp;
void main() { gl_Position = u_vp * (inst[a_inst].M * vec4(a_pos, 1.)); }
