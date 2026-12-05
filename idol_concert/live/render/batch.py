"""instance batches -> one glMultiDrawElementsIndirect each.
group = (mesh_name, M (N,4,4), material ids (N,) or int, tint (N,4) or None)
"""
import numpy as np
from live.core.gpu import Buffer, draw_indirect, CMD
from live.core.mathx import gpu_mat
from live.render.structs import INST, B_INST

def pack(pool, groups):
    "groups -> (INST array, CMD array). instances of one mesh are contiguous -> one command per group."
    groups = [g for g in groups if len(g[1])]
    n = sum(len(g[1]) for g in groups); inst = np.zeros(n, INST); o = 0
    for mesh, M, mat, tint in groups:
        k = len(M); inst['M'][o:o + k] = gpu_mat(M); inst['info'][o:o + k, 0] = mat
        inst['tint'][o:o + k] = 1 if tint is None else tint; o += k
    return inst, pool.cmds([(g[0], len(g[1])) for g in groups])

class StaticBatch:
    "built once, immutable GPU buffers (the venue)."
    def __init__(s, pool, groups):
        s.pool = pool; inst, cmd = pack(pool, groups); s.n, s.count = len(cmd), len(inst)
        s.inst, s.cmd = Buffer(inst, dynamic=False), Buffer(cmd, dynamic=False)
    def draw(s):
        if not s.n: return
        s.inst.ssbo(B_INST); draw_indirect(s.pool, s.cmd, s.n)

def draw_dynamic(pool, ring, groups):
    "per frame: pack into the ring (persistent mapped), bind ranges, one MDI."
    inst, cmd = pack(pool, groups)
    if not len(cmd): return
    io, inn = ring.push(inst); co, _ = ring.push(cmd)
    ring.buf.ssbo(B_INST, io, inn); draw_indirect(pool, ring.buf, len(cmd), co)
