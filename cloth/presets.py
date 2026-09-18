"""기본 옷 모양. 인자 몇 개 바꿔서 분화시킨다. 결과는 Garment 이고, .pieces 를 더 손볼 수 있다.

	shirt()                                   # 반팔 티셔츠
	shirt(sleeve=1.0, collar=0.5)             # 긴팔 + 옷깃
	shirt(sleeve=0, neck=0.1)                 # 민소매 브이넥
	pants(length=0.45)                        # 반바지
	pants(flare=0.08)                         # 나팔바지
	skirt(length=0.35)                        # 미니스커트
	skirt(length=0.8, flare=0.3, back=0.15)   # 긴 A라인, 뒤가 더 긴
	dress()                                   # 원피스 = 셔츠 + 치마

위치는 뼈 위 t (body.py 표), 길이/여유/이동은 m.
"""
from garment import Garment
from tube import Tube

BLUE = (0.2, 0.55, 0.95)
NAVY = (0.3, 0.35, 0.7)
PINK = (0.9, 0.35, 0.55)
GREEN = (0.2, 0.7, 0.45)


def shirt(hem=0.05, sleeve=0.35, neck=0.0, ease=0.03, flare=0.0, collar=0.0, square=0.0, color=BLUE):
	"""셔츠.
	hem     밑단 위치 (spine t). 0=엉덩이 0.3=허리. 음수면 엉덩이 아래로
	sleeve  소매 길이 (팔 전체=1). 0=민소매 0.35=반팔 1=긴팔
	neck    앞 목 파임 (m). 0=라운드 0.1=브이넥
	ease    몸에서 띄우는 여유 (m)
	flare   밑단에서 추가로 퍼지는 양 (m)
	collar  옷깃 높이 (목 전체=1). 0=없음
	square  단면 각짐 0~1
	"""
	g = Garment('shirt')
	body_ease = [(0, ease + flare), (0.6, ease), (1, ease)] if flare else ease
	end_edge = [(0, -neck), (0.12, 0), (0.88, 0)] if neck else None
	g.add(Tube('spine', hem, 1.0, ease=body_ease, end_edge=end_edge, square=square, color=color))
	if sleeve > 0:
		g.add(Tube('arm.L', -0.05, sleeve, ease=ease, color=color))
		g.add(Tube('arm.R', -0.05, sleeve, ease=ease, color=color))
	if collar > 0:
		g.add(Tube('neck', 0.0, collar, ease=ease * 0.5, color=color))
	return g


def pants(length=1.0, ease=0.02, flare=0.0, waist=0.3, color=NAVY):
	"""바지.
	length  다리 길이 (다리 전체=1). 0.45=반바지 1=긴바지
	ease    여유 (m)
	flare   밑단에서 추가로 퍼지는 양 (m). 나팔바지
	waist   허리 위치 (spine t). 0.3=허리
	"""
	g = Garment('pants')
	g.add(Tube('spine', -0.1, waist, ease=ease, color=color))   # 엉덩이 통: 가랑이(-0.1)부터 허리까지
	leg_ease = [(0, ease), (0.5, ease), (1, ease + flare)] if flare else ease
	for side in ('L', 'R'):
		g.add(Tube('leg.' + side, 0.0, length, ease=leg_ease, color=color))
	return g


def skirt(length=0.5, ease=0.02, flare=0.15, waist=0.3, back=0.0, color=PINK):
	"""치마.
	length  길이 (골반->바닥 = 1). 0.35=미니 0.5=무릎 0.9=발목
	ease    여유 (m)
	flare   밑단에서 퍼지는 양 (m). 0=일자(H라인) 0.15=A라인 0.3=플레어
	waist   허리 위치 (spine t)
	back    뒤를 더 길게 (m)
	"""
	g = Garment('skirt')
	g.add(Tube('spine', 0.0, waist, ease=ease, color=color))
	end_edge = [(0, 0), (0.5, back)] if back else None
	g.add(Tube('down', 0.0, length, ease=[(0, ease), (1, ease + flare)], end_edge=end_edge, color=color))
	return g


def dress(sleeve=0.35, neck=0.05, length=0.6, flare=0.25, ease=0.03, color=GREEN):
	"원피스 = 셔츠(밑단 골반) + 아래로 퍼지는 치마"
	g = Garment('dress')
	g.add(shirt(hem=0.0, sleeve=sleeve, neck=neck, ease=ease, color=color))
	g.add(Tube('down', 0.0, length, ease=[(0, ease), (1, ease + flare)], color=color))
	return g
