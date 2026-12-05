#include "common/common.glsl"
#include "common/pbr.glsl"
in vec3 v_pos; in vec3 v_nrm; in vec2 v_uv; in vec3 v_lpos; flat in uint v_inst;
layout(binding = 8) uniform sampler2DArray albedo_tex;   // all asset textures in one array (render/textures.py)
layout(location = 0) out vec4 o_col; layout(location = 1) out vec4 o_surf;

// procedural surface detail by material pattern id. keeps "material based" without textures for now.
void pattern(int id, float prm, vec3 p, inout vec3 albedo, inout float rough, inout vec3 n, inout vec3 emis) {
    if (id == 1) {  // stage deck: glossy black panels 1.2m, seams rougher
        vec2 g = abs(fract(p.xz / 1.2 + 0.5) - 0.5) * 1.2; float seam = 1. - smoothstep(0.004, 0.012, min(g.x, g.y));
        rough = mix(rough, 0.7, seam); albedo *= 1. - 0.6 * seam; rough *= 0.85 + 0.3 * vnoise(p.xz * 3.);
    } else if (id == 2) {  // arena floor / concrete: low freq blotches
        float k = vnoise(p.xz * 0.35) * 0.6 + vnoise(p.xz * 2.1) * 0.4; albedo *= 0.75 + 0.5 * k; rough = clamp(rough + 0.15 * (k - .5), 0.3, 1.);
    } else if (id == 4) {  // seats: per row/col variation
        albedo *= 0.85 + 0.3 * hash12(floor(p.xz * vec2(1.8, 1.05)));
    } else if (id == 5) {  // LED strip: dashed bright segments, color from tint
        emis *= 0.6 + 0.4 * step(0.25, fract(p.x * 2. + p.z * 2.));
    }
}

void main() {
    Inst I = inst[v_inst]; Mat m = mats[I.info.x];
    vec3 n = normalize(v_nrm); vec3 v = normalize(cam.xyz - v_pos); if (!gl_FrontFacing) n = -n;
    vec3 albedo = m.base.rgb * I.tint.rgb; float rough = m.pbr.y;
    if (m.tex.x > 0.5) { vec4 t = texture(albedo_tex, vec3(v_uv, m.tex.x - 1.)); if (t.a < m.tex.y) discard; albedo *= t.rgb; } vec3 emis = m.emis.rgb * m.emis.a * I.tint.rgb * I.tint.a;
    pattern(int(m.pbr.z), m.pbr.w, v_pos, albedo, rough, n, emis);
    vec3 c = shade(v_pos, n, v, albedo, m.pbr.x, rough) + emis;
    float dist = length(cam.xyz - v_pos); float T = exp(-haze.x * 0.007 * dist);   // haze extinction (weak) + in-scatter glow
    o_col = vec4(c * T + amb.rgb * haze.z * (1. - T) * 0.2, 1.);
    o_surf = vec4(oct_enc(n), rough, (m.pbr.z == 1. || (rough < 0.4 && m.pbr.x < 0.5)) ? 1. : 0.);   // gloss mask: stage deck & glossy dielectrics
}
