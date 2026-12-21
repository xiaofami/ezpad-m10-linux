import ctypes, ctypes.util, time
X = ctypes.CDLL(ctypes.util.find_library("X11"))
X.XOpenDisplay.restype = ctypes.c_void_p; X.XOpenDisplay.argtypes = [ctypes.c_char_p]
X.XDefaultRootWindow.restype = ctypes.c_ulong; X.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
X.XGetImage.restype = ctypes.c_void_p
X.XGetImage.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint, ctypes.c_ulong, ctypes.c_int]
X.XGetPixel.restype = ctypes.c_ulong
X.XGetPixel.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
X.XDestroyImage.argtypes = [ctypes.c_void_p]
d = X.XOpenDisplay(b":0")
root = X.XDefaultRootWindow(d)
img = X.XGetImage(d, root, 0, 0, 1200, 1920, 0xffffffff, 2)
for (x,y) in [(50,50),(100,100),(600,960),(500,900),(1100,1800),(50,960),(700,50)]:
    v = X.XGetPixel(img, x, y)
    print("pixel", x, y, hex(v))
X.XDestroyImage(img)
