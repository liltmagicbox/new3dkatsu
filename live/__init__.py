"live: idol concert stage simulator (audience view first). see docs/DESIGN.md"
import os, OpenGL
# PyOpenGL checks glGetError after EVERY call by default -> slow. LIVE_GL_CHECK=1 turns it back on for debugging.
OpenGL.ERROR_CHECKING = os.environ.get('LIVE_GL_CHECK') == '1'
