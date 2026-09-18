"""몸. 관절 위치 + 뼈 + 뼈 위 각 지점의 몸 두께.

	body = Body(height=1.7)
	body.point('spine', 0.5)       # 뼈 위 t=0.5 지점 (x,y,z). t=0 머리쪽 관절, t=1 꼬리쪽 관절
	body.radius('spine', 0.5)      # 그 지점 몸 반지름 (폭 반, 두께 반) m
	body.direction('arm.L', 0.3)   # 뼈 방향 (단위벡터)
	body.mesh()                    # 몸을 통으로 그린 메시 (그림 참고용)

좌표: y 위, z 앞(얼굴 방향), x 캐릭터의 왼쪽. 단위 m. 발바닥이 y=0.

뼈 이름과 t 기준점
	spine          0 골반(엉덩이)  0.3 허리  0.63 가슴  0.93 어깨선  1 목 밑
	neck           0 목 밑  1 턱
	head           0 턱  1 정수리
	upper_arm.L/R  0 어깨  1 팔꿈치
	forearm.L/R    0 팔꿈치  1 손목
	thigh.L/R      0 고관절  1 무릎
	shin.L/R       0 무릎  1 발목
	down           0 골반  1 발바닥   (골반에서 수직으로 바닥까지 내려가는 가상 뼈. 치마/원피스용)

체인 (뼈를 이어붙인 것. t 0~1 이 전체 길이)
	arm.L = upper_arm.L + forearm.L      leg.L = thigh.L + shin.L      (R 도 같음)
"""
from math import sin, cos, radians, sqrt
from curve import smooth

# 키 1.7m 기준 몸 반지름 (폭 반, 두께 반) m.  키/체형에 따라 비례해서 커진다.
RADII = {
	'spine': [(0, (0.175, 0.115)), (0.3, (0.14, 0.095)), (0.63, (0.165, 0.115)), (0.93, (0.21, 0.10)), (1, (0.065, 0.06))],
	'neck': [(0, (0.065, 0.06)), (1, (0.06, 0.06))],
	'head': [(0, (0.07, 0.08)), (0.4, (0.08, 0.10)), (1, (0.03, 0.03))],
	'upper_arm': [(0, (0.05, 0.05)), (1, (0.04, 0.04))],
	'forearm': [(0, (0.042, 0.042)), (1, (0.028, 0.028))],
	'thigh': [(0, (0.085, 0.09)), (1, (0.06, 0.06))],
	'shin': [(0, (0.06, 0.06)), (1, (0.04, 0.045))],
	'down': [(0, (0.175, 0.115)), (1, (0.175, 0.115))],
}

CHAINS = {
	'arm.L': ['upper_arm.L', 'forearm.L'],
	'arm.R': ['upper_arm.R', 'forearm.R'],
	'leg.L': ['thigh.L', 'shin.L'],
	'leg.R': ['thigh.R', 'shin.R'],
}


class Body:
	"""height 키(m). arm_angle 팔을 몸에서 벌린 각도(도, 0=차렷 90=T). leg_spread 다리 벌림(도). thick 체형(1=보통)."""
	def __init__(self, height=1.7, arm_angle=30, leg_spread=4, thick=1.0):
		self.height = height
		H = height
		a = radians(arm_angle)
		b = radians(leg_spread)
		J = {
			'pelvis': (0.0, 0.53 * H, 0.0),
			'neck': (0.0, 0.83 * H, 0.0),
			'chin': (0.0, 0.875 * H, 0.0),
			'top': (0.0, 1.0 * H, 0.0),
			'floor': (0.0, 0.0, 0.0),
		}
		for side, sign in (('L', 1), ('R', -1)):
			shoulder = (sign * 0.115 * H, 0.82 * H, 0.0)
			arm_dir = (sign * sin(a), -cos(a), 0.0)
			elbow = _add(shoulder, _mul(arm_dir, 0.19 * H))
			wrist = _add(elbow, _mul(arm_dir, 0.15 * H))
			hip = (sign * 0.05 * H, 0.52 * H, 0.0)
			leg_dir = (sign * sin(b), -cos(b), 0.0)
			knee = _add(hip, _mul(leg_dir, 0.23 * H))
			ankle = _add(knee, _mul(leg_dir, 0.24 * H))
			J['shoulder.' + side] = shoulder
			J['elbow.' + side] = elbow
			J['wrist.' + side] = wrist
			J['hip.' + side] = hip
			J['knee.' + side] = knee
			J['ankle.' + side] = ankle
		self.joints = J

		self.bones = {
			'spine': ('pelvis', 'neck'),
			'neck': ('neck', 'chin'),
			'head': ('chin', 'top'),
			'down': ('pelvis', 'floor'),
		}
		for side in ('L', 'R'):
			self.bones['upper_arm.' + side] = ('shoulder.' + side, 'elbow.' + side)
			self.bones['forearm.' + side] = ('elbow.' + side, 'wrist.' + side)
			self.bones['thigh.' + side] = ('hip.' + side, 'knee.' + side)
			self.bones['shin.' + side] = ('knee.' + side, 'ankle.' + side)

		s = H / 1.7 * thick
		self.radii = {}
		self._radius = {}
		for name in self.bones:
			base = name.split('.')[0]
			keys = [(t, (w * s, d * s)) for t, (w, d) in RADII[base]]
			self.radii[name] = keys
			self._radius[name] = smooth(keys)
		self._mesh_cache = {}

	#=== 뼈 찾기
	def chain(self, bone):
		"뼈 이름 / 체인 이름 / 뼈 이름 리스트 -> 뼈 이름 리스트"
		if isinstance(bone, str):
			if bone in self.bones:
				return [bone]
			if bone in CHAINS:
				return list(CHAINS[bone])
			raise KeyError(f"뼈 없음: '{bone}'. 있는 뼈: {list(self.bones)} 체인: {list(CHAINS)}")
		return list(bone)

	def bone(self, name):
		"뼈 이름 -> (머리 관절 xyz, 꼬리 관절 xyz)"
		head, tail = self.bones[name]
		return self.joints[head], self.joints[tail]

	def points(self, bone):
		"체인을 이루는 관절 위치 리스트 (머리부터 꼬리까지)"
		names = self.chain(bone)
		pts = [self.joints[self.bones[names[0]][0]]]
		for name in names:
			pts.append(self.joints[self.bones[name][1]])
		return pts

	def _segments(self, bone):
		"[(시작점, 방향단위벡터, 길이, 누적시작길이), ...]"
		pts = self.points(bone)
		segs = []
		acc = 0.0
		for k in range(len(pts) - 1):
			d = _sub(pts[k + 1], pts[k])
			length = _len(d)
			segs.append((pts[k], _mul(d, 1 / length), length, acc))
			acc += length
		return segs

	def length(self, bone):
		"뼈(체인) 전체 길이 m"
		return sum(seg[2] for seg in self._segments(bone))

	#=== 뼈 위의 지점
	def point(self, bone, t):
		"뼈 위 t 지점 xyz. t 가 0~1 밖이면 뼈를 곧게 연장한 위치."
		segs = self._segments(bone)
		L = segs[-1][3] + segs[-1][2]
		s = t * L
		for start, d, length, acc in segs:
			if s <= acc + length:
				return _add(start, _mul(d, s - acc))
		start, d, length, acc = segs[-1]
		return _add(start, _mul(d, s - acc))

	def direction(self, bone, t, eps=0.02):
		"뼈 위 t 지점의 방향 (단위벡터). 체인 관절 근처는 양쪽 뼈 방향을 섞는다."
		d = _sub(self.point(bone, t + eps), self.point(bone, t - eps))
		return _mul(d, 1 / _len(d))

	def where(self, bone, t):
		"체인 위 t -> (뼈 이름, 그 뼈 안에서의 t 0~1)"
		names = self.chain(bone)
		segs = self._segments(names)
		L = segs[-1][3] + segs[-1][2]
		s = t * L
		for name, (start, d, length, acc) in zip(names, segs):
			if s <= acc + length:
				return name, max(0.0, (s - acc) / length)
		start, d, length, acc = segs[-1]
		return names[-1], min(1.0, (s - acc) / length)

	def radius(self, bone, t):
		"뼈 위 t 지점 몸 반지름 (폭 반, 두께 반) m. 범위 밖은 끝값."
		name, local = self.where(bone, t)
		return self._radius[name](local)

	#=== 그리기용
	def bone_lines(self):
		"[(머리 xyz, 꼬리 xyz), ...] 가상 뼈(down) 제외"
		return [self.bone(name) for name in self.bones if name != 'down']

	def mesh(self, detail=1.0):
		"몸 전체를 통(Tube)으로 만든 메시. 옷 그림의 배경으로 쓴다."
		if detail not in self._mesh_cache:
			from tube import Tube
			from garment import merge
			parts = []
			for name in self.bones:
				if name == 'down':
					continue
				parts.append(Tube(name, 0, 1, ease=0, segments=12, color=(0.8, 0.8, 0.8)).build(self, detail))
			self._mesh_cache[detail] = merge(parts)
		return self._mesh_cache[detail]


#=== 벡터 (튜플)
def _add(a, b):
	return (a[0] + b[0], a[1] + b[1], a[2] + b[2])

def _sub(a, b):
	return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

def _mul(a, s):
	return (a[0] * s, a[1] * s, a[2] * s)

def _len(a):
	return sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


if __name__ == '__main__':
	body = Body()
	for name in body.bones:
		head, tail = body.bone(name)
		print(f'{name:12s} {head[0]:6.3f} {head[1]:6.3f} {head[2]:6.3f} -> {tail[0]:6.3f} {tail[1]:6.3f} {tail[2]:6.3f}  r0={body.radius(name, 0)}')
	print('arm.L length', body.length('arm.L'), 'point 0.5', body.point('arm.L', 0.5), 'where 0.5', body.where('arm.L', 0.5))
	print('spine t=0.93', body.radius('spine', 0.93), 't=0.96', body.radius('spine', 0.96), 't=1.2', body.radius('spine', 1.2))
