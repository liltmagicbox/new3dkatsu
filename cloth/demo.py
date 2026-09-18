"""샘플 옷을 만들어 samples/*.json 과 ../screenshots/cloth_*.png 로 저장한다.

	cd cloth
	python3 demo.py
"""
import os
from body import Body
from garment import Garment, mesh_info
from tube import Tube
from presets import shirt, pants, skirt, dress
from draw import draw, draw_row

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(HERE, 'samples')
SHOTS = os.path.join(HERE, '..', 'screenshots')

body = Body()

#=== 1. 기본형에서 인자만 바꿔 분화
samples = [
	('tshirt', shirt()),
	('shirt_long_collar', shirt(sleeve=1.0, collar=0.5, hem=0.0, square=0.3)),
	('tank_vneck', shirt(sleeve=0.0, neck=0.1, ease=0.02)),
	('blouse_flare', shirt(sleeve=0.6, flare=0.08, hem=-0.15)),
	('shorts', pants(length=0.45)),
	('pants_flare', pants(flare=0.08)),
	('skirt_mini', skirt(length=0.35, flare=0.05)),
	('skirt_aline', skirt(length=0.55, flare=0.2)),
	('skirt_long_hilo', skirt(length=0.85, flare=0.3, back=0.12)),
	('dress', dress()),
]

#=== 2. 조각을 코드로 직접 엮어서 모양 완성
custom = Garment('custom').add(
	# 몸통: 엉덩이 아래(-0.1)부터 목까지. 밑단 10cm 여유 -> 허리부터 3cm. 앞 목 6cm 파임. 단면 살짝 각지게
	Tube('spine', -0.1, 1.0, ease=[(0, 0.10), (0.4, 0.03), (1, 0.03)], end_edge=[(0, -0.06), (0.15, 0), (0.85, 0)], square=0.3),
	# 소매: 끝으로 갈수록 벌어짐
	Tube('arm.L', -0.05, 0.9, ease=[(0, 0.02), (1, 0.06)]),
	Tube('arm.R', -0.05, 0.9, ease=[(0, 0.02), (1, 0.06)]),
	# 옷깃
	Tube('neck', 0.0, 0.6, ease=0.015),
)
samples.append(('custom', custom))

#=== 3. 옷 여러 벌 겹치기
samples.append(('outfit', shirt() + pants()))

if __name__ == '__main__':
	os.makedirs(SAMPLES, exist_ok=True)
	for name, g in samples:
		path = g.save(os.path.join(SAMPLES, name + '.json'))
		mesh = g.build(body)
		warn = g.check(body)
		draw(mesh, os.path.join(SHOTS, 'cloth_' + name + '.png'), body=body)
		print(f'{name:18s} json {os.path.getsize(path):5d} B   {mesh_info(mesh)}   {"  ".join(warn)}')

	#=== 4. 복잡도 조절: 같은 옷, detail 0.5 / 1 / 2
	meshes = [shirt().build(body, detail=d) for d in (0.5, 1.0, 2.0)]
	draw_row(meshes, os.path.join(SHOTS, 'cloth_detail.png'), body=body)
	print('detail 0.5/1/2:', ' | '.join(mesh_info(m) for m in meshes))

	#=== 5. 같은 옷(JSON), 다른 몸: 팔을 더 벌린 포즈 / 작고 통통한 체형. 옷은 뼈를 따라간다
	g = shirt(sleeve=1.0) + pants()
	bodies = [body, Body(arm_angle=75), Body(height=1.4, thick=1.3, arm_angle=15)]
	draw_row([g.build(b) for b in bodies], os.path.join(SHOTS, 'cloth_pose.png'), body=bodies, view='front')

	#=== 6. 카탈로그 한 장
	draw_row([g.build(body) for _, g in samples], os.path.join(SHOTS, 'cloth_catalog.png'), body=body, size=200)
	print('saved to', os.path.abspath(SHOTS))
