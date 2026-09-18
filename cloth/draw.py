"""선으로 그려서 PNG 로 저장. 외부 라이브러리 없음 (zlib 만).

	draw(mesh, 'shirt.png', body=body)                   # 앞 / 옆 / 비스듬히 세 칸
	draw(mesh, 'a.png', body=body, views=('front',))     # 한 칸만
	draw_row([mesh1, mesh2], 'compare.png', body=body)   # 여러 메시를 한 줄로 (비교용)

mesh 는 build() 결과 dict: 'position' (x,y,z 평평한 리스트), 'line' (점 번호 쌍), 'color' (r,g,b 0~1)
멀리 있는 선은 연하게 그려서 앞뒤를 알 수 있게 한다.
"""
import zlib
import struct
from math import cos, sin, radians

VIEWS = {
	'front': (0, 0),
	'side': (90, 0),
	'back': (180, 0),
	'iso': (35, 20),
	'top': (0, 90),
}
GRAY_BODY = (215, 215, 215)
GRAY_BONE = (150, 150, 150)
GRAY_JOINT = (90, 90, 90)
DEFAULT_COLOR = (0.2, 0.55, 0.95)


def write_png(path, width, height, rgb):
	"rgb: bytes/bytearray, 한 픽셀 3바이트, 왼쪽 위부터 가로로"
	def chunk(tag, data):
		return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
	stride = width * 3
	raw = b''.join(b'\x00' + bytes(rgb[y * stride:(y + 1) * stride]) for y in range(height))
	png = b'\x89PNG\r\n\x1a\n'
	png += chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
	png += chunk(b'IDAT', zlib.compress(raw, 9))
	png += chunk(b'IEND', b'')
	with open(path, 'wb') as f:
		f.write(png)
	return path


class Canvas:
	"픽셀 버퍼. line / dot / save"
	def __init__(self, width, height, bg=(255, 255, 255)):
		self.width = width
		self.height = height
		self.px = bytearray(bytes(bg) * (width * height))

	def set(self, x, y, color):
		if 0 <= x < self.width and 0 <= y < self.height:
			i = (y * self.width + x) * 3
			self.px[i] = color[0]
			self.px[i + 1] = color[1]
			self.px[i + 2] = color[2]

	def line(self, x0, y0, x1, y1, color):
		dx = x1 - x0
		dy = y1 - y0
		steps = int(max(abs(dx), abs(dy))) + 1
		for s in range(steps + 1):
			u = s / steps
			self.set(int(round(x0 + dx * u)), int(round(y0 + dy * u)), color)

	def dot(self, x, y, color, r=2):
		x = int(round(x))
		y = int(round(y))
		for i in range(-r, r + 1):
			for j in range(-r, r + 1):
				if i * i + j * j <= r * r:
					self.set(x + i, y + j, color)

	def save(self, path):
		return write_png(path, self.width, self.height, self.px)


def draw(mesh, path, body=None, views=('front', 'side', 'iso'), size=420, shade=True, bg=(255, 255, 255)):
	"메시 하나를 여러 방향에서. views: front side back iso top"
	return _panels([(mesh, body, v) for v in views], path, size, shade, bg)


def draw_row(meshes, path, body=None, view='iso', size=420, shade=True, bg=(255, 255, 255)):
	"메시 여러 개를 같은 방향에서 나란히. body 는 하나 또는 메시마다 하나씩 리스트"
	bodies = list(body) if isinstance(body, (list, tuple)) else [body] * len(meshes)
	return _panels([(m, b, view) for m, b in zip(meshes, bodies)], path, size, shade, bg)


#=== 내부

def _panels(panels, path, size, shade, bg):
	pw = size
	ph = int(size * 1.5)
	margin = size * 0.06
	canvas = Canvas(pw * len(panels), ph, bg)
	extent = 0.0
	for mesh, body, view in panels:
		pts = _points(mesh)
		if body:
			pts = pts + _points(body.mesh(0.5))
		extent = max(extent, _extent(pts))
	scale = (ph - 2 * margin) / extent if extent > 0 else 1.0
	for k, (mesh, body, view) in enumerate(panels):
		_panel(canvas, k * pw, pw, ph, mesh, body, view, scale, shade, bg)
	return canvas.save(path)


def _panel(canvas, ox, pw, ph, mesh, body, view, scale, shade, bg):
	yaw, pitch = VIEWS[view]
	gpts = [_rotate(p, yaw, pitch) for p in _points(mesh)]
	bmesh = body.mesh(0.5) if body else None
	bpts = [_rotate(p, yaw, pitch) for p in _points(bmesh)] if body else []
	allp = gpts + bpts
	if not allp:
		return
	xs = [p[0] for p in allp]
	ys = [p[1] for p in allp]
	cx = (min(xs) + max(xs)) / 2
	cy = (min(ys) + max(ys)) / 2

	def screen(p):
		return ox + pw / 2 + (p[0] - cx) * scale, ph / 2 - (p[1] - cy) * scale

	if body:
		for i, j in _lines(bmesh):
			canvas.line(*screen(bpts[i]), *screen(bpts[j]), GRAY_BODY)
		for a, b in body.bone_lines():
			x0, y0 = screen(_rotate(a, yaw, pitch))
			x1, y1 = screen(_rotate(b, yaw, pitch))
			canvas.line(x0, y0, x1, y1, GRAY_BONE)
			canvas.line(x0 + 1, y0, x1 + 1, y1, GRAY_BONE)
		for name, j in body.joints.items():
			if name != 'floor':
				canvas.dot(*screen(_rotate(j, yaw, pitch)), GRAY_JOINT)

	lines = _lines(mesh)
	colors = _colors(mesh)
	if not gpts or not lines:
		return
	zs = [p[2] for p in gpts]
	zmin = min(zs)
	zrange = (max(zs) - zmin) or 1.0
	order = sorted(range(len(lines)), key=lambda n: gpts[lines[n][0]][2] + gpts[lines[n][1]][2])
	for n in order:
		i, j = lines[n]
		c = [(colors[i][k] + colors[j][k]) / 2 for k in range(3)]
		if shade:
			f = 0.25 + 0.75 * ((gpts[i][2] + gpts[j][2]) / 2 - zmin) / zrange
			c = [bg[k] + (c[k] - bg[k]) * f for k in range(3)]
		canvas.line(*screen(gpts[i]), *screen(gpts[j]), tuple(int(v) for v in c))


def _rotate(p, yaw, pitch):
	"물체를 y축으로 yaw, x축으로 pitch 만큼 돌린다. 화면 x 오른쪽, y 위, z 보는 사람 쪽"
	x, y, z = p
	cy, sy = cos(radians(yaw)), sin(radians(yaw))
	cp, sp = cos(radians(pitch)), sin(radians(pitch))
	x, z = x * cy + z * sy, -x * sy + z * cy
	y, z = y * cp - z * sp, y * sp + z * cp
	return x, y, z


def _points(mesh):
	pos = mesh['position']
	return [(pos[i], pos[i + 1], pos[i + 2]) for i in range(0, len(pos), 3)]


def _lines(mesh):
	if 'line' in mesh:
		ln = mesh['line']
		return [(ln[i], ln[i + 1]) for i in range(0, len(ln), 2)]
	idx = mesh.get('index', [])
	edges = set()
	for i in range(0, len(idx), 3):
		a, b, c = idx[i], idx[i + 1], idx[i + 2]
		for e in ((a, b), (b, c), (c, a)):
			edges.add((min(e), max(e)))
	return sorted(edges)


def _colors(mesh):
	n = len(mesh['position']) // 3
	col = mesh.get('color')
	if not col or len(col) < n * 3:
		return [tuple(int(v * 255) for v in DEFAULT_COLOR)] * n
	return [tuple(int(col[i + k] * 255) for k in range(3)) for i in range(0, n * 3, 3)]


def _extent(pts):
	if not pts:
		return 0.0
	return max(max(p[k] for p in pts) - min(p[k] for p in pts) for k in range(3))


if __name__ == '__main__':
	from body import Body
	from tube import Tube
	body = Body()
	mesh = Tube('spine', 0.05, 1.0, ease=0.03).build(body)
	print(draw(mesh, 'draw_test.png', body=body))
