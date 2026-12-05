#include "common/common.glsl"
#include "stage/beam.glsl"
layout(location = 0) in vec3 a_pos; layout(location = 7) in uint a_inst;
out vec3 v_pos; flat out uint v_id;
void main() { Beam b = beams[a_inst]; vec4 wp = b.M * vec4(a_pos, 1.); v_pos = wp.xyz; v_id = a_inst; gl_Position = vp * wp; }
