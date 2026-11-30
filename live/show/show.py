"""show file (data/show_<name>.json) -> time queries.
cues are *deltas*: each cue only lists what changes. we pre-merge them so at(t) is a binary search, not a scan.
"""
import json, os, bisect, numpy as np
from live.mathx import hexrgb

DATA = os.path.join(os.path.dirname(__file__), '..', 'data')

class State:
    "what the show looks like at time t"
    def __init__(s, **k): s.__dict__.update(k)
    def get(s, k, d=None): return s.cue.get(k, d)
    def __getitem__(s, k): return s.cue[k]

class Show:
    def __init__(s, name='demo'):
        s.path = os.path.join(DATA, f'show_{name}.json'); s.load()
    def load(s):
        d = s.data = json.load(open(s.path, encoding='utf8'))
        song = d['song']; s.bpm, s.offset, s.bpb, s.bars = song['bpm'], song.get('offset', 0.0), song.get('beats_per_bar', 4), song['bars']
        s.spb = 60.0 / s.bpm; s.length = s.offset + s.bars * s.bpb * s.spb
        s.members = d['members']; s.member_rgb = np.array([hexrgb(m['color']) for m in s.members], np.float32)
        s.sections = sorted(d['sections'], key=lambda x: x['bar']); s.sec_bars = [x['bar'] for x in s.sections]
        merged, cur = [], {}
        for c in sorted(d['cues'], key=lambda x: x['bar']):
            cur = {**cur, **{k: v for k, v in c.items() if k != 'bar'}}; merged.append((c['bar'], dict(cur)))
        s.cue_bars = [b for b, _ in merged]; s.cues = [c for _, c in merged]
        s.formations = sorted(d.get('formations', []), key=lambda x: x['bar'])
    def bar_t(s, bar): return s.offset + bar * s.bpb * s.spb
    def at(s, t):
        bar = (t - s.offset) / (s.spb * s.bpb)
        i = max(bisect.bisect_right(s.sec_bars, bar) - 1, 0); sec = s.sections[i]
        nxt = s.sections[i + 1] if i + 1 < len(s.sections) else None
        e0 = sec.get('energy', 0.5); e = e0
        if nxt and sec.get('ramp'): e = e0 + (nxt.get('energy', e0) - e0) * np.clip((bar - sec['bar']) / (nxt['bar'] - sec['bar']), 0, 1)
        j = max(bisect.bisect_right(s.cue_bars, bar) - 1, 0); cue = s.cues[j] if s.cues else {}
        return State(t=t, bar=bar, section=sec['name'], sec=sec, sec_bar=bar - sec['bar'], energy=float(e), cue=cue,
                     cue_bar=bar - (s.cue_bars[j] if s.cues else 0), cue_index=j,
                     next_section=nxt['name'] if nxt else None, bars_to_next=(nxt['bar'] - bar) if nxt else 99.0)
    def palette(s, state, key='palette'):
        "cue colors -> (K,3) linear rgb. 'members' keyword = member colors"
        p = state.get(key, ['#ffffff'])
        if p == 'members': return s.member_rgb
        return np.array([hexrgb(c) for c in (p if isinstance(p, list) else [p])], np.float32)
