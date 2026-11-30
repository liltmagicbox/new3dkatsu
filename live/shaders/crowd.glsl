// audience SoA-in-AoS: one struct per fan. CPU only initializes; the compute shader owns it afterwards.
struct Fan  { vec4 pos; vec4 face; vec4 traits; vec4 oshi; vec4 st; vec4 st2; vec4 col; vec4 look; };
// pos.xyz feet, pos.w height | face.xz forward, face.w seed | traits: latency amp enthusiasm stiffness
// oshi.rgb member color | st: fwd angle, fwd vel, side angle, side vel | st2: raise, raise vel, bounce, bounce vel
// col.rgb current penlight color, col.w brightness | look.rgb shirt, look.w two-hand flag
struct Pose { vec4 h0; vec4 t0; vec4 h1; vec4 t1; vec4 col; vec4 body; };   // hands/tips (w: visible), body.x bounce
layout(std430, binding = 6) buffer Fans { Fan fans[]; };
layout(std430, binding = 8) buffer Poses { Pose poses[]; };
