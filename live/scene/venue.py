"""procedural arena. everything is (mesh, matrices[N], material) groups -> one StaticBatch -> ONE draw call.
also exports audience seat positions (used by audience.py) and camera presets.
"""
import json, os, numpy as np
from live.mathx import trs, dir_to_rot, ry, rx, f32
from live.scene.materials import ID

DATA = os.path.join(os.path.dirname(__file__), '..', 'data')

def boxes(lo, hi):
    "axis aligned boxes from min/max corners (N,3) -> (N,4,4)"
    lo, hi = np.atleast_2d(np.asarray(lo, f32)), np.atleast_2d(np.asarray(hi, f32)); return trs((lo + hi) / 2, None, np.maximum(hi - lo, 1e-3))

def rods(a, b, r):
    "cylinders from a to b (N,3) radius r -> (N,4,4)  (unit cyl: y in [0,1], radius 1)"
    a, b = np.atleast_2d(np.asarray(a, f32)), np.atleast_2d(np.asarray(b, f32)); d = b - a; L = np.linalg.norm(d, axis=-1)
    sc = np.stack([np.full_like(L, r), L, np.full_like(L, r)], -1); return trs(a, dir_to_rot(-d), sc)

def truss(p0, p1, w=0.42, r=0.026, bay=0.5):
    "square box truss: 4 chords + zigzag lacing on 4 faces. returns rods (a,b) arrays"
    p0, p1 = np.asarray(p0, f32), np.asarray(p1, f32); d = p1 - p0; L = np.linalg.norm(d); d = d / L
    u = np.cross(d, [0, 1, 0]) if abs(d[1]) < 0.9 else np.cross(d, [1, 0, 0]); u = u / np.linalg.norm(u); v = np.cross(d, u)
    corners = np.array([u + v, u - v, -u - v, -u + v], f32) * w / 2
    A, B = [p0 + corners], [p1 + corners]
    n = max(int(L / bay), 1); t = np.linspace(0, L, n + 1, dtype=f32)
    for f in range(4):   # each face: zigzag between corner f and f+1
        c0, c1 = corners[f], corners[(f + 1) % 4]; pa = p0 + d * t[:-1, None]; pb = p0 + d * t[1:, None]
        even = (np.arange(n) % 2 == 0)[:, None]
        A.append(pa + np.where(even, c0, c1)); B.append(pb + np.where(even, c1, c0))
    return np.concatenate(A), np.concatenate(B), r

class Venue:
    def __init__(s, path=os.path.join(DATA, 'venue_arena.json')):
        s.cfg = c = json.load(open(path, encoding='utf8'))
        s.groups = []; s.cameras = c['cameras']
        s._hall(c); s._stage(c); s._trusses(c); s._screens(c); s._stands(c); s._details(c)
        s.seats = s._audience_positions(c)

    def add(s, mesh, M, mat, tint=None):
        if len(M): s.groups.append((mesh, M, ID[mat] if isinstance(mat, str) else mat, tint))

    def _hall(s, c):
        (x0, x1), (z0, z1), H = c['hall']['x'], c['hall']['z'], c['hall']['height']
        s.add('box', boxes([[x0, -0.2, z0]], [[x1, 0, z1]]), 'concrete')
        s.add('box', boxes([[x0 - 1, 0, z0 - 1], [x0 - 1, 0, z0 - 1], [x1, 0, z0 - 1], [x0 - 1, 0, z1], [x0 - 1, H, z0 - 1]],
                           [[x1 + 1, H, z0], [x0, H, z1 + 1], [x1 + 1, H, z1 + 1], [x1 + 1, H, z1 + 1], [x1 + 1, H + 1, z1 + 1]]), 'wall')
        # roof catwalk grid: gives the beams something to graze, sells the scale
        xs, zs = np.arange(x0 + 6, x1, 8.0), np.arange(z0 + 6, z1, 8.0)
        s.add('box', np.concatenate([boxes(np.stack([np.full_like(zs, x0), np.full_like(zs, H - 1.5), zs], -1), np.stack([np.full_like(zs, x1), np.full_like(zs, H - 1.2), zs + 0.5], -1)),
                                     boxes(np.stack([xs, np.full_like(xs, H - 1.2), np.full_like(xs, z0)], -1), np.stack([xs + 0.5, np.full_like(xs, H - 0.9), np.full_like(xs, z1)], -1))]), 'black_metal')

    def _stage(s, c):
        st, rw, ce, ri = c['stage'], c['runway'], c['center'], c['riser']; w, d, h = st['w'], st['d'], st['h']
        s.add('box', boxes([[-w / 2, 0, -d], [-rw['w'] / 2, 0, 0]], [[w / 2, h, 0], [rw['w'] / 2, h, rw['len']]]), 'stage_deck')
        s.add('box', boxes([[-ri['w'] / 2, h, ri['z'] - ri['d'] / 2], [-ri['w'] / 2 + 2, h + ri['h'], ri['z'] - ri['d'] / 2 - 1.0]],
                           [[ri['w'] / 2, h + ri['h'], ri['z'] + ri['d'] / 2], [ri['w'] / 2 - 2, h + ri['h'] * 2, ri['z'] - ri['d'] / 2 + 0.2]]), 'riser')
        # riser stairs (center)
        k = np.arange(4, dtype=f32); s.add('box', boxes(np.stack([np.full(4, -1.5), h + k * 0.25, ri['z'] + ri['d'] / 2 + (3 - k) * 0.3], -1),
                                                       np.stack([np.full(4, 1.5), h + (k + 1) * 0.25, ri['z'] + ri['d'] / 2 + (4 - k) * 0.3], -1)), 'riser')
        M = trs([[0, 0, ce['z']]], None, [[ce['r'], h, ce['r']]]); s.add('cyl', M, 'stage_deck')
        # LED edge strips (tint = color, dynamic later)
        e = 0.06; tint = np.array([[0.35, 0.55, 1.0, 1.0]], f32)
        s.strips = boxes([[-w / 2, h - e, -e], [-rw['w'] / 2 - e, h - e, 0], [rw['w'] / 2, h - e, 0]], [[w / 2, h, e], [-rw['w'] / 2, h, rw['len']], [rw['w'] / 2 + e, h, rw['len']]])
        a = np.linspace(0, 2 * np.pi, 49, dtype=f32); p = np.stack([np.cos(a) * ce['r'], np.full_like(a, h), ce['z'] + np.sin(a) * ce['r']], -1)
        s.strips = np.concatenate([s.strips, rods(p[:-1] - [0, e, 0], p[1:] - [0, e, 0], 0.04)])
        s.strip_kind = np.r_[np.zeros(3, np.int32), np.ones(48, np.int32)]
        s.add('box', s.strips[:3], 'led_strip', np.repeat(tint, 3, 0)); s.add('cyl', s.strips[3:], 'led_strip', np.repeat(tint, 48, 0))
        # barricades: front + along runway + around center stage
        bz, bh, g = 1.8, 1.15, 1.8
        s.add('box', boxes([[-w / 2, 0, bz], [-rw['w'] / 2 - g - 0.05, 0, bz], [rw['w'] / 2 + g, 0, bz]], [[-rw['w'] / 2 - g, bh, bz + 0.08], [-rw['w'] / 2 - g, bh, ce['z'] - ce['r'] - 1.2], [rw['w'] / 2 + g + 0.05, bh, ce['z'] - ce['r'] - 1.2]]), 'barricade')
        s.add('box', boxes([[rw['w'] / 2 + g, 0, bz]], [[w / 2, bh, bz + 0.08]]), 'barricade')
        a = np.linspace(-np.pi / 2 + 0.45, 3 * np.pi / 2 - 0.45, 30, dtype=f32); R = ce['r'] + g
        p = np.stack([np.cos(a) * R, np.zeros_like(a), ce['z'] - np.sin(a) * R], -1); s.add('cyl', rods(p[:-1] + [0, bh * 0.5, 0], p[1:] + [0, bh * 0.5, 0], 0.05), 'barricade')
        s.add('cyl', rods(p, p + [0, bh, 0], 0.03), 'barricade')

    def _trusses(s, c):
        A, B = [], []; s.fixture_mounts = []
        for t in c['truss']:
            if 'ring' in t:
                a = np.linspace(0, 2 * np.pi, 13); p = np.stack([np.cos(a) * t['ring'], np.full_like(a, t['y']), t['z'] + np.sin(a) * t['ring']], -1)
                for i in range(12): a_, b_, r = truss(p[i], p[i + 1]); A.append(a_); B.append(b_)
                s.fixture_mounts.append(('ring', p[:-1] - [0, 0.45, 0]))
            else:
                p0, p1 = [t['x'][0], t['y'], t['z']], [t['x'][1], t['y'], t['z']]; a_, b_, r = truss(p0, p1); A.append(a_); B.append(b_)
                s.fixture_mounts.append(('line', np.array([p0, p1], f32) - [0, 0.45, 0]))
        # ground support towers at the ends of the front/back trusses
        for x in (-17.6, 17.6):
            for z, y in ((-1.5, 12.5), (-6.5, 14.0)):
                a_, b_, r = truss([x, 0, z], [x, y + 0.6, z]); A.append(a_); B.append(b_)
        s.add('cyl', rods(np.concatenate(A), np.concatenate(B), 0.026), 'truss')
        # PA line arrays hanging outside the towers, J-curve
        k = np.arange(12, dtype=f32); tilt = np.cumsum(np.r_[0, np.full(11, 0.035)]) + 0.02 * k ** 1.5 / 6
        for x in (-20.0, 20.0):
            y = 13.5 - np.cumsum(0.42 * np.cos(tilt)); z = -0.5 + np.cumsum(0.42 * np.sin(tilt))
            s.add('box', trs(np.stack([np.full(12, x), y, z], -1), rx(-tilt), [1.25, 0.42, 0.7]), 'speaker')
        # subwoofer stacks on the floor in front of stage
        s.add('box', boxes([[-15, 0, 0.3], [11.5, 0, 0.3]], [[-11.5, 1.2, 1.5], [15, 1.2, 1.5]]), 'speaker')

    def _screens(s, c):
        sc = c['screen']
        s.screen_quads = [trs([[0, sc['y'] + sc['h'] / 2, sc['z']]], None, [[sc['w'], sc['h'], 1]])[0]]
        for sx in (-1, 1): s.screen_quads.append(trs([[sx * sc['side_x'], sc['side_y'] + sc['side_h'] / 2, sc['side_z']]], ry([-sx * 0.35]), [[sc['side_w'], sc['side_h'], 1]])[0])
        s.screen_quads = np.array(s.screen_quads)
        frame = s.screen_quads.copy(); frame[:, :3, :3] *= [[[1.03, 1.05, 0.3]]]; frame[:, :3, 3] -= frame[:, :3, 2] / np.linalg.norm(frame[:, :3, 2], axis=-1, keepdims=True) * 0.2
        s.add('box', frame, 'black_metal')
        s.add('quad', s.screen_quads, 'screen', np.array([[0.05, 0.08, 0.2, 1.0]] * 3, f32))   # placeholder until screen.py (M6) draws content
        # back wall behind the stage, black drape
        s.add('box', boxes([[-c['stage']['w'] / 2 - 4, 0, sc['z'] - 0.6]], [[c['stage']['w'] / 2 + 4, 20, sc['z'] - 0.4]]), 'wall')

    def _stands(s, c):
        st = c['stands']; z0, z1 = st['z']; X = st['side_x']; BZ = st['back_z']; (hx0, hx1) = c['hall']['x']
        seat_groups, step_lo, step_hi = [], [], []
        for tier, (rows, base, off) in enumerate(((st['rows'], st['base_h'], 0.0), (st['upper']['rows'], st['upper']['base_h'], st['upper']['setback']))):
            r = np.arange(rows, dtype=f32); y = base + r * st['row_h']; dd = off + r * st['row_d']; y0 = 0.0 if tier == 0 else base - 2.2   # upper tier = slab, not solid to the floor
            for sx in (-1, 1):   # side stands: rows run along z, step outward in x
                x_in = sx * (X + dd); x_out = sx * (X + dd + st['row_d'])
                step_lo.append(np.stack([np.minimum(x_in, x_out), np.full(rows, y0), np.full(rows, z0)], -1)); step_hi.append(np.stack([np.maximum(x_in, x_out), y, np.full(rows, z1)], -1))
                zz = np.arange(z0 + 0.4, z1 - 0.3, st['seat_dx'], dtype=f32); RZ, ZZ = np.meshgrid(r, zz, indexing='ij')
                seat_groups.append(np.stack([sx * (X + off + RZ * st['row_d'] + st['row_d'] * 0.62), base + RZ * st['row_h'], ZZ], -1).reshape(-1, 3))
            zb = BZ + dd; step_lo.append(np.stack([np.full(rows, -X - dd[-1] - 1), np.full(rows, y0), zb], -1)); step_hi.append(np.stack([np.full(rows, X + dd[-1] + 1), y, zb + st['row_d']], -1))
            xx = np.arange(-X - 0.0, X, st['seat_dx'], dtype=f32); RX, XX = np.meshgrid(r, xx, indexing='ij')
            seat_groups.append(np.stack([XX, base + RX * st['row_h'], BZ + off + RX * st['row_d'] + st['row_d'] * 0.62], -1).reshape(-1, 3))
            if tier == 1:   # balcony fronts with LED ribbon boards
                h0 = base - 0.2
                s.add('box', boxes([[-X - off - 0.3, h0 - 1.4, z0], [X + off, h0 - 1.4, z0], [-X - off, h0 - 1.4, BZ + off - 0.3]], [[-X - off, h0, z1], [X + off + 0.3, h0, z1], [X + off, h0, BZ + off]]), 'black_metal')
                s.ribbons = boxes([[-X - off + 0.02, h0 - 1.1, z0], [X + off - 0.04, h0 - 1.1, z0], [-X - off, h0 - 1.1, BZ + off - 0.04]], [[-X - off + 0.04, h0 - 0.5, z1], [X + off - 0.02, h0 - 0.5, z1], [X + off, h0 - 0.5, BZ + off - 0.02]])
                s.add('box', s.ribbons, 'ribbon_board', np.array([[0.2, 0.25, 0.8, 1]] * 3, f32))
        s.add('box', boxes(np.concatenate(step_lo), np.concatenate(step_hi)), 'stand_step')
        s.stand_seats = np.concatenate(seat_groups)
        n = len(s.stand_seats); s.add('box', trs(s.stand_seats + [0, 0.22, 0], None, [0.5, 0.44, 0.45]), 'seat')
        s.add('box', trs(s.stand_seats + [0, 0.5, 0] + np.where(np.abs(s.stand_seats[:, :1]) > X - 1, np.sign(s.stand_seats[:, :1]) * [[0.3, 0, 0]], [[0, 0, 0.3]]), None,
                         np.where(np.abs(s.stand_seats[:, :1]) > X - 1, [[0.08, 0.6, 0.5]], [[0.5, 0.6, 0.08]])), 'seat')

    def _details(s, c):
        (x0, x1), (z0, z1) = c['hall']['x'], c['hall']['z']
        zs = np.arange(z0 + 10, z1 - 5, 18.0, dtype=f32)   # 非常口 green exit signs
        p = np.concatenate([np.stack([np.full_like(zs, x0 + 0.1), np.full_like(zs, 3.2), zs], -1), np.stack([np.full_like(zs, x1 - 0.1), np.full_like(zs, 3.2), zs], -1)])
        s.add('box', trs(p, None, [0.12, 0.35, 0.9]), 'exit_sign')
        s.add('box', boxes([[-4, 0, 50], [-4.2, 0, 49.8], [3.9, 0, 49.8]], [[4, 1.05, 54], [-3.9, 3.2, 50.1], [4.2, 3.2, 50.1]]), 'black_metal')   # FOH booth

    def _audience_positions(s, c):
        "floor standing spots (blocks, runway/center gaps, aisles) + stand seats -> (N,3) feet positions"
        f = c['floor_audience']; rw, ce = c['runway'], c['center']
        xs, zs = np.arange(f['x'][0], f['x'][1], f['dx'], dtype=f32), np.arange(f['z'][0], f['z'][1], f['dz'], dtype=f32)
        X, Z = np.meshgrid(xs, zs, indexing='ij'); X, Z = X.ravel(), Z.ravel()
        keep = (np.abs(X) > rw['w'] / 2 + f['runway_gap']) | (Z > ce['z'] + ce['r'] + 2.5)
        keep &= np.hypot(X, Z - ce['z']) > f['center_gap']
        keep &= (np.abs(np.mod(Z - f['z'][0], f['aisle_every']) - f['aisle_every'] / 2) < f['aisle_every'] / 2 - f['aisle_w'] / 2)
        keep &= ~((np.abs(X) < 5) & (np.abs(Z - 52) < 3.2))   # FOH
        floor = np.stack([X[keep], np.zeros(keep.sum(), f32), Z[keep]], -1)
        return np.concatenate([floor, s.stand_seats])
