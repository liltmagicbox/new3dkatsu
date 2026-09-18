"""옷(Garment): 조각(Tube)들의 묶음. 만들고, 저장하고, 메시로 굽고, 스스로 점검한다.

	g = Garment('shirt')
	g.add(Tube('spine', 0.05, 1.0, ease=0.03), Tube('arm.L', 0, 0.4), Tube('arm.R', 0, 0.4))
	mesh = g.build(body, detail=1.0)   # {'position', 'index', 'line', 'color'}
	g.save('shirt.json')               # 파라미터만 저장 (수백 바이트)
	g = load('shirt.json')
	g.check(body)                      # 이상한 곳 목록. [] 면 OK
	outfit = shirt + pants             # 옷 여러 벌 겹치기
"""
import json
from tube import Tube

PIECE_TYPES = {'tube': Tube}


class Garment:
	def __init__(self, name='garment', pieces=None):
		self.name = name
		self.pieces = []
		if pieces:
			self.add(*pieces)

	def __repr__(self):
		return f'Garment({self.name!r}, {len(self.pieces)} pieces)'

	def add(self, *pieces):
		"조각 추가. Garment 를 넣으면 그 조각들을 가져온다. self 를 돌려주니 이어서 쓸 수 있다."
		for p in pieces:
			if isinstance(p, Garment):
				self.pieces.extend(p.pieces)
			else:
				self.pieces.append(p)
		return self

	def __add__(self, other):
		return Garment(self.name + '+' + other.name).add(self, other)

	#=== 메시
	def build(self, body, detail=1.0):
		"조각들을 모두 메시로 만들어 하나로 합친다. detail 로 복잡도 조절 (0.5 성김, 2 촘촘)"
		return merge([p.build(body, detail) for p in self.pieces])

	#=== 저장
	def to_dict(self):
		return {'name': self.name, 'pieces': [p.to_dict() for p in self.pieces]}

	@classmethod
	def from_dict(cls, d):
		g = cls(d.get('name', 'garment'))
		for pd in d['pieces']:
			g.add(PIECE_TYPES[pd.get('type', 'tube')].from_dict(pd))
		return g

	def to_json(self):
		return json.dumps(self.to_dict(), ensure_ascii=False, separators=(',', ':'))

	def save(self, path):
		with open(path, 'w', encoding='utf-8') as f:
			f.write(json.dumps(self.to_dict(), ensure_ascii=False, indent=1))
		return path

	#=== 점검
	def check(self, body):
		"스스로 살펴본다. 경고 문자열 리스트. 비어 있으면 OK."
		out = []
		for k, p in enumerate(self.pieces):
			who = f'{k}번 {p!r}'
			try:
				body.chain(p.bone)
			except KeyError as e:
				out.append(f'{who}: {e.args[0]}')
				continue
			if p.start == p.end:
				out.append(f'{who}: start 와 end 가 같음')
			if p.segments < 3:
				out.append(f'{who}: segments 는 3 이상이어야 함')
			curves = p._curves()
			worst = None
			for i in range(11):
				u = i / 10
				for a in (0.0, 0.25, 0.5, 0.75):
					t, (w, d), (bw, bd) = p.at(body, u, a, curves)
					gap = min(w - bw, d - bd)
					if gap < -1e-9 and (worst is None or gap < worst[0]):
						worst = (gap, u, a, w, d, bw, bd)
			if worst:
				gap, u, a, w, d, bw, bd = worst
				out.append(f'{who}: u={u:.1f} a={a} 에서 옷({w:.3f},{d:.3f}) 이 몸({bw:.3f},{bd:.3f}) 보다 {-gap*100:.1f}cm 작음 (몸을 파고듦)')
		return out


def load(path):
	with open(path, encoding='utf-8') as f:
		return Garment.from_dict(json.load(f))


def merge(parts):
	"mesh dict 여러 개 -> 하나. 점 번호를 밀어서 합친다."
	out = {'position': [], 'index': [], 'line': [], 'color': []}
	offset = 0
	for m in parts:
		out['position'].extend(m['position'])
		out['color'].extend(m.get('color', []))
		out['index'].extend(i + offset for i in m.get('index', []))
		out['line'].extend(i + offset for i in m.get('line', []))
		offset += len(m['position']) // 3
	return out


def mesh_info(mesh):
	return f"verts {len(mesh['position']) // 3:5d}  tris {len(mesh['index']) // 3:5d}  lines {len(mesh['line']) // 2:5d}"


if __name__ == '__main__':
	from body import Body
	body = Body()
	g = Garment('shirt').add(Tube('spine', 0.05, 1.0, ease=0.03), Tube('arm.L', 0, 0.4), Tube('arm.R', 0, 0.4))
	print(g, mesh_info(g.build(body)))
	print(g.to_json(), len(g.to_json()), 'bytes')
	print('check', g.check(body))
	print('check bad', Garment('bad').add(Tube('spine', 0, 1, width=0.1), Tube('nose')).check(body))
