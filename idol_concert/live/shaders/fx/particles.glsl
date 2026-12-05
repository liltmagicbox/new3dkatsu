struct Part { vec4 pos; vec4 vel; vec4 rot; vec4 info; };   // pos.w life left, vel.w type (0 tape 1 confetti 2 spark), rot: euler + flutter phase, info: rgb + seed
layout(std430, binding = 10) buffer Parts { Part parts[]; };
