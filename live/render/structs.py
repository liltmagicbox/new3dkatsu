"numpy dtypes == GLSL structs in shaders/common.glsl. keep both in sync (binding numbers too)."
import numpy as np
f4, u4 = '<f4', '<u4'
FRAME = np.dtype([('view', f4, (4, 4)), ('proj', f4, (4, 4)), ('vp', f4, (4, 4)), ('ivp', f4, (4, 4)),
                  ('cam', f4, 4), ('beat', f4, 4), ('res', f4, 4), ('haze', f4, 4), ('misc', f4, 4), ('amb', f4, 4),
                  ('spill_pos', f4, (4, 4)), ('spill_col', f4, (4, 4))])   # std140: all vec4/mat4 -> no padding surprises
INST = np.dtype([('M', f4, (4, 4)), ('tint', f4, 4), ('info', u4, 4)])   # 96 B
MAT = np.dtype([('base', f4, 4), ('emis', f4, 4), ('pbr', f4, 4), ('tex', f4, 4)])   # 64 B, tex: layer+1, alpha cutoff
LIGHT = np.dtype([('pos', f4, 4), ('dir', f4, 4), ('col', f4, 4), ('cone', f4, 4)])  # 64 B
B_FRAME, B_INST, B_MAT, B_LIGHT = 0, 1, 2, 3   # binding points
