"""파라미터로 만드는 3D 옷 메시. 자세한 건 README.md

	import cloth
	body = cloth.Body()
	g = cloth.shirt(sleeve=1.0)
	mesh = g.build(body)
	cloth.draw(mesh, 'shirt.png', body=body)
"""
import os
import sys
_here = os.path.dirname(os.path.abspath(__file__))
if _here not in sys.path:
	sys.path.insert(0, _here)

from curve import bezier, bezier_points, smooth, as_curve, lerp
from body import Body
from tube import Tube
from garment import Garment, merge, load, mesh_info
from presets import shirt, pants, skirt, dress
from draw import draw, draw_row, write_png, Canvas
