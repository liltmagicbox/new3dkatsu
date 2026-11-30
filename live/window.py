"GLFW window, GL 4.5 core context, keymap style input:  win.keymap['ESCAPE'] = lambda: ..."
import glfw
from OpenGL.GL import *

KEYS = {getattr(glfw, k): k[4:] for k in dir(glfw) if k.startswith('KEY_')}
BTNS = {glfw.MOUSE_BUTTON_LEFT: 'MOUSE_L', glfw.MOUSE_BUTTON_RIGHT: 'MOUSE_R', glfw.MOUSE_BUTTON_MIDDLE: 'MOUSE_M'}

class Window:
    def __init__(s, size=(1280, 720), title='live', visible=True, vsync=True):
        assert glfw.init(), 'glfw init failed'
        for k, v in ((glfw.CONTEXT_VERSION_MAJOR, 4), (glfw.CONTEXT_VERSION_MINOR, 5), (glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE),
                     (glfw.OPENGL_FORWARD_COMPAT, True), (glfw.VISIBLE, visible), (glfw.SAMPLES, 0)): glfw.window_hint(k, v)
        s.win = glfw.create_window(*size, title, None, None); assert s.win, 'OpenGL 4.5 core context failed (driver?)'
        glfw.make_context_current(s.win); glfw.swap_interval(1 if vsync else 0)
        s.keymap, s.held, s.dxdy, s.scroll, s._last = {}, set(), [0., 0.], 0., None
        glfw.set_key_callback(s.win, s._key); glfw.set_mouse_button_callback(s.win, s._btn)
        glfw.set_cursor_pos_callback(s.win, s._pos); glfw.set_scroll_callback(s.win, lambda w, x, y: setattr(s, 'scroll', s.scroll + y))
        print('[gl]', glGetString(GL_VERSION).decode(), '|', glGetString(GL_RENDERER).decode())
    def _press(s, name, down):
        if down: s.held.add(name); f = s.keymap.get(name); f and f()
        else: s.held.discard(name)
    def _key(s, w, key, sc, action, mods):
        if key in KEYS and action != glfw.REPEAT: s._press(KEYS[key], action == glfw.PRESS)
    def _btn(s, w, b, action, mods):
        if b in BTNS: s._press(BTNS[b], action == glfw.PRESS)
        if b == glfw.MOUSE_BUTTON_RIGHT: glfw.set_input_mode(s.win, glfw.CURSOR, glfw.CURSOR_DISABLED if action == glfw.PRESS else glfw.CURSOR_NORMAL); s._last = None
    def _pos(s, w, x, y):
        if s._last is not None: s.dxdy[0] += x - s._last[0]; s.dxdy[1] += y - s._last[1]
        s._last = (x, y)
    def take_mouse(s): d = tuple(s.dxdy); s.dxdy = [0., 0.]; return d
    @property
    def size(s): return glfw.get_framebuffer_size(s.win)
    def alive(s): return not glfw.window_should_close(s.win)
    def close(s): glfw.set_window_should_close(s.win, True)
    def title(s, t): glfw.set_window_title(s.win, t)
    def swap(s): glfw.swap_buffers(s.win); glfw.poll_events()
