"""retarget the procedural dance (13-bone euler skeleton in performers.py) onto any T-pose humanoid (VRM / Mixamo / idolgen).

world-delta method:  D_k = R_ours_k(t) @ R_ours_k(T-pose)^T          (how far bone k turned away from T-pose, in world)
                     R_target_world = D_k @ R_target_rest_world        (VRM/Mixamo rest pose = T-pose)
-> bone axis conventions of the target rig never matter. unmapped nodes (shoulders, hands, fingers, hair) just follow parents.
all numpy, batched over performers; one python loop over the target's nodes.
"""
import numpy as np
from live.core.mathx import rx, ry, rz, f32
from live.assets.gltf import trs_mat, quat_mat, mat_quat, nlerp

def rot(M): "rotation part of (...,4,4) world matrices, scale removed"; R = M[..., :3, :3]; return R / np.maximum(np.linalg.norm(R, axis=-2, keepdims=True), 1e-9)
def slerp_id(R, w):
    "rotate partway (weight w) from identity toward R  (P,3,3)"
    q = mat_quat(R); return quat_mat(nlerp(np.array([0, 0, 0, 1], np.float32), q, w))
def from_to(a, b):
    "(P,3) unit vectors -> rotation taking a to b (Rodrigues)"
    v = np.cross(a, b); c = (a * b).sum(-1); K = np.zeros(a.shape[:-1] + (3, 3), np.float32)
    K[..., 0, 1], K[..., 0, 2], K[..., 1, 0], K[..., 1, 2], K[..., 2, 0], K[..., 2, 1] = -v[..., 2], v[..., 1], v[..., 2], -v[..., 0], -v[..., 1], v[..., 0]
    return np.eye(3, dtype=np.float32) + K + K @ K / (1 + np.maximum(c, -0.999))[..., None, None]

OURS = {'root': 'hips', 'spine': 'spine', 'chest': 'chest', 'neck': 'neck', 'head': 'head', 'l_up': 'leftUpperArm', 'l_fore': 'leftLowerArm',
        'r_up': 'rightUpperArm', 'r_fore': 'rightLowerArm', 'l_thigh': 'leftUpperLeg', 'l_shin': 'leftLowerLeg', 'r_thigh': 'rightUpperLeg', 'r_shin': 'rightLowerLeg'}
FALLBACK = {'chest': 'upperChest', 'spine': 'chest'}

def local_rot(ang):
    "(P,B,3) euler (pitch x, yaw y, roll z) -> (P,B,3,3), same order as performers.fk"
    return rz(ang[..., 2]) @ rx(ang[..., 0]) @ ry(ang[..., 1])

def world_rot(R, parents):
    "chain local rotations (P,B,3,3) -> world (no translation needed for deltas)"
    W = np.empty_like(R)
    for i, p in enumerate(parents): W[:, i] = R[:, i] if p < 0 else W[:, p] @ R[:, i]
    return W

class Retarget:
    def __init__(s, g, bones):
        "g: Gltf with .humanoid, bones: performers.BONES"
        s.g = g; names = [b[0] for b in bones]; s.parents = [b[1] for b in bones]; h = g.humanoid
        s.map = {}   # target node -> our bone index
        for k, ours in enumerate(names):
            hb = OURS[ours]; node = h.get(hb, h.get(FALLBACK.get(hb, ''), None))
            if node is not None and node not in s.map: s.map[node] = k
        s.ok = all(h.get(b) is not None for b in ('hips', 'leftUpperArm', 'rightUpperArm', 'leftUpperLeg', 'rightUpperLeg'))
        tp = np.zeros((1, len(bones), 3), f32); tp[0, names.index('l_up'), 2] = np.pi / 2; tp[0, names.index('r_up'), 2] = -np.pi / 2
        s.RT = world_rot(local_rot(tp), s.parents)[0]                    # our T-pose, world
        s.Lrest = trs_mat(g.rest_t, g.rest_r, g.rest_s); s.Wrest = g.pose()[0]
        sc = np.linalg.norm(s.Wrest[:, :3, :3], axis=1); s.Rrest = s.Wrest[:, :3, :3] / np.maximum(sc[:, None, :], 1e-9); s.Srest = sc
        s.Rrest_local = quat_mat(g.rest_r)
        s.hips = h['hips'] if s.ok else 0; s.F = ry([np.pi])[0] if g.facing < 0 else np.eye(3, dtype=f32)
        print(f'[retarget] {len(s.map)}/13 bones mapped, facing {g.facing}')

    def solve(s, ang, root_off, scale):
        "ang: (P,13,3) our smoothed angles, root_off: (P,3) performer-local meters -> model-space node world (P,N,4,4)"
        P = len(ang); D = world_rot(local_rot(ang), s.parents) @ np.swapaxes(s.RT, -1, -2)[None]   # (P,13,3,3)
        D = s.F.T @ D @ s.F
        W = np.empty((P, s.g.n, 4, 4), f32); par = s.g.parent
        for i in s.g.order:
            p = par[i]; base = s.Lrest[i] if p < 0 else W[:, p] @ s.Lrest[i]
            k = s.map.get(i)
            if k is None and i in s.g.constraints: W[:, i] = s.constraint(i, W, base); continue
            if k is None: W[:, i] = base; continue
            M = np.broadcast_to(base, (P, 4, 4)).copy(); M[:, :3, :3] = (D[:, k] @ s.Rrest[i]) * s.Srest[i][None, None, :]
            if i == s.hips: M[:, :3, 3] = s.Wrest[i, :3, 3] + (root_off @ s.F) / scale
            W[:, i] = M
        return W

    def constraint(s, i, W, base):
        "VRMC_node_constraint 1.0 (rotation / roll / aim), batched. W holds already-solved nodes (order respects sources)"
        kind, src, axis, w = s.g.constraints[i]; par = s.g.parent; P = W.shape[0]
        Pw = rot(W[:, par[i]]) if par[i] >= 0 else np.broadcast_to(np.eye(3, dtype=np.float32), (P, 3, 3))
        Rd = s.Rrest_local[i]; M = np.broadcast_to(base, (P, 4, 4)).copy()
        if kind in ('rotation', 'roll'):
            Ps = rot(W[:, par[src]]) if par[src] >= 0 else np.eye(3, dtype=np.float32)
            Rs0 = s.Rrest_local[src]; delta = Rs0.T @ (np.swapaxes(Ps, -1, -2) @ rot(W[:, src]))          # source's change from its rest, local
            if kind == 'roll':   # keep only the twist around the axis, expressed in the destination's rest frame
                d = Rd.T @ (Rs0 @ delta @ Rs0.T) @ Rd; q = mat_quat(d); q[..., :3] = axis * (q[..., :3] * axis).sum(-1, keepdims=True)
                q /= np.maximum(np.linalg.norm(q, axis=-1, keepdims=True), 1e-9); delta = quat_mat(q)
            Rl = Rd @ slerp_id(delta, w)
        else:   # aim: point the rest aim axis at the source
            fr = (Pw @ Rd) @ axis; to = W[:, src, :3, 3] - base[..., :3, 3] if base.ndim == 3 else W[:, src, :3, 3] - base[:3, 3]
            to = to / np.maximum(np.linalg.norm(to, axis=-1, keepdims=True), 1e-9); fr = fr / np.linalg.norm(fr, axis=-1, keepdims=True)
            Rw = from_to(fr, to) @ Pw @ Rd; Rl = np.swapaxes(Pw, -1, -2) @ Rw
            if w < 1: Rl = Rd @ slerp_id(Rd.T @ Rl, w)
        M[:, :3, :3] = (Pw @ Rl) * s.Srest[i][None, None, :]
        return M
