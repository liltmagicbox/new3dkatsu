"""glTF 2.0 reader (.gltf / .glb) and a tiny GLB writer. numpy only.
glTF is Y-up, meters, +Z = front: same as this project, so no axis conversion.
reader output (Gltf.parts) is world-space triangles per primitive + PBR factors; skins/joints are kept for later GPU skinning.
"""
import base64, json, os, struct, numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT2': 4, 'MAT3': 9, 'MAT4': 16}

def quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]], np.float32)

class Gltf:
    def __init__(s, path):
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
        s.world = s._world()
        s.skins = [{'joints': sk['joints'], 'ibm': s.accessor(sk['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1) if 'inverseBindMatrices' in sk else None}
                   for sk in s.j.get('skins', [])]
        s.parts = s._parts()
        s.animations = [a.get('name', f'anim{i}') for i, a in enumerate(s.j.get('animations', []))]

    def _buffer(s, b):
        uri = b.get('uri')
        if uri is None: return s.bin
        if uri.startswith('data:'): return base64.b64decode(uri.split(',', 1)[1])
        p = os.path.normpath(os.path.join(s.dir, uri))
        if not p.startswith(s.dir): raise ValueError(f'buffer uri escapes the model folder: {uri}')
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
        p = m.get('pbrMetallicRoughness', {})
        return {'name': m.get('name', 'mat'), 'base': np.array(p.get('baseColorFactor', [1, 1, 1, 1]), np.float32), 'metal': float(p.get('metallicFactor', 1.0)),
                'rough': float(p.get('roughnessFactor', 1.0)), 'emis': np.array(m.get('emissiveFactor', [0, 0, 0]), np.float32),
                'base_tex': p.get('baseColorTexture', {}).get('index')}

    def _local(s, nd):
        if 'matrix' in nd: return np.array(nd['matrix'], np.float32).reshape(4, 4).T   # glTF stores column-major
        M = np.eye(4, dtype=np.float32); R = quat_mat(nd.get('rotation', [0, 0, 0, 1]))
        M[:3, :3] = R * np.array(nd.get('scale', [1, 1, 1]), np.float32); M[:3, 3] = nd.get('translation', [0, 0, 0]); return M

    def _world(s):
        "node world matrices by walking the default scene (python loop over nodes: models have tens, not thousands)"
        nodes = s.j.get('nodes', []); W = [None] * len(nodes)
        scene = s.j.get('scenes', [{'nodes': list(range(len(nodes)))}])[s.j.get('scene', 0)]
        stack = [(i, np.eye(4, dtype=np.float32)) for i in scene['nodes']]
        while stack:
            i, P = stack.pop(); W[i] = P @ s._local(nodes[i]); stack += [(c, W[i]) for c in nodes[i].get('children', [])]
        return W

    def _parts(s):
        out = []
        for ni, nd in enumerate(s.j.get('nodes', [])):
            if 'mesh' not in nd or s.world[ni] is None: continue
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
                    part.update(skin=nd['skin'], joints=s.accessor(A['JOINTS_0']).astype(np.int64), weights=s.accessor(A['WEIGHTS_0']).astype(np.float32))
                    s._rest_pose(part)
                out.append(part)
        return out

    def joint_mats(s, skin, world=None):
        "skinning matrices J_i = jointWorld_i @ inverseBind_i  (animate jointWorld -> the mesh follows)"
        sk = s.skins[skin]; W = world or s.world; J = np.stack([W[j] for j in sk['joints']])
        return J @ sk['ibm'] if sk['ibm'] is not None else J

    def _rest_pose(s, part):
        "linear blend skinning at the rest pose, vectorized: v' = sum_k w_k * J[joint_k] @ v. same math as a GPU skinning shader"
        J = s.joint_mats(part['skin']); w = part['weights'] / np.maximum(part['weights'].sum(1, keepdims=True), 1e-9)
        M = (J[part['joints']] * w[:, :, None, None]).sum(1)   # (V,4,4) blended per vertex
        p = part['pos']; part['pos'] = np.einsum('vij,vj->vi', M[:, :3, :3], p) + M[:, :3, 3]
        n = np.einsum('vij,vj->vi', M[:, :3, :3], part['nrm']); part['nrm'] = (n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-9)).astype(np.float32)
        part['pos'] = part['pos'].astype(np.float32)

    def texture_mean(s, tex):
        "average color of a texture (linear rgb) -> lets textured models look right with material-only shading. needs Pillow"
        try:
            from PIL import Image; import io
        except ImportError: return None
        img = s.j['images'][s.j['textures'][tex]['source']]
        if 'bufferView' in img: bv = s.j['bufferViews'][img['bufferView']]; data = s.buffers[bv['buffer']][bv.get('byteOffset', 0):bv.get('byteOffset', 0) + bv['byteLength']]
        elif img.get('uri', '').startswith('data:'): data = base64.b64decode(img['uri'].split(',', 1)[1])
        else: data = s._buffer({'uri': img['uri']})
        a = np.asarray(Image.open(io.BytesIO(data)).convert('RGB').resize((64, 64)), np.float32) / 255
        return (a ** 2.2).mean((0, 1))

    def bounds(s):
        P = np.concatenate([p['pos'] for p in s.parts]); return P.min(0), P.max(0)

    def merged(s):
        "-> {material index: mesh (pos,nrm,uv,idx)} : one pool mesh per material"
        from live.geom import merge
        by = {}
        for p in s.parts: by.setdefault(p['mat'], []).append((p['pos'], p['nrm'], p['uv'], p['idx']))
        return {k: merge(v) for k, v in by.items()}

def _normals(p, idx):
    t = idx.reshape(-1, 3); fn = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]); n = np.zeros_like(p)
    for k in range(3): np.add.at(n, t[:, k], fn)
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-9)

def write_glb(path, meshes):
    "meshes: [(name, pos, nrm, uv, idx, rgba, metal, rough)] -> one GLB (opens in Blender etc.)"
    blob, views, accs, mats, gmeshes, nodes = bytearray(), [], [], [], [], []
    def add(arr, target, kind, comp, minmax=False):
        arr = np.ascontiguousarray(arr); off = len(blob); blob.extend(arr.tobytes()); blob.extend(b'\0' * (-len(blob) % 4))
        views.append({'buffer': 0, 'byteOffset': off, 'byteLength': arr.nbytes, 'target': target})
        a = {'bufferView': len(views) - 1, 'componentType': comp, 'count': len(arr), 'type': kind}
        if minmax: a['min'], a['max'] = arr.min(0).tolist(), arr.max(0).tolist()
        accs.append(a); return len(accs) - 1
    for i, (name, p, n, uv, idx, rgba, metal, rough) in enumerate(meshes):
        ap = add(p.astype(np.float32), 34962, 'VEC3', 5126, True); an = add(n.astype(np.float32), 34962, 'VEC3', 5126); au = add(uv.astype(np.float32), 34962, 'VEC2', 5126)
        ai = add(idx.astype(np.uint32), 34963, 'SCALAR', 5125)
        mats.append({'name': name, 'pbrMetallicRoughness': {'baseColorFactor': [float(c) for c in rgba], 'metallicFactor': float(metal), 'roughnessFactor': float(rough)}})
        gmeshes.append({'name': name, 'primitives': [{'attributes': {'POSITION': ap, 'NORMAL': an, 'TEXCOORD_0': au}, 'indices': ai, 'material': i}]})
        nodes.append({'name': name, 'mesh': i})
    j = {'asset': {'version': '2.0', 'generator': 'live.gltf'}, 'scene': 0, 'scenes': [{'nodes': list(range(len(nodes)))}], 'nodes': nodes,
         'meshes': gmeshes, 'materials': mats, 'accessors': accs, 'bufferViews': views, 'buffers': [{'byteLength': len(blob)}]}
    js = json.dumps(j, separators=(',', ':')).encode(); js += b' ' * (-len(js) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A) + js); f.write(struct.pack('<II', len(blob), 0x004E4942) + bytes(blob))
