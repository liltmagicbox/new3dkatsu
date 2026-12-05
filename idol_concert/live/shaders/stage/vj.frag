// procedural VJ content for the center screen (and IMAG composite). copyright-free by construction.
#include "common/common.glsl"
in vec2 v_uv; out vec4 o;
layout(binding = 5) uniform sampler2D imag;
uniform int u_mode; uniform float u_time, u_beat, u_energy, u_aspect; uniform vec3 u_pal[5]; uniform int u_npal; uniform vec3 u_frame;
vec3 pal(float x) { int i = int(mod(floor(x), float(u_npal))); int j = int(mod(floor(x) + 1., float(u_npal))); return mix(u_pal[i], u_pal[j], smoothstep(0., 1., fract(x))); }
float star(vec2 p, float r, float k) { float a = atan(p.y, p.x), l = length(p); return l * (1. + k * cos(5. * a)) - r; }   // soft 5-point star-ish
float stars(vec2 uv, float scale, float t) { vec2 g = uv * scale; vec2 i = floor(g), f = fract(g) - .5; float h = hash12(i);
    vec2 off = vec2(hash12(i + 7.), hash12(i + 13.)) - .5; float d = length(f - off * 0.7);
    return step(0.86, h) * smoothstep(0.08, 0., d) * (0.6 + 0.4 * sin(t * (2. + h * 5.) + h * 40.)); }
void main() {
    vec2 uv = v_uv; vec2 p = (uv - .5) * vec2(u_aspect, 1.); float t = u_time, b = u_beat, ph = fract(b), pulse = exp(-ph * 4.) * u_energy;
    vec3 c = vec3(0);
    if (u_mode == 0) {   // stars: deep space + nebula
        float n = vnoise(p * 2.2 + t * 0.03) * 0.6 + vnoise(p * 5. - t * 0.02) * 0.4;
        c = mix(vec3(0.0, 0.004, 0.02), pal(n * 2. + t * 0.05) * 0.18, smoothstep(0.35, 0.9, n));
        c += vec3(1., .95, .9) * (stars(uv * vec2(u_aspect, 1.), 60., t) + stars(uv * vec2(u_aspect, 1.) + 3.1, 25., t * 1.3) * 1.5);
    } else if (u_mode == 1) {   // title: rotating rays + glowing emblem
        float a = atan(p.y, p.x), r = length(p);
        float rays = pow(0.5 + 0.5 * cos(a * 10. + t * 0.6), 6.) * smoothstep(1.2, 0.1, r);
        c = pal(a / PI * 2.5 + t * 0.1) * rays * (0.35 + 0.5 * pulse);
        float s = star(p * 1.4, 0.32 + 0.03 * pulse, 0.35);
        c += mix(vec3(1.), pal(t * 0.2), 0.3) * (smoothstep(0.02, -0.01, s) * 1.6 + exp(-max(s, 0.) * 14.) * (0.6 + pulse));
        c += vec3(1.) * stars(uv * vec2(u_aspect, 1.), 50., t) * 0.8;
    } else if (u_mode == 2) {   // prism: kaleidoscope triangles
        vec2 q = p * (2.5 + 0.3 * sin(t * 0.2)); float a = atan(q.y, q.x) + t * 0.15; float r = length(q);
        a = mod(a, PI / 3.); a = abs(a - PI / 6.); q = vec2(cos(a), sin(a)) * r;
        vec2 tri = fract(q * 3. + vec2(0, t * 0.2)) - .5; float edge = abs(tri.x) + abs(tri.y);
        c = pal(floor(q.x * 3.) + floor(q.y * 3.) * 2. + floor(b / 2.)) * (0.25 + 0.5 * smoothstep(0.45, 0.25, edge) + 0.8 * pulse * step(0.42, edge));
        c *= smoothstep(1.8, 0.4, r);
    } else if (u_mode == 4) {   // tunnel: rings rushing at you, palette per ring, beat flash
        float r = length(p), a = atan(p.y, p.x); float z = 0.35 / max(r, 0.02) + t * (1.5 + 2. * u_energy);
        float ring = smoothstep(0.42, 0.5, abs(fract(z) - 0.5)) + 0.25 * smoothstep(0.47, 0.5, abs(fract(a * 6. / PI + z * 0.3) - 0.5));
        c = pal(floor(z)) * ring * smoothstep(0.02, 0.35, r) * (0.6 + 0.8 * pulse) + pal(t * .3) * exp(-r * 6.) * 0.6;
    } else {   // imag composite: camera feed, member color frame, soft bars
        vec2 iuv = (uv - .5) * 0.94 + .5; c = texture(imag, iuv).rgb;
        vec3 fog = textureLod(imag, vec2(.5), 12.).rgb * 0.6; c = max(c - fog, 0.) * 1.6;   // broadcast look: lift the haze veil, more contrast
        float fr = max(abs(uv.x - .5) * 2., abs(uv.y - .5) * 2.); c = mix(c, u_frame * 0.8, smoothstep(0.955, 0.965, fr));
        c += u_frame * 0.25 * smoothstep(0.85, 1.0, fr) * (0.5 + 0.5 * pulse);
    }
    o = vec4(c, 1.);
}
