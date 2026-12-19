#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Hidden Windows WGL context for libretro cores that request OpenGL HW render.

Used by ``run_libretro_frame.py`` so the headless probe can satisfy cores such
as RPCS3's ``RETRO_ENVIRONMENT_SET_HW_RENDER`` request without opening a visible
window or depending on a third-party frontend.  The context is created on a
hidden popup window and frames are read back with ``glReadPixels``.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes


class PIXELFORMATDESCRIPTOR(ctypes.Structure):
    _fields_ = [
        ('nSize', wintypes.WORD),
        ('nVersion', wintypes.WORD),
        ('dwFlags', wintypes.DWORD),
        ('iPixelType', ctypes.c_ubyte),
        ('cColorBits', ctypes.c_ubyte),
        ('cRedBits', ctypes.c_ubyte),
        ('cRedShift', ctypes.c_ubyte),
        ('cGreenBits', ctypes.c_ubyte),
        ('cGreenShift', ctypes.c_ubyte),
        ('cBlueBits', ctypes.c_ubyte),
        ('cBlueShift', ctypes.c_ubyte),
        ('cAlphaBits', ctypes.c_ubyte),
        ('cAlphaShift', ctypes.c_ubyte),
        ('cAccumBits', ctypes.c_ubyte),
        ('cAccumRedBits', ctypes.c_ubyte),
        ('cAccumGreenBits', ctypes.c_ubyte),
        ('cAccumBlueBits', ctypes.c_ubyte),
        ('cAccumAlphaBits', ctypes.c_ubyte),
        ('cDepthBits', ctypes.c_ubyte),
        ('cStencilBits', ctypes.c_ubyte),
        ('cAuxBuffers', ctypes.c_ubyte),
        ('iLayerType', ctypes.c_ubyte),
        ('bReserved', ctypes.c_ubyte),
        ('dwLayerMask', wintypes.DWORD),
        ('dwVisibleMask', wintypes.DWORD),
        ('dwDamageMask', wintypes.DWORD),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ('style', wintypes.UINT),
        ('lpfnWndProc', ctypes.c_void_p),
        ('cbClsExtra', ctypes.c_int),
        ('cbWndExtra', ctypes.c_int),
        ('hInstance', ctypes.c_void_p),
        ('hIcon', ctypes.c_void_p),
        ('hCursor', ctypes.c_void_p),
        ('hbrBackground', ctypes.c_void_p),
        ('lpszMenuName', wintypes.LPCWSTR),
        ('lpszClassName', wintypes.LPCWSTR),
    ]


WNDPROC = ctypes.CFUNCTYPE(ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint,
                           ctypes.c_size_t, ctypes.c_ssize_t)
GET_FB = ctypes.CFUNCTYPE(ctypes.c_size_t)
GET_PROC = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_char_p)


class HiddenWGLContext:
    """A hidden popup window with a current WGL OpenGL context."""

    def __init__(self, width=1280, height=720, major=3, minor=3, core_profile=True):
        self.width = int(width)
        self.height = int(height)
        self.user32 = ctypes.WinDLL('user32', use_last_error=True)
        self.gdi32 = ctypes.WinDLL('gdi32', use_last_error=True)
        self.gl = ctypes.WinDLL('opengl32', use_last_error=True)
        self.kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        self._configure_prototypes()
        self._cb_get_fb = GET_FB(lambda: 0)
        self._cb_get_proc = GET_PROC(self.get_proc_address)
        self._wndproc = WNDPROC(self._window_proc)
        self._hwnd = None
        self._dc = None
        self._hglrc = None
        self._class_name = f'MacondoLibretroGL{id(self) & 0xffff:x}'
        self._create_window()
        self._create_context(major, minor, core_profile)

    def _configure_prototypes(self):
        u = self.user32
        g = self.gdi32
        gl = self.gl
        k = self.kernel32
        u.DefWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                     ctypes.c_size_t, ctypes.c_ssize_t]
        u.DefWindowProcW.restype = ctypes.c_ssize_t
        u.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
        u.RegisterClassW.restype = wintypes.ATOM
        u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR,
                                      wintypes.LPCWSTR, wintypes.DWORD,
                                      ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, ctypes.c_void_p,
                                      ctypes.c_void_p, ctypes.c_void_p,
                                      ctypes.c_void_p]
        u.CreateWindowExW.restype = ctypes.c_void_p
        u.GetDC.argtypes = [ctypes.c_void_p]
        u.GetDC.restype = ctypes.c_void_p
        u.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        u.DestroyWindow.argtypes = [ctypes.c_void_p]
        u.UnregisterClassW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p]
        g.ChoosePixelFormat.argtypes = [ctypes.c_void_p,
                                        ctypes.POINTER(PIXELFORMATDESCRIPTOR)]
        g.ChoosePixelFormat.restype = ctypes.c_int
        g.SetPixelFormat.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                     ctypes.POINTER(PIXELFORMATDESCRIPTOR)]
        g.SetPixelFormat.restype = wintypes.BOOL
        gl.wglCreateContext.argtypes = [ctypes.c_void_p]
        gl.wglCreateContext.restype = ctypes.c_void_p
        gl.wglMakeCurrent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        gl.wglMakeCurrent.restype = wintypes.BOOL
        gl.wglDeleteContext.argtypes = [ctypes.c_void_p]
        gl.wglGetProcAddress.argtypes = [ctypes.c_char_p]
        gl.wglGetProcAddress.restype = ctypes.c_void_p
        gl.glPixelStorei.argtypes = [ctypes.c_uint, ctypes.c_int]
        gl.glFinish.argtypes = []
        gl.glReadBuffer.argtypes = [ctypes.c_uint]
        gl.glReadPixels.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_uint,
                                    ctypes.c_uint, ctypes.c_void_p]
        k.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        k.GetModuleHandleW.restype = ctypes.c_void_p
        k.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        k.GetProcAddress.restype = ctypes.c_void_p

    def _window_proc(self, hwnd, msg, wparam, lparam):
        return self.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _create_window(self):
        hinstance = self.kernel32.GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.style = 0x20  # CS_OWNDC
        wc.lpfnWndProc = ctypes.cast(self._wndproc, ctypes.c_void_p)
        wc.hInstance = hinstance
        wc.lpszClassName = self._class_name
        if not self.user32.RegisterClassW(ctypes.byref(wc)):
            raise OSError(f'RegisterClassW failed: {ctypes.get_last_error()}')
        hwnd = self.user32.CreateWindowExW(
            0, self._class_name, 'macondo-libretro', 0x80000000,  # WS_POPUP
            0, 0, self.width, self.height, None, None, hinstance, None)
        if not hwnd:
            raise OSError(f'CreateWindowExW failed: {ctypes.get_last_error()}')
        self._hwnd = hwnd
        dc = self.user32.GetDC(hwnd)
        if not dc:
            raise OSError(f'GetDC failed: {ctypes.get_last_error()}')
        self._dc = dc
        pfd = PIXELFORMATDESCRIPTOR()
        pfd.nSize = ctypes.sizeof(PIXELFORMATDESCRIPTOR)
        pfd.nVersion = 1
        pfd.dwFlags = 0x25  # DRAW_TO_WINDOW | SUPPORT_OPENGL | DOUBLEBUFFER
        pfd.iPixelType = 0  # PFD_TYPE_RGBA
        pfd.cColorBits = 32
        pfd.cDepthBits = 24
        pfd.cStencilBits = 8
        pfd.iLayerType = 0  # PFD_MAIN_PLANE
        pixel_format = self.gdi32.ChoosePixelFormat(dc, ctypes.byref(pfd))
        if not pixel_format:
            raise OSError('ChoosePixelFormat failed')
        if not self.gdi32.SetPixelFormat(dc, pixel_format, ctypes.byref(pfd)):
            raise OSError(f'SetPixelFormat failed: {ctypes.get_last_error()}')

    @staticmethod
    def _valid_proc(addr):
        return bool(addr) and addr not in (1, 2, 3, 4, 0xffffffff, 0xffffffffffffffff)

    def get_proc_address(self, name):
        if isinstance(name, str):
            name = name.encode('ascii')
        addr = self.gl.wglGetProcAddress(name)
        if self._valid_proc(addr):
            return addr
        module = self.kernel32.GetModuleHandleW('opengl32.dll')
        if not module:
            return 0
        return self.kernel32.GetProcAddress(module, name)

    def _create_context(self, major, minor, core_profile):
        dc = self._dc
        legacy = self.gl.wglCreateContext(dc)
        if not legacy:
            raise OSError(f'wglCreateContext failed: {ctypes.get_last_error()}')
        if not self.gl.wglMakeCurrent(dc, legacy):
            self.gl.wglDeleteContext(legacy)
            raise OSError(f'wglMakeCurrent failed: {ctypes.get_last_error()}')
        new_ctx = None
        create_attribs = self.get_proc_address('wglCreateContextAttribsARB')
        if self._valid_proc(create_attribs) and (major, minor) >= (3, 0):
            fn = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.POINTER(ctypes.c_int))(create_attribs)
            attrs = [0x2091, int(major), 0x2092, int(minor),
                     0x9126, 0x1 if core_profile else 0x2, 0]
            new_ctx = fn(dc, (ctypes.c_int * len(attrs))(*attrs))
        if not new_ctx and not core_profile:
            new_ctx = legacy
            legacy = None
        if not new_ctx:
            new_ctx = self.gl.wglCreateContext(dc)
        if not new_ctx:
            self.gl.wglDeleteContext(legacy)
            raise OSError('wglCreateContextAttribsARB failed')
        if not self.gl.wglMakeCurrent(dc, new_ctx):
            raise OSError(f'wglMakeCurrent(new) failed: {ctypes.get_last_error()}')
        if legacy:
            self.gl.wglDeleteContext(legacy)
        self._hglrc = new_ctx

    def make_current(self):
        if not self._hglrc or not self._dc:
            return False
        return bool(self.gl.wglMakeCurrent(self._dc, self._hglrc))

    def get_framebuffer_pointer(self):
        return ctypes.cast(self._cb_get_fb, ctypes.c_void_p).value

    def get_proc_address_pointer(self):
        return ctypes.cast(self._cb_get_proc, ctypes.c_void_p).value

    def read_bgrx(self, width=None, height=None):
        """Read the back buffer into top-down BGRX bytes (XRGB8888 memory order)."""
        self.make_current()
        w = int(width or self.width)
        h = int(height or self.height)
        buf = (ctypes.c_ubyte * (w * h * 4))()
        self.gl.glFinish()
        self.gl.glPixelStorei(0x0d05, 1)  # GL_PACK_ALIGNMENT
        self.gl.glReadBuffer(0x0405)       # GL_BACK
        self.gl.glReadPixels(0, 0, w, h, 0x1908, 0x1401, buf)  # RGBA, UNSIGNED_BYTE
        raw = bytes(buf)
        if not any(raw):
            self.gl.glReadBuffer(0x0404)   # GL_FRONT fallback
            self.gl.glReadPixels(0, 0, w, h, 0x1908, 0x1401, buf)
            raw = bytes(buf)
        out = bytearray(w * h * 4)
        row = w * 4
        for y in range(h):
            src = (h - 1 - y) * row
            dst = y * row
            for x in range(0, row, 4):
                r = raw[src + x]
                g = raw[src + x + 1]
                b = raw[src + x + 2]
                out[dst + x] = b
                out[dst + x + 1] = g
                out[dst + x + 2] = r
                out[dst + x + 3] = 255
        return bytes(out)

    def destroy(self):
        if self._hglrc:
            self.gl.wglMakeCurrent(None, None)
            self.gl.wglDeleteContext(self._hglrc)
            self._hglrc = None
        if self._dc and self._hwnd:
            self.user32.ReleaseDC(self._hwnd, self._dc)
            self._dc = None
        if self._hwnd:
            self.user32.DestroyWindow(self._hwnd)
            self._hwnd = None
        try:
            self.user32.UnregisterClassW(self._class_name, self.kernel32.GetModuleHandleW(None))
        except Exception:
            pass
