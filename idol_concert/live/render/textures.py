"""one GL_TEXTURE_2D_ARRAY for every asset base-color texture (sRGB, mipmapped). bound once on unit 8.
AZDO-style: materials just carry a layer index -> no per-draw texture binds, MDI stays one call."""
import numpy as np
from OpenGL.GL import *
from live.core.gpu import _new

class TexArray:
    def __init__(s, size=1024, layers=48):
        s.size, s.cap, s.n = size, layers, 0; s.id = None; s.pending = []
    def add(s, rgba):
        "HxWx4 uint8 -> layer index (resized to size x size). call before build()"
        from PIL import Image
        if s.n >= s.cap: return None
        img = rgba if rgba.shape[:2] == (s.size, s.size) else np.asarray(Image.fromarray(rgba).resize((s.size, s.size), Image.LANCZOS))
        s.pending.append(np.ascontiguousarray(img)); s.n += 1; return s.n - 1
    def build(s):
        levels = int(np.log2(s.size)) + 1; s.id = _new(glCreateTextures, GL_TEXTURE_2D_ARRAY)
        glTextureStorage3D(s.id, levels, GL_SRGB8_ALPHA8, s.size, s.size, max(s.n, 1))   # sRGB: hardware converts to linear on sample
        for i, img in enumerate(s.pending): glTextureSubImage3D(s.id, 0, 0, 0, i, s.size, s.size, 1, GL_RGBA, GL_UNSIGNED_BYTE, img)
        if s.n: glGenerateTextureMipmap(s.id)
        glTextureParameteri(s.id, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR); glTextureParameteri(s.id, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTextureParameterf(s.id, 0x84FE, 8.0)   # GL_TEXTURE_MAX_ANISOTROPY (core in 4.6, ext everywhere)
        s.pending = []; return s
    def bind(s, unit=8): glBindTextureUnit(unit, s.id)
