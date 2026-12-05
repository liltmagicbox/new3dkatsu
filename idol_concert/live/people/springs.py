"""VRMC_springBone 1.0 style secondary motion (hair, skirts, ribbons), vectorized.
each segment = joint k -> joint k+1 of a chain. per frame (Verlet):
    next = cur + (cur - prev)(1 - drag) + restDir * stiffness * dt + gravityDir * gravity * dt
    next = head + normalize(next - head) * length          (keep bone length)
    push out of sphere/capsule colliders                    (body, legs, head)
    joint world rotation = from_to(restDir, next - head) @ restRot
python loops over chain DEPTH (a handful), numpy over all chains at that depth.
"""
import numpy as np
from live.people.retarget import rot, from_to
f32 = np.float32

class Springs:
    def __init__(s, g, Lrest, Rrest_local):
        s.g, s.L, s.Rl = g, Lrest, Rrest_local; segs = []
        for sp in g.springs:
            js = sp['joints']
            for k in range(len(js) - 1):
                a = js[k]; segs.append((k, a['node'], js[k + 1]['node'], a['stiffness'], a['gravity'] * a['gdir'], a['drag'], a['hit'], sp['colliders']))
        s.n = len(segs); s.ok = s.n > 0
        if not s.ok: return
        C = len(g.colliders); s.levels = []
        for k in range(max(x[0] for x in segs) + 1):
            L = [x for x in segs if x[0] == k]
            if not L: continue
            mask = np.zeros((len(L), max(C, 1)), bool)
            for i, x in enumerate(L): mask[i, x[7]] = True
            axis = np.array([Lrest[x[2]][:3, 3] for x in L], f32)
            s.levels.append({'i': np.array([x[1] for x in L]), 'j': np.array([x[2] for x in L]), 'stiff': np.array([x[3] for x in L], f32)[:, None], 'grav': np.array([x[4] for x in L], f32),
                             'drag': np.array([x[5] for x in L], f32)[:, None], 'hit': np.array([x[6] for x in L], f32), 'mask': mask,
                             'axis': axis / np.maximum(np.linalg.norm(axis, axis=1, keepdims=True), 1e-9), 'len': np.linalg.norm(axis, axis=1)})
        joints = {x[1] for x in segs}
        desc = lambda n: n in joints or (g.parent[n] >= 0 and desc(g.parent[n]))
        s.after = [n for n in g.order if n not in joints and g.parent[n] >= 0 and desc(g.parent[n])]   # nodes hanging below springs
        s.col = [(c[0], c[1], c[2], c[3]) for c in g.colliders]; s.state = None
        print(f'[springs] {len(g.springs)} chains, {s.n} segments, {len(s.levels)} depth levels, {C} colliders')

    def reset(s): s.state = None

    def step(s, W, dt):
        "W: (1,N,4,4) model-space pose (modified in place). dt seconds"
        if not s.ok: return W
        dt = float(np.clip(dt, 1e-4, 1 / 30)); W0 = W[0]
        if s.col:   # collider world spheres/capsules (endpoints a,b; sphere: a == b)
            A = np.array([(W0[n] @ np.r_[o, 1])[:3] for n, o, r, t in s.col], f32); B = np.array([(W0[n] @ np.r_[t if t is not None else o, 1])[:3] for n, o, r, t in s.col], f32)
            R = np.array([r * np.linalg.norm(W0[n][:3, 0]) for n, o, r, t in s.col], f32)
        first = s.state is None
        if first: s.state = [None] * len(s.levels)
        for li, lv in enumerate(s.levels):
            i, j = lv['i'], lv['j']; Pw = W0[s.g.parent[i]]; base = Pw @ s.L[i]   # joint frames following the (already updated) parent
            head = base[:, :3, 3]; Rr = rot(base); sc = np.linalg.norm(base[:, :3, :3], axis=1)
            d = np.einsum('sij,sj->si', Rr, lv['axis']); length = lv['len'] * sc[:, 0]
            if first: s.state[li] = [head + d * length[:, None]] * 2
            cur, prev = s.state[li]
            nxt = cur + (cur - prev) * (1 - lv['drag']) + d * lv['stiff'] * dt + lv['grav'] * dt
            v = nxt - head; nxt = head + v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9) * length[:, None]
            if s.col:   # closest point on each capsule segment, push the tail out (all colliders at once)
                ab = B - A; t = np.clip(((nxt[:, None] - A[None]) * ab[None]).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-9)[None], 0, 1)
                q = A[None] + t[..., None] * ab[None]; dv = nxt[:, None] - q; dist = np.linalg.norm(dv, axis=-1); rad = R[None] + lv['hit'][:, None]
                pen = np.where(lv['mask'][:, :len(s.col)] & (dist < rad), rad - dist, 0)
                nxt = nxt + (dv / np.maximum(dist[..., None], 1e-9) * pen[..., None]).sum(1)
                v = nxt - head; nxt = head + v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9) * length[:, None]
            s.state[li] = [nxt, cur]
            Rw = from_to(d, (nxt - head) / length[:, None]) @ Rr
            M = base.copy(); M[:, :3, :3] = Rw * sc[:, None, :]; W0[i] = M
        for n in s.after: W0[n] = W0[s.g.parent[n]] @ s.L[n]
        return W
