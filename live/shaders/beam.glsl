struct Beam { mat4 M; vec4 apex; vec4 dir; vec4 col; vec4 cone; };   // apex.w length, dir.w unused, col.rgb intensity, col.w lens radius, cone: cos_out cos_in noise_seed 0
layout(std430, binding = 5) readonly buffer Beams { Beam beams[]; };
