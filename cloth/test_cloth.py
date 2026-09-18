"""간단 테스트.  python3 test_cloth.py  (pytest 도 됨)"""
import os
import json
import struct
import tempfile
from curve import smooth, bezier, as_curve
from body import Body
from tube import Tube
from garment import Garment, load, merge
from presets import shirt, pants, skirt, dress
from draw import draw, draw_row


def test_smooth_passes_keypoints_and_stays_between():
	keys = [(0, 0.3), (0.5, 0.25), (1, 0.35)]
	f = smooth(keys)
	for t, v in keys:
		assert abs(f(t) - v) < 1e-12
	for i in range(101):
		t = i / 100
		assert 0.25 - 1e-9 <= f(t) <= 0.35 + 1e-9      # 넘치지 않음
	assert f(-1) == 0.3 and f(2) == 0.35                   # 범위 밖은 끝값
	g = smooth([(0, (0.1, 0.2)), (1, (0.3, 0.1))])         # 튜플 값
	assert all(abs(a - b) < 1e-12 for a, b in zip(g(0.5), (0.2, 0.15)))
	assert smooth([(0.3, 7)])(0.9) == 7                    # 점 하나면 상수


def test_smooth_loop_is_periodic_and_symmetric():
	f = smooth([(0, 0.0), (0.5, 1.0)], loop=True)
	assert abs(f(0) - f(1)) < 1e-12 and abs(f(0.25) - f(0.75)) < 1e-12
	assert abs(f(1.3) - f(0.3)) < 1e-12 and abs(f(-0.2) - f(0.8)) < 1e-12


def test_bezier_and_as_curve():
	assert bezier(0, 1, 2, 3, 0) == 0 and bezier(0, 1, 2, 3, 1) == 3
	assert bezier((0, 0), (0, 1), (1, 1), (1, 0), 0.5) == (0.5, 0.75)
	assert as_curve(0.02)(0.7) == 0.02
	assert as_curve((0.1, 0.2))(0.7) == (0.1, 0.2)
	assert abs(as_curve([(0, 0), (1, 1)])(0.5) - 0.5) < 1e-12


def test_body_bones_and_chain():
	body = Body()
	head, tail = body.bone('upper_arm.L')
	assert body.point('upper_arm.L', 0) == head and body.point('upper_arm.L', 1) == tail
	assert abs(body.length('arm.L') - body.length('upper_arm.L') - body.length('forearm.L')) < 1e-12
	assert body.point('arm.L', 1) == body.joints['wrist.L']
	assert body.where('arm.L', 0.99)[0] == 'forearm.L'
	assert body.radius('spine', 0) == body.radius('spine', -0.5)       # 범위 밖은 끝값
	assert body.point('down', 1) == (0, 0, 0)
	rl = body.radius('thigh.L', 0.5)
	rr = body.radius('thigh.R', 0.5)
	assert rl == rr
	big = Body(height=1.7, thick=1.5)
	assert abs(big.radius('spine', 0)[0] - 1.5 * body.radius('spine', 0)[0]) < 1e-12
	try:
		body.chain('nose')
		assert False
	except KeyError:
		pass


def test_tube_counts_and_detail():
	body = Body()
	t = Tube('spine', 0.0, 1.0, spacing=0.05, segments=10)
	n, seg = t.counts(body)
	assert seg == 10 and n == round(body.length('spine') / 0.05) + 1
	n2, seg2 = t.counts(body, 2)
	assert seg2 == 20 and n2 > n
	n3, seg3 = Tube('spine', rings=4, segments=5).counts(body, 0.1)
	assert n3 == 2 and seg3 == 3                       # 최소 링 2, 점 3
	m = t.build(body)
	assert len(m['position']) == n * seg * 3
	assert len(m['index']) == (n - 1) * seg * 6
	assert len(m['line']) == (n * seg + (n - 1) * seg) * 2
	assert max(m['index']) < n * seg and max(m['line']) < n * seg


def _normals_outward(tube, body):
	rings, centers = tube.make_rings(body)
	seg = len(rings[0])
	m = tube.build(body)
	pos = m['position']
	idx = m['index']
	bad = 0
	for k in range(0, len(idx), 3):
		a, b, c = idx[k], idx[k + 1], idx[k + 2]
		pa = pos[a * 3:a * 3 + 3]
		pb = pos[b * 3:b * 3 + 3]
		pc = pos[c * 3:c * 3 + 3]
		e1 = [pb[i] - pa[i] for i in range(3)]
		e2 = [pc[i] - pa[i] for i in range(3)]
		n = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
		cen = centers[a // seg]
		r = [(pa[i] + pb[i] + pc[i]) / 3 - cen[i] for i in range(3)]
		if sum(n[i] * r[i] for i in range(3)) <= 0:
			bad += 1
	return 1 - bad / (len(idx) // 3)


def test_tube_normals_point_outward():
	body = Body()
	assert _normals_outward(Tube('spine', 0.0, 1.0), body) == 1              # 위로 가는 뼈
	assert _normals_outward(Tube('down', 0.0, 0.5, ease=[(0, 0.02), (1, 0.2)]), body) == 1  # 아래로 가는 뼈
	assert _normals_outward(Tube('spine', 1.0, 0.0), body) == 1              # 거꾸로
	assert _normals_outward(Tube('arm.L', -0.05, 0.9), body) == 1            # 체인, 비스듬한 뼈
	assert _normals_outward(Tube('spine', 0.05, 1.0, square=0.5), body) == 1
	vneck = [(0, -0.1), (0.12, 0), (0.88, 0)]
	assert _normals_outward(Tube('spine', 0.05, 1.0, end_edge=vneck), body) == 1
	# 목 파임 옆 사각형은 비틀려서 삼각형 한둘이 안쪽을 볼 수 있다 (격자에 목선을 낸 한계)
	assert _normals_outward(Tube('spine', 0.05, 1.0, end_edge=vneck, square=0.5), body) > 0.99


def test_edge_shift_moves_only_that_side():
	body = Body()
	t = Tube('spine', 0.0, 1.0, end_edge=[(0, -0.1), (0.12, 0), (0.88, 0)])
	rings, centers = t.make_rings(body)
	top = rings[-1]
	front = top[0]
	back = top[len(top) // 2]
	assert back[1] - front[1] > 0.09                 # 앞이 10cm 가까이 내려감
	assert abs(rings[0][0][1] - rings[0][len(top) // 2][1]) < 1e-9   # 아래는 그대로


def test_width_override_and_square():
	body = Body()
	rings, centers = Tube('spine', 0.0, 1.0, width=0.3, rings=2).make_rings(body)
	p = rings[0][0]
	assert abs(p[2] - centers[0][2] - 0.3) < 1e-9    # depth 안 주면 width 와 같음 (앞점 z = 0.3)
	rings, centers = Tube('spine', 0.0, 1.0, width=0.3, depth=0.1, rings=2, segments=4).make_rings(body)
	assert abs(rings[0][0][2] - centers[0][2] - 0.1) < 1e-9 and abs(rings[0][1][0] - centers[0][0] - 0.3) < 1e-9
	round_ = Tube('spine', 0, 1, width=0.3, rings=2, segments=8).make_rings(body)[0][0]
	square = Tube('spine', 0, 1, width=0.3, rings=2, segments=8, square=1).make_rings(body)[0][0]
	for p, q in ((square[0], round_[0]), (square[2], round_[2])):            # 앞점, 옆점은 그대로
		assert all(abs(a - b) < 1e-9 for a, b in zip(p, q))
	assert square[1][0] > round_[1][0] and square[1][2] > round_[1][2]       # 대각선 점은 더 바깥 (네모짐)


def test_garment_json_roundtrip_and_merge():
	body = Body()
	g = Garment('shirt').add(Tube('spine', 0.05, 1.0, ease=[(0, 0.05), (1, 0.03)], end_edge=[(0, -0.1), (0.12, 0), (0.88, 0)]),
		Tube('arm.L', -0.05, 0.4, color=(1, 0, 0)))
	with tempfile.TemporaryDirectory() as d:
		path = g.save(os.path.join(d, 'shirt.json'))
		g2 = load(path)
		assert os.path.getsize(path) < 600
	assert json.dumps(g.to_dict(), sort_keys=True) == json.dumps(g2.to_dict(), sort_keys=True)
	m1, m2 = g.build(body), g2.build(body)
	assert m1['position'] == m2['position'] and m1['index'] == m2['index']
	assert 'ease' not in Tube('spine').to_dict()      # 기본값은 안 씀
	parts = [p.build(body) for p in g.pieces]
	m = merge(parts)
	n0 = len(parts[0]['position']) // 3
	assert len(m['position']) == len(parts[0]['position']) + len(parts[1]['position'])
	assert m['index'][len(parts[0]['index'])] == parts[1]['index'][0] + n0
	assert m['color'][-3:] == [1, 0, 0]
	outfit = shirt() + pants()
	assert len(outfit.pieces) == len(shirt().pieces) + len(pants().pieces)


def test_check_finds_problems():
	body = Body()
	assert Garment('ok').add(Tube('spine', 0.05, 1.0, ease=0.03)).check(body) == []
	warn = Garment('bad').add(Tube('spine', 0, 1, width=0.1), Tube('nose'), Tube('spine', 0.5, 0.5), Tube('spine', segments=2)).check(body)
	assert len(warn) == 4
	assert '파고듦' in warn[0] and '뼈 없음' in warn[1] and 'start 와 end' in warn[2] and 'segments' in warn[3]
	for g in (shirt(), shirt(sleeve=1, collar=0.5, neck=0.1, flare=0.1), pants(), pants(length=0.4, flare=0.1), skirt(), skirt(back=0.2), dress()):
		assert g.check(body) == [], g


def test_draw_writes_png():
	body = Body()
	mesh = shirt().build(body, detail=0.5)
	with tempfile.TemporaryDirectory() as d:
		path = draw(mesh, os.path.join(d, 'a.png'), body=body, size=100)
		with open(path, 'rb') as f:
			data = f.read()
		assert data[:8] == b'\x89PNG\r\n\x1a\n'
		w, h = struct.unpack('>II', data[16:24])
		assert (w, h) == (300, 150)
		path = draw_row([mesh, mesh], os.path.join(d, 'b.png'), body=[body, Body(height=1.5)], view='front', size=50)
		with open(path, 'rb') as f:
			assert struct.unpack('>II', f.read()[16:24]) == (100, 75)


if __name__ == '__main__':
	import sys
	tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith('test_') and callable(v)]
	failed = 0
	for name, fn in tests:
		try:
			fn()
			print('ok  ', name)
		except Exception as e:
			failed += 1
			print('FAIL', name, repr(e))
	print(f'{len(tests) - failed}/{len(tests)} passed')
	sys.exit(1 if failed else 0)
