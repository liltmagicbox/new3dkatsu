"""glTF 2.0 (.gltf / .glb / .vrm) reader + GLB writer. numpy only (Pillow optional for textures).
glTF is Y-up, meters, +Z = front: same as this project (VRM 0.x faces -Z -> s.facing = -1).

reader:
  parts      triangles per primitive (rest pose, world space) + bind-space data for skinning
  skeleton   parent[], order[] (parents first), rest TRS per node  -> pose(): batched FK
  skins      joints + inverse bind matrices   -> palette(): J_i = jointWorld_i @ IBM_i
  animations channels (node, path, times, values) -> sample(a, t): local TRS
  humanoid   {'hips': node, 'leftUpperArm': node, ...} from VRM 1.0 / 0.x / Mixamo-style names
writer: write_glb() meshes (+ optional skeleton, skin, humanoid map, animations)
"""
import base64, io, json, os, re, struct, numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT2': 4, 'MAT3': 9, 'MAT4': 16}
HUMAN = ['hips', 'spine', 'chest', 'upperChest', 'neck', 'head', 'leftShoulder', 'leftUpperArm', 'leftLowerArm', 'leftHand', 'rightShoulder', 'rightUpperArm',
         'rightLowerArm', 'rightHand', 'leftUpperLeg', 'leftLowerLeg', 'leftFoot', 'rightUpperLeg', 'rightLowerLeg', 'rightFoot']
MIXAMO = {'Hips': 'hips', 'Spine': 'spine', 'Spine1': 'chest', 'Spine2': 'upperChest', 'Neck': 'neck', 'Head': 'head', 'LeftShoulder': 'leftShoulder', 'LeftArm': 'leftUpperArm',
          'LeftForeArm': 'leftLowerArm', 'LeftHand': 'leftHand', 'RightShoulder': 'rightShoulder', 'RightArm': 'rightUpperArm', 'RightForeArm': 'rightLowerArm',
          'RightHand': 'rightHand', 'LeftUpLeg': 'leftUpperLeg', 'LeftLeg': 'leftLowerLeg', 'LeftFoot': 'leftFoot', 'RightUpLeg': 'rightUpperLeg', 'RightLeg': 'rightLowerLeg', 'RightFoot': 'rightFoot'}

# ---------------------------------------------------------------- quaternions (x,y,z,w), batched over leading axes
def quat_mat(q):
    q = np.asarray(q, np.float32); x, y, z, w = q[..., 0], q[..., 1], q[..., 2], q[..., 3]
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
                     np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
                     np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], -2).astype(np.float32)

def mat_quat(R):
    "rotation matrix -> quaternion (robust branchless-ish version, batched)"
    R = np.asarray(R, np.float64); t = R[..., 0, 0] + R[..., 1, 1] + R[..., 2, 2]
    q = np.stack([1 + R[..., 0, 0] - R[..., 1, 1] - R[..., 2, 2], 1 - R[..., 0, 0] + R[..., 1, 1] - R[..., 2, 2], 1 - R[..., 0, 0] - R[..., 1, 1] + R[..., 2, 2], 1 + t], -1)
    q = np.sqrt(np.maximum(q, 0)) / 2
    q[..., 0] = np.copysign(q[..., 0], R[..., 2, 1] - R[..., 1, 2]); q[..., 1] = np.copysign(q[..., 1], R[..., 0, 2] - R[..., 2, 0]); q[..., 2] = np.copysign(q[..., 2], R[..., 1, 0] - R[..., 0, 1])
    return (q / np.linalg.norm(q, axis=-1, keepdims=True)).astype(np.float32)

def nlerp(a, b, t):
    b = np.where((a * b).sum(-1, keepdims=True) < 0, -b, b); q = a + (b - a) * t; return q / np.linalg.norm(q, axis=-1, keepdims=True)

def trs_mat(t, r, s):
    "batched TRS -> (...,4,4)"
    M = np.zeros(t.shape[:-1] + (4, 4), np.float32); M[..., :3, :3] = quat_mat(r) * s[..., None, :]; M[..., :3, 3] = t; M[..., 3, 3] = 1; return M

class Gltf:
    def __init__(s, path, textures=False):
        s.path, s.dir = path, os.path.dirname(os.path.abspath(path)); raw = open(path, 'rb').read(); s.bin = None
        if raw[:4] == b'glTF':   # GLB: 12 byte header, then chunks (length, type, data)
            off = 12
            while off < len(raw):
                ln, ty = struct.unpack_from('<II', raw, off); data = raw[off + 8:off + 8 + ln]
                if ty == 0x4E4F534A: s.j = json.loads(data)
                elif ty == 0x004E4942: s.bin = data
                off += 8 + ln
        else: s.j = json.loads(raw)
        s.buffers = [s._buffer(b) for b in s.j.get('buffers', [])]
        s.materials = [s._material(m) for m in s.j.get('materials', [])] or [s._material({})]
        s._skeleton(); s.world = list(s.pose()[0])
        s.skins = [{'joints': np.array(sk['joints']), 'ibm': s.accessor(sk['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1)
                    if 'inverseBindMatrices' in sk else np.tile(np.eye(4, dtype=np.float32), (len(sk['joints']), 1, 1))} for sk in s.j.get('skins', [])]
        s.parts = s._parts()
        s.anims = [s._anim(a) for a in s.j.get('animations', [])]; s.animations = [a['name'] for a in s.anims]
        s.humanoid, s.facing = s._humanoid(); s._springs()

    # ---------------------------------------------------------------- raw data
    def _buffer(s, b):
        uri = b.get('uri')
        if uri is None: return s.bin
        if uri.startswith('data:'): return base64.b64decode(uri.split(',', 1)[1])
        p = os.path.normpath(os.path.join(s.dir, uri))
        if not p.startswith(s.dir): raise ValueError(f'uri escapes the model folder: {uri}')
        return open(p, 'rb').read()

    def accessor(s, i):
        a = s.j['accessors'][i]; dt = np.dtype(CT[a['componentType']]); n = NC[a['type']]; cnt = a['count']
        if 'sparse' in a: raise NotImplementedError('sparse accessors')
        if 'bufferView' not in a: return np.zeros((cnt, n), np.float32)
        bv = s.j['bufferViews'][a['bufferView']]; buf = s.buffers[bv['buffer']]
        off = bv.get('byteOffset', 0) + a.get('byteOffset', 0); stride = bv.get('byteStride') or dt.itemsize * n
        out = np.ndarray((cnt, n), dt, buffer=buf, offset=off, strides=(stride, dt.itemsize)).copy()   # handles interleaved views
        if a.get('normalized'): out = out.astype(np.float32) / np.iinfo(dt).max
        return out

    def _material(s, m):
        p = m.get('pbrMetallicRoughness', {}); ext = m.get('extensions', {})
        mtoon = 'VRMC_materials_mtoon' in ext or 'KHR_materials_unlit' in ext   # toon/unlit: no metal, soft
        return {'name': m.get('name', 'mat'), 'base': np.array(p.get('baseColorFactor', [1, 1, 1, 1]), np.float32), 'metal': 0.0 if mtoon else float(p.get('metallicFactor', 1.0)),
                'rough': 0.6 if mtoon else float(p.get('roughnessFactor', 1.0)), 'emis': np.array(m.get('emissiveFactor', [0, 0, 0]), np.float32),
                'base_tex': p.get('baseColorTexture', {}).get('index'), 'alpha': m.get('alphaMode', 'OPAQUE'), 'cutoff': float(m.get('alphaCutoff', 0.5)),
                'double': bool(m.get('doubleSided', False))}

    def image(s, tex):
        "decode a texture's image -> HxWx4 uint8 (needs Pillow)"
        from PIL import Image
        img = s.j['images'][s.j['textures'][tex]['source']]
        if 'bufferView' in img: bv = s.j['bufferViews'][img['bufferView']]; o = bv.get('byteOffset', 0); data = s.buffers[bv['buffer']][o:o + bv['byteLength']]
        elif img.get('uri', '').startswith('data:'): data = base64.b64decode(img['uri'].split(',', 1)[1])
        else: data = s._buffer({'uri': img['uri']})
        return np.asarray(Image.open(io.BytesIO(data)).convert('RGBA'))

    def texture_mean(s, tex):
        "average color of a texture (linear rgb) -> textured models look right with material-only shading"
        try: a = s.image(tex)[::8, ::8, :3].astype(np.float32) / 255
        except Exception: return None
        return (a ** 2.2).mean((0, 1))

    # ---------------------------------------------------------------- skeleton
    def _skeleton(s):
        nodes = s.j.get('nodes', []); n = s.n = len(nodes)
        s.names = [nd.get('name', f'node{i}') for i, nd in enumerate(nodes)]; s.parent = np.full(n, -1)
        for i, nd in enumerate(nodes):
            for c in nd.get('children', []): s.parent[c] = i
        s.rest_t, s.rest_r, s.rest_s = np.zeros((n, 3), np.float32), np.tile(np.array([0, 0, 0, 1], np.float32), (n, 1)), np.ones((n, 3), np.float32)
        for i, nd in enumerate(nodes):
            if 'matrix' in nd:
                M = np.array(nd['matrix'], np.float32).reshape(4, 4).T; sc = np.linalg.norm(M[:3, :3], axis=0)
                s.rest_t[i], s.rest_s[i], s.rest_r[i] = M[:3, 3], sc, mat_quat(M[:3, :3] / sc)
            else:
                s.rest_t[i] = nd.get('translation', [0, 0, 0]); s.rest_r[i] = nd.get('rotation', [0, 0, 0, 1]); s.rest_s[i] = nd.get('scale', [1, 1, 1])
        # VRMC_node_constraint: {node: (kind, source, axis, weight)}. evaluated in retarget.py
        AX = {'X': (1, 0, 0), 'Y': (0, 1, 0), 'Z': (0, 0, 1), 'PositiveX': (1, 0, 0), 'NegativeX': (-1, 0, 0), 'PositiveY': (0, 1, 0), 'NegativeY': (0, -1, 0), 'PositiveZ': (0, 0, 1), 'NegativeZ': (0, 0, -1)}
        s.constraints = {}
        for i, nd in enumerate(nodes):
            c = nd.get('extensions', {}).get('VRMC_node_constraint', {}).get('constraint', {})
            for kind in ('rotation', 'roll', 'aim'):
                if kind in c: x = c[kind]; s.constraints[i] = (kind, x['source'], np.array(AX.get(x.get('rollAxis', x.get('aimAxis', 'X'))), np.float32), float(x.get('weight', 1.0)))
        order, seen = [], set()
        def visit(i):   # parents first, constraint sources before their targets
            if i in seen: return
            seen.add(i)
            if s.parent[i] >= 0: visit(s.parent[i])
            if i in s.constraints: visit(s.constraints[i][1])
            order.append(i)
        for i in range(n): visit(i)
        s.order = np.array(order, np.int64)

    def pose(s, t=None, r=None, sc=None, R=None):
        """batched FK. t/r/sc: (B,N,3)/(B,N,4)/(B,N,3) local TRS (default rest). R: (B,N,3,3) local rotation override (retargeting).
        -> world (B,N,4,4). python loop over nodes (tens..hundreds), numpy over the batch (performers)."""
        B = 1 if t is None and R is None and r is None else (t if t is not None else R if R is not None else r).shape[0]
        t = np.broadcast_to(s.rest_t, (B, s.n, 3)) if t is None else t; sc = np.broadcast_to(s.rest_s, (B, s.n, 3)) if sc is None else sc
        L = np.zeros((B, s.n, 4, 4), np.float32); L[..., 3, 3] = 1; L[..., :3, 3] = t
        L[..., :3, :3] = (quat_mat(np.broadcast_to(s.rest_r, (B, s.n, 4)) if r is None else r) if R is None else R) * sc[..., None, :]
        W = np.empty_like(L)
        for i in s.order:
            p = s.parent[i]; W[:, i] = L[:, i] if p < 0 else W[:, p] @ L[:, i]
        return W

    def palette(s, skin, W):
        "skinning matrices for a (B,N,4,4) pose: (B,J,4,4) = jointWorld @ inverseBind"
        sk = s.skins[skin]; return W[:, sk['joints']] @ sk['ibm']
    def joint_mats(s, skin, world=None): return s.palette(skin, np.asarray(world or s.world)[None])[0]

    # ---------------------------------------------------------------- meshes
    def _parts(s):
        out = []
        for ni, nd in enumerate(s.j.get('nodes', [])):
            if 'mesh' not in nd: continue
            skinned = 'skin' in nd; M = np.eye(4, dtype=np.float32) if skinned else s.world[ni]   # skinned verts live in bind space
            for pr in s.j['meshes'][nd['mesh']]['primitives']:
                if pr.get('mode', 4) != 4: continue
                A = pr['attributes']; p = s.accessor(A['POSITION']).astype(np.float32)
                idx = s.accessor(pr['indices']).ravel().astype(np.uint32) if 'indices' in pr else np.arange(len(p), dtype=np.uint32)
                n = s.accessor(A['NORMAL']).astype(np.float32) if 'NORMAL' in A else _normals(p, idx)
                uv = s.accessor(A['TEXCOORD_0']).astype(np.float32) if 'TEXCOORD_0' in A else np.zeros((len(p), 2), np.float32)
                R = M[:3, :3]; nn = n @ np.linalg.inv(R); nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-9
                if np.linalg.det(R) < 0: idx = idx.reshape(-1, 3)[:, ::-1].ravel()   # mirrored node -> keep CCW
                part = {'pos': p @ R.T + M[:3, 3], 'nrm': nn.astype(np.float32), 'uv': uv, 'idx': idx, 'mat': pr.get('material', 0), 'node': ni}
                if skinned and 'JOINTS_0' in A:
                    w = s.accessor(A['WEIGHTS_0']).astype(np.float32); w /= np.maximum(w.sum(1, keepdims=True), 1e-9)
                    part.update(skin=nd['skin'], joints=s.accessor(A['JOINTS_0']).astype(np.int64), weights=w, bind_pos=p, bind_nrm=n.astype(np.float32))
                    s._rest_pose(part)
                out.append(part)
        return out

    def _rest_pose(s, part):
        "linear blend skinning at the rest pose, vectorized: v' = sum_k w_k * J[joint_k] @ v. same math as skin.vert"
        J = s.palette(part['skin'], np.stack(s.world)[None])[0]; M = (J[part['joints']] * part['weights'][:, :, None, None]).sum(1)
        part['pos'] = (np.einsum('vij,vj->vi', M[:, :3, :3], part['bind_pos']) + M[:, :3, 3]).astype(np.float32)
        n = np.einsum('vij,vj->vi', M[:, :3, :3], part['bind_nrm']); part['nrm'] = (n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-9)).astype(np.float32)

    def bounds(s):
        P = np.concatenate([p['pos'] for p in s.parts]); return P.min(0), P.max(0)

    def merged(s):
        "-> {material index: mesh (pos,nrm,uv,idx)} : one pool mesh per material (static use)"
        from live.core.geom import merge
        by = {}
        for p in s.parts: by.setdefault(p['mat'], []).append((p['pos'], p['nrm'], p['uv'], p['idx']))
        return {k: merge(v) for k, v in by.items()}

    # ---------------------------------------------------------------- animation
    def _anim(s, a):
        ch = []
        for c in a['channels']:
            sm = a['samplers'][c['sampler']]; path = c['target'].get('path')
            if path not in ('translation', 'rotation', 'scale') or 'node' not in c['target']: continue
            tt = s.accessor(sm['input']).ravel(); vv = s.accessor(sm['output']).astype(np.float32); interp = sm.get('interpolation', 'LINEAR')
            if interp == 'CUBICSPLINE': vv = vv.reshape(len(tt), 3, -1)[:, 1]   # keep the values, drop tangents (good enough at 30+ fps keys)
            ch.append((c['target']['node'], path, tt, vv, interp))
        return {'name': a.get('name', 'anim'), 'channels': ch, 'length': max([c[2][-1] for c in ch] or [0])}

    def sample(s, ai, t, loop=True):
        "local TRS (N,3),(N,4),(N,3) at time t of animation ai (rest where not animated)"
        A = s.anims[ai]; t = t % A['length'] if loop and A['length'] > 0 else t
        T, R, S = s.rest_t.copy(), s.rest_r.copy(), s.rest_s.copy()
        for node, path, tt, vv, interp in A['channels']:
            k = int(np.clip(np.searchsorted(tt, t) - 1, 0, len(tt) - 1)); k1 = min(k + 1, len(tt) - 1)
            u = 0.0 if interp == 'STEP' or k1 == k else float(np.clip((t - tt[k]) / max(tt[k1] - tt[k], 1e-9), 0, 1))
            v = nlerp(vv[k], vv[k1], u) if path == 'rotation' else vv[k] + (vv[k1] - vv[k]) * u
            {'translation': T, 'rotation': R, 'scale': S}[path][node] = v
        return T, R, S

    # ---------------------------------------------------------------- VRMC_springBone (hair / skirt secondary motion)
    def _springs(s):
        sp = s.j.get('extensions', {}).get('VRMC_springBone', {})
        s.colliders = []   # (node, offset, radius, tail offset or None)
        for c in sp.get('colliders', []):
            sh = c['shape']; k = 'sphere' if 'sphere' in sh else 'capsule'; d = sh[k]
            s.colliders.append((c['node'], np.array(d.get('offset', [0, 0, 0]), np.float32), float(d.get('radius', 0)), np.array(d['tail'], np.float32) if k == 'capsule' else None))
        groups = [g.get('colliders', []) for g in sp.get('colliderGroups', [])]
        s.springs = []
        for spr in sp.get('springs', []):
            js = [{'node': j['node'], 'stiffness': float(j.get('stiffness', 1.0)), 'gravity': float(j.get('gravityPower', 0.0)),
                   'gdir': np.array(j.get('gravityDir', [0, -1, 0]), np.float32), 'drag': float(j.get('dragForce', 0.5)), 'hit': float(j.get('hitRadius', 0.0))} for j in spr['joints']]
            s.springs.append({'name': spr.get('name', ''), 'joints': js, 'colliders': sorted({c for g in spr.get('colliderGroups', []) for c in groups[g]})})

    # ---------------------------------------------------------------- humanoid
    def _humanoid(s):
        ext = s.j.get('extensions', {})
        if 'VRMC_vrm' in ext: return {k: v['node'] for k, v in ext['VRMC_vrm']['humanoid']['humanBones'].items()}, 1
        if 'VRM' in ext: return {b['bone']: b['node'] for b in ext['VRM']['humanoid']['humanBones']}, -1   # VRM 0.x faces -Z
        h = {}
        for i, nm in enumerate(s.names):
            key = re.sub(r'^.*[:_]', '', nm) if 'mixamo' in nm.lower() else nm
            if key in MIXAMO: h.setdefault(MIXAMO[key], i)
            elif key in HUMAN: h.setdefault(key, i)
        return h, 1

def _normals(p, idx):
    t = idx.reshape(-1, 3); fn = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]); n = np.zeros_like(p)
    for k in range(3): np.add.at(n, t[:, k], fn)
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-9)

# ---------------------------------------------------------------- writer
def write_glb(path, meshes, skeleton=None, humanoid=None, animations=None, meta=None, springs=None):
    """meshes: [(name, pos, nrm, uv, idx, rgba, metal, rough)] or dicts with joints/weights for skinned meshes.
    skeleton: {'names': [...], 'parent': [...], 't': (N,3), 'r': (N,4)} -> nodes + one skin over all of them (ibm from the rest pose).
    humanoid: {'hips': node, ...} -> written as a VRMC_vrm-style humanBones map (enough for this project's loader).
    animations: [{'name', 'times': (K,), 'rot': {node: (K,4)}, 'trans': {node: (K,3)}}]"""
    blob, views, accs, mats, gmeshes, nodes = bytearray(), [], [], [], [], []
    def add(arr, target, kind, comp, minmax=False):
        arr = np.ascontiguousarray(arr); off = len(blob); blob.extend(arr.tobytes()); blob.extend(b'\0' * (-len(blob) % 4))
        v = {'buffer': 0, 'byteOffset': off, 'byteLength': arr.nbytes}
        if target: v['target'] = target
        views.append(v); a = {'bufferView': len(views) - 1, 'componentType': comp, 'count': len(arr), 'type': kind}
        if minmax: a['min'], a['max'] = np.atleast_2d(arr).min(0).ravel().tolist(), np.atleast_2d(arr).max(0).ravel().tolist()
        accs.append(a); return len(accs) - 1
    skin_root = 0
    if skeleton is not None:
        names, parent, T, R = skeleton['names'], np.asarray(skeleton['parent']), np.asarray(skeleton['t'], np.float32), np.asarray(skeleton['r'], np.float32)
        for i, nm in enumerate(names):
            nodes.append({'name': nm, 'translation': T[i].tolist(), 'rotation': R[i].tolist(), 'children': [int(c) for c in np.where(parent == i)[0]]})
        W = np.empty((len(names), 4, 4), np.float32); L = trs_mat(T, R, np.ones_like(T))
        for i in range(len(names)): W[i] = L[i] if parent[i] < 0 else W[parent[i]] @ L[i]   # writer requires parents listed first
        ibm = np.linalg.inv(W).astype(np.float32); skin_root = len(names)
    for i, m in enumerate(meshes):
        if isinstance(m, tuple): m = dict(zip(('name', 'pos', 'nrm', 'uv', 'idx', 'rgba', 'metal', 'rough'), m))
        attrs = {'POSITION': add(m['pos'].astype(np.float32), 34962, 'VEC3', 5126, True), 'NORMAL': add(m['nrm'].astype(np.float32), 34962, 'VEC3', 5126),
                 'TEXCOORD_0': add(m['uv'].astype(np.float32), 34962, 'VEC2', 5126)}
        if 'joints' in m: attrs['JOINTS_0'] = add(m['joints'].astype(np.uint16), 34962, 'VEC4', 5123); attrs['WEIGHTS_0'] = add(m['weights'].astype(np.float32), 34962, 'VEC4', 5126)
        mats.append({'name': m['name'], 'pbrMetallicRoughness': {'baseColorFactor': [float(c) for c in m['rgba']], 'metallicFactor': float(m['metal']), 'roughnessFactor': float(m['rough'])}})
        gmeshes.append({'name': m['name'], 'primitives': [{'attributes': attrs, 'indices': add(m['idx'].astype(np.uint32), 34963, 'SCALAR', 5125), 'material': i}]})
        nd = {'name': m['name'], 'mesh': i}
        if 'joints' in m: nd['skin'] = 0
        nodes.append(nd)
    j = {'asset': {'version': '2.0', 'generator': 'live.gltf'}, 'scene': 0, 'nodes': nodes, 'meshes': gmeshes, 'materials': mats}
    roots = [0] if skeleton is not None else []
    j['scenes'] = [{'nodes': roots + list(range(skin_root, len(nodes)))}]
    if skeleton is not None:
        j['skins'] = [{'joints': list(range(len(names))), 'inverseBindMatrices': add(ibm.transpose(0, 2, 1).reshape(-1, 16), None, 'MAT4', 5126), 'skeleton': 0}]
    if humanoid:
        j['extensionsUsed'] = ['VRMC_vrm']
        j['extensions'] = {'VRMC_vrm': {'specVersion': '1.0', 'meta': meta or {'name': 'live idol', 'authors': ['live.idolgen'], 'licenseUrl': 'https://creativecommons.org/publicdomain/zero/1.0/'},
                                        'humanoid': {'humanBones': {k: {'node': int(v)} for k, v in humanoid.items()}}}}
    if springs: j.setdefault('extensionsUsed', []).append('VRMC_springBone'); j.setdefault('extensions', {})['VRMC_springBone'] = springs
    if animations:
        j['animations'] = []
        for an in animations:
            ti = add(np.asarray(an['times'], np.float32), None, 'SCALAR', 5126, True); ch, sm = [], []
            for path, key, kind in (('rotation', 'rot', 'VEC4'), ('translation', 'trans', 'VEC3')):
                for node, vals in an.get(key, {}).items():
                    sm.append({'input': ti, 'output': add(np.asarray(vals, np.float32), None, kind, 5126), 'interpolation': 'LINEAR'})
                    ch.append({'sampler': len(sm) - 1, 'target': {'node': int(node), 'path': path}})
            j['animations'].append({'name': an['name'], 'channels': ch, 'samplers': sm})
    j['accessors'], j['bufferViews'], j['buffers'] = accs, views, [{'byteLength': len(blob)}]
    js = json.dumps(j, separators=(',', ':')).encode(); js += b' ' * (-len(js) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A) + js); f.write(struct.pack('<II', len(blob), 0x004E4942) + bytes(blob))
