"""Copier une fois l'écran du jeu, dans ses vraies couleurs même en HDR.

La copie Windows classique (BitBlt) coupe tout ce qui dépasse le blanc normal. Desktop Duplication donne l'image
complète, en valeurs où 1,0 vaut 80 nits, à ramener ensuite dans les 256 niveaux d'une image normale.
"""

import ctypes
import time
from ctypes import POINTER, byref, c_int, c_uint, c_void_p

from .ocr import load

FLOAT16, BGRA8 = 10, 87
# Passage du HDR aux couleurs normales : luminosité reçue, niveau de 0 à 255. Mesuré en comparant la même
# interface du jeu dans une image HDR et dans une capture Steam.
TONES = ((0, 0), (.007, 8), (.025, 20), (.066, 45), (.188, 75), (.41, 105), (.965, 145), (2.2, 185), (4.3, 222),
         (7.1, 250), (9, 255))
D3D11_SDK, STAGING, CPU_READ, BGRA_SUPPORT = 7, 3, 0x20000, 0x20
WAIT_TIMEOUT = 0x887A0027


class GUID(ctypes.Structure):
    _fields_ = [("a", c_uint), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, text):
        first, second, third, *rest = text.split("-")
        super().__init__(int(first, 16), int(second, 16), int(third, 16), (ctypes.c_ubyte * 8)(*bytes.fromhex("".join(rest))))


FACTORY = GUID("770aae78-f26f-4dba-a829-253c83d1b387")   # IDXGIFactory1
OUTPUT5 = GUID("80a07424-ab52-42eb-833c-0c42fd282d98")   # IDXGIOutput5
TEXTURE = GUID("6f15aaf2-d208-4e89-9ab4-489535d34f9c")   # ID3D11Texture2D


class OutputDesc(ctypes.Structure):
    _fields_ = [("name", ctypes.c_ushort * 32), ("area", c_int * 4), ("attached", c_int),
                ("rotation", c_uint), ("monitor", c_void_p)]


class FrameInfo(ctypes.Structure):
    _fields_ = [("presented", ctypes.c_longlong), ("mouse", ctypes.c_longlong), ("frames", c_uint),
                ("coalesced", c_int), ("protected", c_int), ("pointer", c_int * 3),
                ("metadata", c_uint), ("shape", c_uint)]


class TextureDesc(ctypes.Structure):
    _fields_ = [(name, c_uint) for name in ("width", "height", "mips", "layers", "format", "samples", "quality",
                                            "usage", "bind", "cpu", "misc")]


class Mapped(ctypes.Structure):
    _fields_ = [("data", c_void_p), ("row", c_uint), ("depth", c_uint)]


class ScreenError(Exception):
    pass


class Com:
    """Objet COM : appel d'une méthode par son rang, libération en sortie de bloc."""

    def __init__(self):
        self.pointer = c_void_p()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.pointer:
            self.call(2)
            self.pointer = c_void_p()

    def call(self, rank, *arguments, types=(), result=ctypes.c_long):
        table = ctypes.cast(self.pointer, POINTER(POINTER(c_void_p)))[0]
        return ctypes.WINFUNCTYPE(result, c_void_p, *types)(table[rank])(self.pointer, *arguments)

    def check(self, step, rank, *arguments, types=()):
        code = self.call(rank, *arguments, types=types) & 0xFFFFFFFF
        if code & 0x80000000:
            raise ScreenError(f"{step} (0x{code:08X})")


def grab(monitor):
    """Image BGR de cet écran, en couleurs normales, et sa zone (gauche, haut, droite, bas)."""
    dxgi, d3d11 = ctypes.WinDLL("dxgi"), ctypes.WinDLL("d3d11")
    with Com() as factory:
        code = dxgi.CreateDXGIFactory1(byref(FACTORY), byref(factory.pointer)) & 0xFFFFFFFF
        if code:
            raise ScreenError(f"CreateDXGIFactory1 (0x{code:08X})")
        for i in range(16):
            with Com() as adapter:
                if factory.call(7, i, byref(adapter.pointer), types=(c_uint, c_void_p)):
                    break
                for j in range(16):
                    with Com() as output:
                        if adapter.call(7, j, byref(output.pointer), types=(c_uint, c_void_p)):
                            break
                        desc = OutputDesc()
                        output.check("GetDesc", 7, byref(desc), types=(c_void_p,))
                        if desc.monitor == monitor:
                            return duplicate(d3d11, adapter, output, desc)
    raise ScreenError("écran du jeu introuvable")


def duplicate(d3d11, adapter, output, desc):
    with Com() as device, Com() as context, Com() as output5, Com() as copy:
        create = d3d11.D3D11CreateDevice
        create.argtypes = [c_void_p, c_int, c_void_p, c_uint, c_void_p, c_uint, c_uint, c_void_p, c_void_p, c_void_p]
        code = create(adapter.pointer, 0, None, BGRA_SUPPORT, None, 0, D3D11_SDK, byref(device.pointer), None,
                      byref(context.pointer)) & 0xFFFFFFFF
        if code:
            raise ScreenError(f"D3D11CreateDevice (0x{code:08X})")
        output.check("IDXGIOutput5", 0, byref(OUTPUT5), byref(output5.pointer), types=(c_void_p, c_void_p))
        formats = (c_uint * 2)(FLOAT16, BGRA8)
        output5.check("DuplicateOutput1", 26, device.pointer, 0, 2, formats, byref(copy.pointer),
                      types=(c_void_p, c_uint, c_uint, c_void_p, c_void_p))
        end = time.monotonic() + 2
        while time.monotonic() < end:
            info = FrameInfo()
            with Com() as resource:
                code = copy.call(8, 200, byref(info), byref(resource.pointer),
                                 types=(c_uint, c_void_p, c_void_p)) & 0xFFFFFFFF
                if code == WAIT_TIMEOUT:
                    continue
                if code:
                    raise ScreenError(f"AcquireNextFrame (0x{code:08X})")
                try:
                    if info.presented:  # sinon seule la souris a bougé
                        return pixels(device, context, resource, desc)
                finally:
                    copy.call(14)
        raise ScreenError("aucune image reçue")


def pixels(device, context, resource, desc):
    with Com() as texture, Com() as staging:
        resource.check("ID3D11Texture2D", 0, byref(TEXTURE), byref(texture.pointer), types=(c_void_p, c_void_p))
        shape = TextureDesc()
        texture.call(10, byref(shape), types=(c_void_p,), result=None)
        shape.usage, shape.bind, shape.cpu, shape.misc = STAGING, 0, CPU_READ, 0
        device.check("CreateTexture2D", 5, byref(shape), None, byref(staging.pointer), types=(c_void_p,) * 3)
        context.call(47, staging.pointer, texture.pointer, types=(c_void_p, c_void_p), result=None)
        mapped = Mapped()
        context.check("Map", 14, staging.pointer, 0, 1, 0, byref(mapped),
                      types=(c_void_p, c_uint, c_uint, c_uint, c_void_p))
        try:
            data = ctypes.string_at(mapped.data, mapped.row * shape.height)
        finally:
            context.call(15, staging.pointer, 0, types=(c_void_p, c_uint), result=None)
        return colors(data, shape.width, shape.height, mapped.row, shape.format == FLOAT16), tuple(desc.area)


def colors(data, width, height, row, hdr):
    """Convertir les pixels reçus en image BGR ordinaire."""
    _, np, _ = load()
    if not hdr:
        return np.frombuffer(data, np.uint8).reshape(height, row // 4, 4)[:, :width, :3].copy()
    # Un flottant de 16 bits n'a que 65 536 valeurs possibles : une table suffit.
    values = np.nan_to_num(np.arange(65536, dtype=np.uint16).view(np.float16).astype(np.float32), nan=0)
    light, level = zip(*TONES)
    table = np.interp(values, light, level).round().astype(np.uint8)
    return table[np.frombuffer(data, np.uint16).reshape(height, row // 8, 4)[:, :width, 2::-1]]
