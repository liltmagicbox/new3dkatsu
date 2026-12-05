// Cook-Torrance GGX. https://google.github.io/filament/Filament.html (same formulas)
float D_GGX(float NoH, float a) { float a2 = a * a; float f = (NoH * a2 - NoH) * NoH + 1.; return a2 / (PI * f * f); }
float V_Smith(float NoV, float NoL, float a) { float a2 = a * a;
    return 0.5 / (NoL * sqrt(NoV * NoV * (1. - a2) + a2) + NoV * sqrt(NoL * NoL * (1. - a2) + a2) + 1e-5); }
vec3 F_Schlick(float VoH, vec3 f0) { return f0 + (1. - f0) * pow(1. - VoH, 5.); }

// spot shadows: lights with cone.w = layer+1 sample a reverse-Z depth array (compare GEQUAL = 'not behind the occluder')
layout(std140, binding = 1) uniform Shadows { mat4 shadow_vp[4]; vec4 shadow_texel; };
layout(binding = 4) uniform sampler2DArrayShadow shadow_map;
float shadow(int k, vec3 p, vec3 n) {
    vec4 c = shadow_vp[k] * vec4(p + n * 0.04, 1.); if (c.w <= 0.) return 1.;
    vec3 q = c.xyz / c.w; vec2 uv = q.xy * .5 + .5; if (any(lessThan(uv, vec2(0))) || any(greaterThan(uv, vec2(1)))) return 1.;
    float t = shadow_texel.x, r = 0.;
    for (int i = 0; i < 4; i++) { vec2 o = (vec2(i & 1, i >> 1) - .5) * 1.5 * t; r += texture(shadow_map, vec4(uv + o, float(k), q.z * 1.0005)); }
    return r * .25;
}

// radiance arriving at p from light i (already includes falloff + cone), returns L dir in l
vec3 light_in(int i, vec3 p, out vec3 l) {
    Light L = lights[i]; vec3 d = L.pos.xyz - p; float d2 = dot(d, d); l = d * inversesqrt(d2);
    float win = clamp(1. - pow(d2 / (L.pos.w * L.pos.w), 2.), 0., 1.);
    float att = win * win / (d2 + L.cone.z * L.cone.z);
    if (L.dir.w > 0.5) att *= smoothstep(L.cone.x, L.cone.y, dot(-l, L.dir.xyz));
    return L.col.rgb * att;
}
vec3 light_in(int i, vec3 p, vec3 n, out vec3 l) {
    vec3 E = light_in(i, p, l); float k = lights[i].cone.w;
    return (k > 0.5 && dot(E, E) > 1e-10) ? E * shadow(int(k) - 1, p, n) : E;
}

// LED screen content (mipmapped HDR). lowest mip = average color -> cheap area-light spill. bound by screen.py
layout(binding = 5) uniform sampler2D spill_tex1;   // IMAG (side screens)
layout(binding = 6) uniform sampler2D spill_tex0;   // center screen (VJ / IMAG composite)
vec3 shade(vec3 p, vec3 n, vec3 v, vec3 albedo, float metal, float rough) {
    float a = max(rough * rough, 0.002); vec3 f0 = mix(vec3(0.04), albedo, metal); float NoV = max(dot(n, v), 1e-4);
    vec3 acc = vec3(0); int N = int(misc.y);
    for (int i = 0; i < N; i++) {
        vec3 l; vec3 E = light_in(i, p, n, l); float NoL = dot(n, l); if (NoL <= 0. || dot(E, E) < 1e-10) continue;
        vec3 h = normalize(l + v); float NoH = max(dot(n, h), 0.), VoH = max(dot(v, h), 0.);
        vec3 F = F_Schlick(VoH, f0); vec3 spec = D_GGX(NoH, a) * V_Smith(NoV, NoL, a) * F;
        vec3 diff = (1. - F) * (1. - metal) * albedo / PI;
        acc += (diff + spec) * E * NoL;
    }
    // haze-scattered light lifts everything a little (hemispherical-ish)
    acc += albedo * (1. - metal) * amb.rgb * haze.z * (0.6 + 0.4 * n.y);
    // LED screen spill: a few fat point lights carrying the screen's mean color
    vec3 sc0 = textureLod(spill_tex0, vec2(.5), 12.).rgb, sc1 = textureLod(spill_tex1, vec2(.5), 12.).rgb;
    for (int k = 0; k < 4; k++) { vec3 d = spill_pos[k].xyz - p; float d2 = dot(d, d); vec3 l = d * inversesqrt(d2);
        vec3 E = spill_col[k].rgb * (spill_col[k].w < 0.5 ? sc0 : sc1) * max(dot(n, l), 0.) / (d2 + spill_pos[k].w);
        acc += albedo * (1. - metal) / PI * E; }
    return acc;
}
