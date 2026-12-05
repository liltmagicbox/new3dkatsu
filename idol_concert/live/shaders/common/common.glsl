// shared declarations. binding numbers here == live/render/structs.py
#define PI 3.14159265
layout(std140, binding = 0) uniform Frame {
    mat4 view, proj, vp, ivp;
    vec4 cam;      // xyz eye, w time(s)
    vec4 beat;     // x beat (float), y bar, z phase in beat [0,1), w energy [0,1]
    vec4 res;      // w h 1/w 1/h
    vec4 haze;     // x density, y anisotropy g, z ambient, w exposure
    vec4 misc;     // x near, y light count, z screen spill, w frame index
    vec4 amb;      // rgb ambient haze color (from all lights), w unused
    vec4 spill_pos[4];
    vec4 spill_col[4];
};
struct Inst { mat4 M; vec4 tint; uvec4 info; };          // info.x material
struct Mat { vec4 base; vec4 emis; vec4 pbr; vec4 tex; };   // pbr: metallic roughness pattern param | tex: layer+1, alpha cutoff
struct Light { vec4 pos; vec4 dir; vec4 col; vec4 cone; }; // pos.w range, dir.w type(0 point 1 spot), col.w beam mult, cone: cos_out cos_in radius gobo
layout(std430, binding = 1) readonly buffer Insts { Inst inst[]; };
layout(std430, binding = 2) readonly buffer Mats { Mat mats[]; };
layout(std430, binding = 3) readonly buffer Lights { Light lights[]; };

float hash11(float p) { p = fract(p * .1031); p *= p + 33.33; p *= p + p; return fract(p); }
float hash12(vec2 p) { vec3 p3 = fract(vec3(p.xyx) * .1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
float hash13(vec3 p3) { p3 = fract(p3 * .1031); p3 += dot(p3, p3.zyx + 31.32); return fract((p3.x + p3.y) * p3.z); }
float vnoise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
    return mix(mix(hash12(i), hash12(i + vec2(1, 0)), f.x), mix(hash12(i + vec2(0, 1)), hash12(i + vec2(1, 1)), f.x), f.y); }
float lin_depth(float d) { return misc.x / max(d, 1e-7); }   // reverse-Z infinite: view distance along -z
vec3 world_from_depth(vec2 uv, float d) { vec4 p = ivp * vec4(uv * 2. - 1., d, 1.); return p.xyz / p.w; }
// octahedral normal encoding for the surface buffer (normal in 2 channels)
vec2 oct_enc(vec3 n) { n /= abs(n.x) + abs(n.y) + abs(n.z); vec2 p = n.z >= 0. ? n.xy : (1. - abs(n.yx)) * sign(n.xy); return p * .5 + .5; }
vec3 oct_dec(vec2 e) { e = e * 2. - 1.; vec3 n = vec3(e, 1. - abs(e.x) - abs(e.y)); if (n.z < 0.) n.xy = (1. - abs(n.yx)) * sign(n.xy); return normalize(n); }
