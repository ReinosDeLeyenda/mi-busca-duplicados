import ctypes
import hashlib
import json
import os
import platform
import re
import sqlite3
import string
import subprocess
import cv2
from PIL import Image, ImageTk

EXTS_VIDEO = {".mkv", ".mp4", ".avi", ".m4v", ".mov", ".wmv", ".ts", ".flv", ".webm"}
import sys
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
CACHE_DB_FILE = os.path.join(BASE_DIR, "hashes_cache.db")

IDIOMAS_MAP = {
    "latino": r"\b(latino|lat|esp[\s._-]*lat)\b",
    "castellano": r"\b(castellano|cast|esp|espa[ñn]ol|spanish)\b",
    "ingles": r"\b(english|eng|ingl[eé]s|vo|vose|vos)\b",
    "frances": r"\b(french|fre|fra|franc[eé]s)\b",
    "aleman": r"\b(german|ger|deu|alem[aá]n)\b",
    "italiano": r"\b(italian|ita|italiano)\b",
    "portugues": r"\b(portuguese|por|pt|pt-br|portugu[eé]s)\b",
    "japones": r"\b(japanese|jap|jpn|japon[eé]s)\b",
    "coreano": r"\b(korean|kor|coreano)\b",
    "ruso": r"\b(russian|rus|ruso)\b",
}

class HashCacheDB:
    """Almacena los hashes calculados en SQLite para reanudar análisis entre sesiones/actualizaciones"""
    def __init__(self, db_path=CACHE_DB_FILE):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS file_hashes (
                    ruta TEXT PRIMARY KEY,
                    tamano INTEGER NOT NULL,
                    mtime REAL NOT NULL,
                    hash_rapido TEXT,
                    hash_completo TEXT
                )
            """)

    def obtener_hash(self, ruta, tamano, mtime, completo=False):
        col = "hash_completo" if completo else "hash_rapido"
        try:
            with sqlite3.connect(self.db_path) as conn:
                row = conn.execute(
                    f"SELECT {col} FROM file_hashes WHERE ruta = ? AND tamano = ? AND ABS(mtime - ?) < 0.01",
                    (ruta, tamano, mtime)
                ).fetchone()
                return row[0] if row and row[0] else None
        except Exception:
            return None

    def guardar_hash(self, ruta, tamano, mtime, valor_hash, completo=False):
        col = "hash_completo" if completo else "hash_rapido"
        try:
            with sqlite3.connect(self.db_path) as conn:
                existe = conn.execute(
                    "SELECT tamano, mtime FROM file_hashes WHERE ruta = ?", (ruta,)
                ).fetchone()
                if existe and existe[0] == tamano and abs(existe[1] - mtime) < 0.01:
                    conn.execute(f"UPDATE file_hashes SET {col} = ? WHERE ruta = ?", (valor_hash, ruta))
                else:
                    hr = None if completo else valor_hash
                    hc = valor_hash if completo else None
                    conn.execute(
                        "INSERT OR REPLACE INTO file_hashes (ruta, tamano, mtime, hash_rapido, hash_completo) VALUES (?, ?, ?, ?, ?)",
                        (ruta, tamano, mtime, hr, hc)
                    )
        except Exception:
            pass

def detectar_idiomas(ruta):
    """Detecta los idiomas presentes en el nombre del archivo o su carpeta inmediata"""
    texto = f"{os.path.basename(os.path.dirname(ruta))} {os.path.basename(ruta)}".lower()
    texto = re.sub(r"[\.\_\-\[\]\(\)]+", " ", texto)
    encontrados = set()
    for clave, patron in IDIOMAS_MAP.items():
        if re.search(patron, texto):
            encontrados.add(clave)
    return encontrados

def listar_unidades_windows():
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

def es_ruta_red(ruta):
    """Detecta rutas UNC (\\Servidor\...) y unidades de red mapeadas (Z:\, /mnt/...)"""
    ruta_norm = os.path.normpath(ruta)
    if ruta_norm.startswith("\\\\") or ruta_norm.startswith("//"):
        return True
    sistema = platform.system()
    if sistema == "Windows":
        unidad, _ = os.path.splitdrive(ruta_norm)
        if unidad:
            # DRIVE_REMOTE = 4
            tipo = ctypes.windll.kernel32.GetDriveTypeW(unidad + "\\")
            return tipo == 4
    else:
        for prefijo in ("/mnt/", "/media/", "/run/media/", "/Volumes/"):
            if ruta_norm.startswith(prefijo):
                return True
    return False

def enviar_a_papelera_solo(ruta):
    """Intenta enviar a la papelera SIN borrar definitivamente si falla"""
    try:
        from send2trash import send2trash
        send2trash(os.path.normpath(ruta))
        return True, ""
    except Exception as e:
        return False, str(e)

def eliminar_permanente(ruta):
    """Borra el archivo definitivamente del disco"""
    try:
        os.remove(os.path.normpath(ruta))
        return True, ""
    except Exception as e:
        return False, str(e)

def abrir_ruta_sistema(ruta):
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
    base = os.path.splitext(nombre_archivo)[0].lower()
    base = re.sub(r"[\.\_\-\[\]\(\)]+", " ", base)
    patron_tags = r"\b(2160p|1080p|1080i|720p|480p|4k|uhd|fhd|hd|hdr|hdr10|dv|dolby|vision|x264|x265|h264|h265|hevc|av1|bluray|bdrip|brrip|webrip|web|dl|remux|proper|repack|dts|ac3|eac3|aac|truehd|atmos|10bit|8bit|25fps|24fps|30fps|60fps|128kbit|dual|castellano|latino|spanish|english|multi|subs|vose|vos|vo)\b"
    base = re.sub(patron_tags, " ", base)
    base = re.sub(r"\s+", " ", base).strip()
    return base

import tempfile

AVISOS_LOG_FILE = os.path.join(BASE_DIR, "avisos_videos.log")

def _abrir_capture_con_log(ruta):
    """Abre cv2.VideoCapture capturando avisos internos de FFmpeg/OpenCV y asociándolos a la ruta"""
    cap = None
    mensaje_ffmpeg = ""
    try:
        stderr_fd = 2
        saved_stderr = os.dup(stderr_fd)
        with tempfile.TemporaryFile(mode="w+b") as tmp:
            os.dup2(tmp.fileno(), stderr_fd)
            try:
                cap = cv2.VideoCapture(ruta)
            finally:
                os.dup2(saved_stderr, stderr_fd)
                os.close(saved_stderr)
            tmp.seek(0)
            mensaje_ffmpeg = tmp.read().decode("utf-8", errors="replace").strip()
    except Exception:
        cap = cv2.VideoCapture(ruta)

    if mensaje_ffmpeg:
        linea_log = f"[AVISO VIDEO] {ruta}\n    -> {mensaje_ffmpeg}\n"
        print(linea_log.strip())
        try:
            with open(AVISOS_LOG_FILE, "a", encoding="utf-8") as f:
                f.write(linea_log)
        except Exception:
            pass
    return cap

def obtener_duracion_segundos(ruta):
    try:
        cap = _abrir_capture_con_log(ruta)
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
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        while True:
            data = f.read(block_size)
            if not data:
                break
            h.update(data)
    return h.hexdigest()

def extraer_info_y_frame(ruta, ancho_thumb=340, alto_thumb=190):
    info = {
        "nombre": os.path.basename(ruta),
        "ruta": ruta,
        "tamano": tamano_legible(os.path.getsize(ruta)) if os.path.exists(ruta) else "No existe",
        "resolucion": "Desconocida",
        "duracion": "Desconocida",
        "imagen": None
    }
    try:
        cap = _abrir_capture_con_log(ruta)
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

def cargar_config():
    defecto = {
        "rutas_escanear": [],
        "rutas_ignoradas": [],
        "incluir_calidades": True,
        "ignorar_idiomas": True,
        "hash_completo": False
    }
    if not os.path.exists(CONFIG_FILE):
        return defecto
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            defecto.update(json.load(f))
    except Exception:
        pass
    return defecto

def guardar_config(rutas_escanear, rutas_ignoradas, incluir_calidades, ignorar_idiomas, hash_completo):
    datos = {
        "rutas_escanear": list(rutas_escanear),
        "rutas_ignoradas": list(rutas_ignoradas),
        "incluir_calidades": bool(incluir_calidades),
        "ignorar_idiomas": bool(ignorar_idiomas),
        "hash_completo": bool(hash_completo)
    }
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=4, ensure_ascii=False)
    except Exception:
        pass




