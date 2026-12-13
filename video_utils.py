import ctypes
from ctypes import wintypes
import hashlib
import os
import re
import string
import cv2
from PIL import Image, ImageTk

EXTS_VIDEO = {".mkv", ".mp4", ".avi", ".m4v", ".mov", ".wmv", ".ts", ".flv", ".webm"}

def listar_unidades_windows():
    """Detecta todas las letras de unidad activas (locales, USB y red mapeada)"""
    unidades = []
    bitmask = ctypes.windll.kernel32.GetLogicalDrives()
    for letra in string.ascii_uppercase:
        if bitmask & 1:
            unidades.append(f"{letra}:\\")
        bitmask >>= 1
    return unidades

def eliminar_archivo_seguro(ruta):
    r"""
    Intenta enviar a la Papelera de Windows.
    Nota: En rutas de red UNC (\\Servidor\...) Windows borra permanentemente.
    """
    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", wintypes.UINT),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", wintypes.LPVOID),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]
    op = SHFILEOPSTRUCTW()
    op.wFunc = 3  # FO_DELETE
    op.pFrom = os.path.normpath(ruta) + "\0\0"
    op.fFlags = 0x40 | 0x10 | 0x04  # FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0

def tamano_legible(bytes_size):
    for unidad in ("B", "KB", "MB", "GB", "TB"):
        if bytes_size < 1024:
            return f"{bytes_size:.2f} {unidad}"
        bytes_size /= 1024
    return "?"

def normalizar_titulo_video(nombre_archivo):
    """Limpia etiquetas de resolución, códec y audio para emparejar versiones 1080p vs 4K"""
    base = os.path.splitext(nombre_archivo)[0].lower()
    base = re.sub(r"[\.\_\-\[\]\(\)]+", " ", base)
    patron_tags = r"\b(2160p|1080p|1080i|720p|480p|4k|uhd|fhd|hd|hdr|hdr10|dv|dolby|vision|x264|x265|h264|h265|hevc|av1|bluray|bdrip|brrip|webrip|web|dl|remux|proper|repack|dts|ac3|eac3|aac|truehd|atmos|10bit|8bit|dual|castellano|latino|spanish|english|multi|subs)\b"
    base = re.sub(patron_tags, " ", base)
    base = re.sub(r"\s+", " ", base).strip()
    return base

def obtener_duracion_segundos(ruta):
    """Obtiene la duración exacta en segundos de un vídeo mediante OpenCV"""
    try:
        cap = cv2.VideoCapture(ruta)
        if not cap.isOpened():
            return 0
        fps = cap.get(cv2.CAP_PROP_FPS) or 0
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        cap.release()
        if fps > 0 and frames > 0:
            return int(round(frames / fps))
    except Exception:
        pass
    return 0

def hash_rapido_video(ruta, chunk_size=1024 * 1024):
    """Calcula un hash SHA-256 leyendo 1MB del inicio, medio y final del vídeo"""
    tam = os.path.getsize(ruta)
    h = hashlib.sha256()
    h.update(str(tam).encode())
    with open(ruta, "rb") as f:
        h.update(f.read(chunk_size))
        if tam > chunk_size * 2:
            f.seek(tam // 2)
            h.update(f.read(chunk_size))
        if tam > chunk_size:
            f.seek(max(0, tam - chunk_size))
            h.update(f.read(chunk_size))
    return h.hexdigest()

def extraer_info_y_frame(ruta, ancho_thumb=360, alto_thumb=202):
    """Extrae resolución, duración y un fotograma al 25% del vídeo"""
    info = {
        "nombre": os.path.basename(ruta),
        "ruta": ruta,
        "tamano": tamano_legible(os.path.getsize(ruta)) if os.path.exists(ruta) else "No existe",
        "resolucion": "Desconocida",
        "duracion": "Desconocida",
        "imagen": None
    }
    try:
        cap = cv2.VideoCapture(ruta)
        if not cap.isOpened():
            return info

        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        info["resolucion"] = f"{w}x{h}"
        if fps > 0 and total_frames > 0:
            segs = int(total_frames / fps)
            mins, s = divmod(segs, 60)
            hrs, mins = divmod(mins, 60)
            info["duracion"] = f"{hrs:02d}:{mins:02d}:{s:02d}"

        target_frame = max(0, int(total_frames * 0.25))
        cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
        ret, frame = cap.read()
        cap.release()

        if ret:
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(frame_rgb)
            img.thumbnail((ancho_thumb, alto_thumb), Image.Resampling.LANCZOS)
            info["imagen"] = ImageTk.PhotoImage(img)
    except Exception:
        pass
    return info

