"seat cameras (fixed, audience view) + free fly debug camera."
import numpy as np
from live.core.mathx import look_at, perspective, norm, f32

class Camera:
    def __init__(s, eye=(0, 1.7, 30), target=(0, 4, 0), fov=45.0):
        s.fov, s.near = fov, 0.1; s.look(eye, target)
        s.sway = 0.0   # head sway amount (m). 0 = tripod.
    def look(s, eye, target, fov=None):
        s.eye = np.array(eye, f32); d = norm(np.array(target, f32) - s.eye)
        s.yaw, s.pitch = np.arctan2(d[0], -d[2]), np.arcsin(np.clip(d[1], -1, 1))
        if fov: s.fov = fov
    def forward(s): return np.array([np.sin(s.yaw) * np.cos(s.pitch), np.sin(s.pitch), -np.cos(s.yaw) * np.cos(s.pitch)], f32)
    def fly(s, dt, held, dxdy, speed=6.0):
        s.yaw += dxdy[0] * 0.003; s.pitch = np.clip(s.pitch - dxdy[1] * 0.003, -1.5, 1.5)
        f = s.forward(); r = norm(np.cross(f, [0, 1, 0])); sp = speed * (4 if 'LEFT_SHIFT' in held else 1) * dt
        for k, v in (('W', f), ('S', -f), ('D', r), ('A', -r), ('E', np.array([0, 1, 0], f32)), ('Q', np.array([0, -1, 0], f32))):
            if k in held: s.eye = s.eye + v * sp
    def matrices(s, aspect, t=0.0):
        eye = s.eye + s.sway * np.array([np.sin(t * 0.7) * 0.6 + np.sin(t * 1.9) * 0.2, np.sin(t * 1.3) * 0.3, 0], f32)
        return look_at(eye, eye + s.forward()), perspective(s.fov, aspect, s.near), eye
