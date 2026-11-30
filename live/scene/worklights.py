"M1 test: a few static spots so the venue is visible. replaced by fixtures.py (moving heads) in M2."
import numpy as np
from live.render.structs import LIGHT
from live.mathx import norm

class WorkLights:
    def __init__(s, show):
        P = np.array([[-10, 12, 20], [10, 12, 20], [0, 14, -6], [-12, 13, -1], [12, 13, -1], [0, 12, 30]], np.float32)
        T = np.array([[-3, 1.5, -4], [3, 1.5, -4], [0, 1.5, -2], [-6, 1.5, -6], [6, 1.5, -6], [0, 1.5, 32]], np.float32)
        C = np.array([[1, .9, .8], [1, .9, .8], [1, .3, .6], [.3, .5, 1], [.3, .5, 1], [1, 1, 1]], np.float32) * 3000
        s.L = np.zeros(len(P), LIGHT); s.L['pos'][:, :3] = P; s.L['pos'][:, 3] = 80; s.L['dir'][:, :3] = norm(T - P); s.L['dir'][:, 3] = 1
        s.L['col'][:, :3] = C; s.L['col'][:, 3] = 1; s.L['cone'] = np.array([np.cos(0.25), np.cos(0.18), 0.2, 0], np.float32)
    def lights(s): return s.L
