"""곡선 도구. 키포인트 몇 개 -> 부드러운 함수.

	from curve import smooth, bezier

	f = smooth([(0, 0.30), (0.5, 0.25), (1, 0.35)])   # (t, 값) 리스트
	f(0.5)    # 0.25      키포인트는 정확히 지난다
	f(0.25)   # 0.27..    사이는 부드럽게, 넘치지 않게 잇는다 (monotone cubic)

	p = bezier((0,0), (0,1), (1,1), (1,0), 0.5)       # 3차 베지어 한 점. 숫자/2d/3d 다 됨

값은 숫자든 튜플이든 된다.  smooth([(0,(0.1,0.2)), (1,(0.3,0.1))])(0.5) -> (0.2, 0.15)
loop=True 면 t=0 과 t=1 이 이어진다 (링 둘레 방향 곡선용).
키포인트 곡선은 구간마다 3차 베지어로 바꿔서 계산한다.
"""
from bisect import bisect_right

NUMBER = (int, float)


def lerp(a, b, u):
	"a 에서 b 로 u(0~1) 만큼. 숫자든 튜플이든."
	if isinstance(a, NUMBER):
		return a + (b - a) * u
	return tuple(x + (y - x) * u for x, y in zip(a, b))


def bezier(p0, p1, p2, p3, u):
	"3차 베지어. u=0 -> p0, u=1 -> p3. p1, p2 는 당기는 점."
	v = 1 - u
	w0 = v * v * v
	w1 = 3 * v * v * u
	w2 = 3 * v * u * u
	w3 = u * u * u
	if isinstance(p0, NUMBER):
		return w0 * p0 + w1 * p1 + w2 * p2 + w3 * p3
	return tuple(w0 * a + w1 * b + w2 * c + w3 * d for a, b, c, d in zip(p0, p1, p2, p3))


def bezier_points(p0, p1, p2, p3, n=16):
	"베지어 위의 점 n 개 (선 그리기용)"
	return [bezier(p0, p1, p2, p3, i / (n - 1)) for i in range(n)]


def smooth(keypoints, loop=False):
	"""키포인트 [(t, 값), ...] 를 부드럽게 잇는 함수 f(t) 를 만든다.

	- 키포인트는 정확히 지난다.
	- 키포인트 사이에서 값이 넘치지(overshoot) 않는다. 어깨->목 처럼 급하게 줄어도 튀지 않음.
	- 범위 밖 t 는 양 끝 값으로 고정. loop=True 면 주기 1 로 반복.
	"""
	pts = list(keypoints)
	if not pts:
		raise ValueError('키포인트가 비어 있음')
	scalar = isinstance(pts[0][1], NUMBER)
	pts = sorted(((float(t), _tup(v)) for t, v in pts), key=lambda p: p[0])
	out = (lambda v: v[0]) if scalar else (lambda v: tuple(v))

	if len(pts) == 1:
		value = out(pts[0][1])
		return lambda t: value

	ts = [p[0] for p in pts]
	vs = [p[1] for p in pts]
	for k in range(len(ts) - 1):
		if ts[k + 1] - ts[k] < 1e-12:
			raise ValueError(f'같은 t 가 두 번 있음: t={ts[k]}')
	if loop:
		ts.append(ts[0] + 1.0)
		vs.append(vs[0])
	dim = len(vs[0])
	m = _slopes(ts, vs, loop)
	t_first, t_last = ts[0], ts[-1]

	def f(t):
		if loop:
			t = t_first + (t - t_first) % 1.0
		if t <= t_first:
			return out(vs[0])
		if t >= t_last:
			return out(vs[-1])
		k = bisect_right(ts, t) - 1
		h = ts[k + 1] - ts[k]
		u = (t - ts[k]) / h
		res = []
		for c in range(dim):
			b0 = vs[k][c]
			b3 = vs[k + 1][c]
			b1 = b0 + m[k][c] * h / 3
			b2 = b3 - m[k + 1][c] * h / 3
			res.append(bezier(b0, b1, b2, b3, u))
		return out(res)

	f.keypoints = keypoints
	return f


def as_curve(x, loop=False):
	"""숫자 / 키포인트 리스트 / 함수 -> 함수.  Tube 인자를 받을 때 쓴다.
	0.02            -> 늘 0.02
	[(0,0.02),(1,0.1)] -> smooth 곡선
	(0.1, 0.2)      -> 늘 (0.1, 0.2)
	f               -> f 그대로
	"""
	if callable(x):
		return x
	if isinstance(x, NUMBER):
		return lambda t: x
	seq = list(x)
	if seq and isinstance(seq[0], (list, tuple)):
		return smooth(seq, loop)
	const = tuple(seq)
	return lambda t: const


#=== 내부

def _tup(v):
	if isinstance(v, NUMBER):
		return (float(v),)
	return tuple(float(x) for x in v)


def _slopes(ts, vs, loop):
	"""각 키포인트의 기울기 (Fritsch-Carlson, 값이 넘치지 않는 3차 곡선).
	loop 면 양 끝을 서로의 이웃으로 삼는다."""
	if loop:
		ts = [ts[-2] - 1.0] + ts + [ts[1] + 1.0]
		vs = [vs[-2]] + vs + [vs[1]]
	n = len(ts)
	dim = len(vs[0])
	h = [ts[k + 1] - ts[k] for k in range(n - 1)]
	d = [tuple((vs[k + 1][c] - vs[k][c]) / h[k] for c in range(dim)) for k in range(n - 1)]
	m = [[0.0] * dim for _ in range(n)]
	if n == 2:
		for c in range(dim):
			m[0][c] = m[1][c] = d[0][c]
		return m
	for k in range(1, n - 1):
		for c in range(dim):
			a, b = d[k - 1][c], d[k][c]
			if a * b <= 0:
				m[k][c] = 0.0
			else:
				w1 = 2 * h[k] + h[k - 1]
				w2 = h[k] + 2 * h[k - 1]
				m[k][c] = (w1 + w2) / (w1 / a + w2 / b)
	if loop:
		return m[1:-1]
	for c in range(dim):
		m[0][c] = _end_slope(h[0], h[1], d[0][c], d[1][c])
		m[n - 1][c] = _end_slope(h[n - 2], h[n - 3], d[n - 2][c], d[n - 3][c])
	return m


def _end_slope(h0, h1, d0, d1):
	m = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
	if m * d0 <= 0:
		return 0.0
	if d0 * d1 <= 0 and abs(m) > abs(3 * d0):
		return 3 * d0
	return m


if __name__ == '__main__':
	f = smooth([(0, 0.30), (0.5, 0.25), (1, 0.35)])
	for i in range(11):
		t = i / 10
		print(f'{t:.1f} {f(t):.4f}')
	g = smooth([(0, 0.0), (0.5, 1.0)], loop=True)
	print([round(g(i / 8), 3) for i in range(9)])
