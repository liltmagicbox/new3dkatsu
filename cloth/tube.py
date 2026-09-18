"""통(Tube): 뼈를 따라 링을 쌓아 만든 조각. 모든 옷의 기본 재료.

	Tube('spine', 0.05, 1.0, ease=0.03)             # 몸통. 엉덩이 조금 위(t=0.05)부터 목 밑(t=1)까지, 몸에서 3cm 띄움
	Tube('arm.L', 0, 0.4, ease=0.02)                # 왼팔 소매. 어깨부터 팔 길이의 40% 까지
	Tube('down', 0, 0.5, ease=[(0, 0.02), (1, 0.2)])  # 치마. 골반에서 무릎까지, 아래로 갈수록 20cm 퍼짐
	Tube('spine', 0, 1, width=0.3, depth=0.2)       # 몸 무시하고 반지름 직접 지정 (m)

	tube.build(body)          # -> mesh dict {'position', 'index', 'line', 'color'}
	tube.build(body, detail=2)  # 링/점 개수 2배

인자
	bone        뼈 이름 / 체인 이름 / 뼈 이름 리스트. body.py 위쪽 표 참고
	start, end  뼈 위 위치 t. 0=머리쪽 관절, 1=꼬리쪽 관절. 범위 밖(-0.1, 1.2)도 됨 (뼈를 곧게 연장)
	ease        몸에서 띄우는 여유(m). 숫자 or [(u, 값)]   u: 0=start쪽 1=end쪽
	width       반지름 직접 지정: 폭(x쪽) 반지름(m). 숫자 or [(u, 값)]. 주면 ease 무시
	depth       두께(z쪽) 반지름(m). width 만 주면 depth=width (동그란 단면)
	start_edge  start쪽 가장자리 곡선 [(a, 이동)]. a: 둘레 위치 0=앞 0.25=왼 0.5=뒤 0.75=오른 (loop).
	            이동: 뼈의 + 방향(머리->꼬리)으로 m. spine 은 위가 +, down 은 아래가 +
	end_edge    end쪽 가장자리 곡선. 예) 브이넥: end_edge=[(0, -0.1), (0.12, 0), (0.88, 0)]
	square      단면 각짐. 0=타원 1=네모
	segments    링 한 바퀴 점 개수
	rings       링 개수. None 이면 spacing(m) 간격으로 자동
	color       (r, g, b) 0~1
"""
from math import pi, cos, sin, sqrt
import inspect
from curve import as_curve


class Tube:
	def __init__(self, bone, start=0.0, end=1.0, ease=0.02, width=None, depth=None,
			start_edge=None, end_edge=None, square=0.0,
			segments=16, rings=None, spacing=0.03, color=(0.2, 0.55, 0.95)):
		self.bone = bone
		self.start = start
		self.end = end
		self.ease = ease
		self.width = width
		self.depth = depth
		self.start_edge = start_edge
		self.end_edge = end_edge
		self.square = square
		self.segments = segments
		self.rings = rings
		self.spacing = spacing
		self.color = color

	def __repr__(self):
		return f'Tube({self.bone!r} {self.start}~{self.end})'

	#=== 저장
	def to_dict(self):
		"기본값과 다른 인자만 담은 dict (JSON 저장용)"
		d = {'type': 'tube'}
		for name, param in inspect.signature(self.__init__).parameters.items():
			value = getattr(self, name)
			if param.default is inspect.Parameter.empty or _plain(value) != _plain(param.default):
				d[name] = value
		return d

	@classmethod
	def from_dict(cls, d):
		d = dict(d)
		d.pop('type', None)
		return cls(**d)

	#=== 계산
	def counts(self, body, detail=1.0):
		"(링 개수, 링 한 바퀴 점 개수)"
		seg = max(3, int(round(self.segments * detail)))
		if self.rings is None:
			n = int(round(abs(self.end - self.start) * body.length(self.bone) / self.spacing * detail)) + 1
		else:
			n = int(round(self.rings * detail))
		return max(2, n), seg

	def _curves(self):
		return dict(
			ease=as_curve(self.ease),
			width=None if self.width is None else as_curve(self.width),
			depth=None if self.depth is None else as_curve(self.depth),
			start_edge=as_curve(0.0 if self.start_edge is None else self.start_edge, loop=True),
			end_edge=as_curve(0.0 if self.end_edge is None else self.end_edge, loop=True),
		)

	def at(self, body, u, a, curves=None):
		"""통 위의 한 지점.  u: 0=start쪽 1=end쪽,  a: 둘레 0~1 (0 앞).
		-> (뼈 t, 옷 반지름 (폭, 두께), 몸 반지름 (폭, 두께))"""
		c = curves or self._curves()
		L = body.length(self.bone)
		t0 = self.start + c['start_edge'](a) / L
		t1 = self.end + c['end_edge'](a) / L
		t = t0 + (t1 - t0) * u
		bw, bd = body.radius(self.bone, t)
		e = c['ease'](u)
		if c['width'] is None:
			w = bw + e
			d = bd + e if c['depth'] is None else c['depth'](u)
		else:
			w = c['width'](u)
			d = w if c['depth'] is None else c['depth'](u)
		return t, (w, d), (bw, bd)

	def make_rings(self, body, detail=1.0):
		"링 좌표 [[(x,y,z), ...], ...] 와 링 중심 [(x,y,z), ...]"
		n, seg = self.counts(body, detail)
		curves = self._curves()
		ex = 2.0 / (2.0 + 6.0 * self.square)
		rings = []
		centers = []
		for i in range(n):
			u = i / (n - 1)
			ring = []
			cx = cy = cz = 0.0
			for j in range(seg):
				a = j / seg
				t, (w, d), _ = self.at(body, u, a, curves)
				c = body.point(self.bone, t)
				side, front = _frame(body.direction(self.bone, t))
				th = 2 * pi * a
				f_amt = d * _spow(cos(th), ex)   # 앞뒤 (두께)
				s_amt = w * _spow(sin(th), ex)   # 좌우 (폭)
				ring.append((
					c[0] + front[0] * f_amt + side[0] * s_amt,
					c[1] + front[1] * f_amt + side[1] * s_amt,
					c[2] + front[2] * f_amt + side[2] * s_amt))
				cx += c[0]
				cy += c[1]
				cz += c[2]
			rings.append(ring)
			centers.append((cx / seg, cy / seg, cz / seg))
		return rings, centers

	def build(self, body, detail=1.0):
		"mesh dict. position: xyz 평평한 리스트, index: 삼각형, line: 선(점 번호 쌍), color: rgb 평평한 리스트"
		rings, centers = self.make_rings(body, detail)
		flip = _inward(rings, centers)
		n = len(rings)
		seg = len(rings[0])
		position = []
		color = []
		for ring in rings:
			for p in ring:
				position.extend(p)
				color.extend(self.color)
		index = []
		line = []
		for i in range(n):
			for j in range(seg):
				j1 = (j + 1) % seg
				p00 = i * seg + j
				p10 = i * seg + j1
				line.extend((p00, p10))
				if i == n - 1:
					continue
				p11 = (i + 1) * seg + j1
				p01 = (i + 1) * seg + j
				line.extend((p00, p01))
				if flip:
					index.extend((p00, p11, p10, p00, p01, p11))
				else:
					index.extend((p00, p10, p11, p00, p11, p01))
		return {'position': position, 'index': index, 'line': line, 'color': color}


#=== 내부

def _frame(d):
	"""뼈 방향 d -> (side, front).  side: 링의 폭 축(x쪽), front: 두께 축(z쪽, 늘 앞을 향함).
	뼈가 아래를 향해도 side 가 +x 쪽이 되게 뒤집는다 (a=0.25 는 늘 왼쪽)."""
	dx, dy, dz = d
	sx, sy, sz = dy, -dx, 0.0              # d x (0,0,1)
	m = sqrt(sx * sx + sy * sy + sz * sz)
	if m < 1e-9:                          # 뼈가 z 축 방향이면 기준을 y 축으로
		sx, sy, sz = -dz, 0.0, dx          # d x (0,1,0)
		m = sqrt(sx * sx + sy * sy + sz * sz)
	side = (sx / m, sy / m, sz / m)
	front = (side[1] * dz - side[2] * dy, side[2] * dx - side[0] * dz, side[0] * dy - side[1] * dx)  # side x d
	if dy < 0:
		side = (-side[0], -side[1], -side[2])
	return side, front


def _spow(x, e):
	"부호 유지 거듭제곱. 단면을 네모지게 할 때. cos(90도) 같은 1e-17 짜리는 0 으로"
	if e == 1:
		return x
	if -1e-9 < x < 1e-9:
		return 0.0
	return (x if x >= 0 else -x) ** e * (1 if x >= 0 else -1)


def _inward(rings, centers):
	"첫 번째 멀쩡한 사각형의 법선이 안쪽을 향하는지 (그러면 삼각형 방향을 뒤집는다)"
	n = len(rings)
	seg = len(rings[0])
	for i in range(n - 1):
		for j in range(seg):
			p00 = rings[i][j]
			p10 = rings[i][(j + 1) % seg]
			p11 = rings[i + 1][(j + 1) % seg]
			ax, ay, az = p10[0] - p00[0], p10[1] - p00[1], p10[2] - p00[2]
			bx, by, bz = p11[0] - p00[0], p11[1] - p00[1], p11[2] - p00[2]
			nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
			if nx * nx + ny * ny + nz * nz < 1e-18:
				continue
			c = centers[i]
			rx, ry, rz = p00[0] - c[0], p00[1] - c[1], p00[2] - c[2]
			return nx * rx + ny * ry + nz * rz < 0
	return False


def _plain(v):
	"튜플/리스트 구분 없이 비교하려고"
	if isinstance(v, (list, tuple)):
		return [_plain(x) for x in v]
	return v


if __name__ == '__main__':
	from body import Body
	body = Body()
	t = Tube('spine', 0.05, 1.0, ease=0.03)
	print(t.counts(body), t.counts(body, 2))
	m = t.build(body)
	print('verts', len(m['position']) // 3, 'tris', len(m['index']) // 3, 'lines', len(m['line']) // 2)
	print(t.to_dict())
