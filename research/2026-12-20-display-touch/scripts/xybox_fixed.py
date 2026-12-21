import ctypes, ctypes.util, time
X = ctypes.CDLL(ctypes.util.find_library("X11"))
X.XOpenDisplay.restype = ctypes.c_void_p; X.XOpenDisplay.argtypes = [ctypes.c_char_p]
X.XDefaultRootWindow.restype = ctypes.c_ulong; X.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
X.XDefaultScreen.restype = ctypes.c_int; X.XDefaultScreen.argtypes = [ctypes.c_void_p]
X.XDefaultColormap.restype = ctypes.c_ulong; X.XDefaultColormap.argtypes = [ctypes.c_void_p, ctypes.c_int]
X.XCreateSimpleWindow.restype = ctypes.c_ulong
X.XCreateSimpleWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_ulong, ctypes.c_ulong]
X.XChangeWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p]
X.XMapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
X.XRaiseWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
X.XFlush.argtypes = [ctypes.c_void_p]
X.XParseColor.restype = ctypes.c_int
X.XParseColor.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_char_p, ctypes.c_void_p]
X.XAllocColor.restype = ctypes.c_int
X.XAllocColor.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
class XColor(ctypes.Structure):
    _fields_ = [("pixel", ctypes.c_ulong), ("red", ctypes.c_ushort), ("green", ctypes.c_ushort), ("blue", ctypes.c_ushort), ("flags", ctypes.c_ubyte), ("pad", ctypes.c_ubyte)]
class XSetWindowAttributes(ctypes.Structure):
    _fields_ = [("background_pixmap", ctypes.c_ulong), ("background_pixel", ctypes.c_ulong), ("border_pixmap", ctypes.c_ulong), ("border_pixel", ctypes.c_ulong), ("bit_gravity", ctypes.c_int), ("win_gravity", ctypes.c_int), ("backing_store", ctypes.c_int), ("backing_planes", ctypes.c_ulong), ("backing_pixel", ctypes.c_ulong), ("save_under", ctypes.c_int), ("event_mask", ctypes.c_long), ("do_not_propagate_mask", ctypes.c_long), ("override_redirect", ctypes.c_int), ("colormap", ctypes.c_ulong), ("cursor", ctypes.c_ulong)]
d = X.XOpenDisplay(b":0")
root = X.XDefaultRootWindow(d); sc = X.XDefaultScreen(d); cm = X.XDefaultColormap(d, sc)
def color(name):
    c = XColor(); X.XParseColor(d, cm, name.encode(), ctypes.byref(c)); X.XAllocColor(d, cm, ctypes.byref(c)); return c.pixel
red = color("#ff0000"); green = color("#00ff00"); blue = color("#0000ff")
attrs = XSetWindowAttributes(); attrs.override_redirect = 1
wins = []
for x,y,w,h,col in [(0,0,150,150,green),(450,810,300,300,red),(1050,1770,150,150,blue)]:
    w = X.XCreateSimpleWindow(d, root, x, y, w, h, 0, 0, col)
    X.XChangeWindowAttributes(d, w, 1<<9, ctypes.byref(attrs))
    X.XMapWindow(d, w); X.XRaiseWindow(d, w); wins.append(w)
X.XFlush(d)
time.sleep(600)
