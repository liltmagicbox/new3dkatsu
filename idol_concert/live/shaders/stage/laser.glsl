struct Laser { vec4 a; vec4 b; vec4 col; };   // a.w = 1: draw the hit dot at b
layout(std430, binding = 9) readonly buffer Lasers { Laser lz[]; };
float hg(float c, float g) { float g2 = g * g; return (1. - g2) / (4. * PI * pow(1. + g2 - 2. * g * c, 1.5)); }
