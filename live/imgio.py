"tiny PNG writer (zlib only) so screenshots need no Pillow."
import struct, zlib, numpy as np
def save_png(path, rgb):
    "rgb: HxWx3|4 uint8, top row first"
    h, w, c = rgb.shape; raw = np.concatenate([np.zeros((h, 1), np.uint8), rgb.reshape(h, w * c)], 1).tobytes()
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, {3: 2, 4: 6}[c], 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))
