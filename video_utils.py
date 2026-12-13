import ctypes
import platform
import subprocess
import sys
import hashlib
import os
import re
import string
import cv2
from PIL import Image, ImageTk

EXTS_VIDEO = {".mkv", ".mp4", ".avi", ".m4v", ".mov", ".wmv", ".ts", ".flv", ".webm"}

def listar_unidades_windows():
    """Detecta unidades/volúmenes montados en Windows, macOS y Linux"""
    sistema = platform.system()
    if sistema == "Windows":
        unidades = []
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for letra in string.ascii_uppercase:
            if bitmask & 1:
                unidades.append(f"{letra}:\\")
            bitmask >>= 1
        return unidades
    elif sistema == "Darwin":
        vols = ["/Volumes/" + d for d in os.listdir("/Volumes")] if os.path.exists("/Volumes") else []
        return vols or [os.path.expanduser("~")]
    else:
        puntos = []
        for base in ("/media", "/mnt", "/run/media"):
            if os.path.exists(base):
                for root, dirs, _ in os.walk(base):
                    for d in dirs:
                        puntos.append(os.path.join(root, d))
                    break
        return puntos or [os.path.expanduser("~")]

def eliminar_archivo_seguro(ruta):
    """Envía a la papelera mediante send2trash si está disponible o elimina en red/fallback"""
    try:
        from send2trash import send2trash
        send2trash(os.path.normpath(ruta))
        return True
    except Exception:
        try:
            os.remove(ruta)
            return True
        except Exception:
            return False

def abrir_ruta_sistema(ruta):
    """Abre un archivo o carpeta en Windows, macOS o Linux"""
    sistema = platform.system()
    if sistema == "Windows":
        os.startfile(ruta)
    elif sistema == "Darwin":
        subprocess.Popen(["open", ruta])
    else:
        subprocess.Popen(["xdg-open", ruta])

def tamano_legible(bytes_size):
    for unidad in ("B", "KB", "MB", "GB", "TB"):
        if bytes_size < 1024:
            return f"{bytes_size:.2f} {unidad}"
        bytes_size /= 1024
    return "?"

def normalizar_titulo_video(nombre_archivo):
    """Limpia etiquetas de resolución/códec pero CONSERVA SxxExx para no mezclar episodios"""
    base = os.path.splitext(nombre_archivo)[0].lower()
    base = re.sub(r"[\.\_\-\[\]\(\)]+", " ", base)
    patron_tags = r"\b(2160p|1080p|1080i|720p|480p|4k|uhd|fhd|hd|hdr|hdr10|dv|dolby|vision|x264|x265|h264|h265|hevc|av1|bluray|bdrip|brrip|webrip|web|dl|remux|proper|repack|dts|ac3|eac3|aac|truehd|atmos|10bit|8bit|25fps|24fps|30fps|60fps|128kbit|dual|castellano|latino|spanish|english|multi|subs)\b"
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
    """Calcula un hash SHA-256 en 5 puntos distintos del vídeo"""
    tam = os.path.getsize(ruta)
    h = hashlib.sha256()
    h.update(str(tam).encode())
    puntos = [0.0, 0.25, 0.50, 0.75, 1.0]
    with open(ruta, "rb") as f:
        for p in puntos:
            if p == 0.0:
                f.seek(0)
            elif p == 1.0:
                f.seek(max(0, tam - chunk_size))
            else:
                f.seek(max(0, int(tam * p) - (chunk_size // 2)))
            h.update(f.read(chunk_size))
    return h.hexdigest()

def hash_completo_video(ruta, block_size=4 * 1024 * 1024):
    """Calcula el SHA-256 completo de todo el archivo (100% de los bytes)"""
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        while True:
            data = f.read(block_size)
            if not data:
                break
            h.update(data)
    return h.hexdigest()

def extraer_info_y_frame(ruta, ancho_thumb=340, alto_thumb=190):
    """Extrae resolución, duración y un fotograma al 35% del vídeo"""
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

        target_frame = max(0, int(total_frames * 0.35))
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

import json

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

def cargar_config():
    """Carga las rutas, exclusiones y opciones de los checkboxes desde config.json"""
    defecto = {
        "rutas_escanear": [],
        "rutas_ignoradas": [],
        "incluir_calidades": True,
        "hash_completo": False
    }
    if not os.path.exists(CONFIG_FILE):
        return defecto
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            datos = json.load(f)
            defecto.update(datos)
    except Exception:
        pass
    return defecto

def guardar_config(rutas_escanear, rutas_ignoradas, incluir_calidades, hash_completo):
    """Guarda automáticamente la configuración actual en config.json"""
    datos = {
        "rutas_escanear": list(rutas_escanear),
        "rutas_ignoradas": list(rutas_ignoradas),
        "incluir_calidades": bool(incluir_calidades),
        "hash_completo": bool(hash_completo)
    }
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=4, ensure_ascii=False)
    except Exception:
        pass

