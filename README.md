# 🎬 Buscador y Comparador de Vídeos Duplicados

Herramienta de escritorio multiplataforma (**Windows, Linux y macOS**) desarrollada en Python y Tkinter para localizar, comparar visualmente y limpiar archivos de vídeo duplicados a través de múltiples discos duros locales, unidades USB y carpetas compartidas en red.

---

## ✨ Características principales

* **Comparación visual lado a lado (2 columnas)**: Muestra **Copia A** frente a **Copia B** con fotograma de vista previa (extraído al 35% del metraje para evitar pantallas negras o intros), resolución exacta, duración, peso en disco y ruta completa.
* **Detección híbrida inteligente**:
  * **Duplicados exactos (marcados en ROJO)**: Filtrado ultrarrápido por tamaño exacto en bytes seguido de huella digital **SHA-256** (modo rápido en 5 puntos del vídeo o modo completo al 100% de los bytes).
  * **Versiones de distinta calidad (`1080p` vs `4K`)**: Normaliza nombres eliminando etiquetas técnicas (`2160p`, `1080p`, `HDR`, `x265`, `DTS`, etc.) conservando números de episodio (`SxxExx`) y verifica que la duración coincida (±3 segundos).
  * **Filtro de idiomas**: Opción para ignorar versiones en distintos idiomas (`Castellano`, `Latino`, `VOSE`, `English`, etc.) y evitar borrar pistas de audio diferentes por error.
* **Soporte Multi-Disco y Red**: Escanea simultáneamente múltiples unidades locales (`C:\`, `D:\`...), volúmenes montados y rutas de red UNC (`\\Servidor\Carpeta`).
* **Gestor de exclusiones**: Permite ignorar carpetas específicas mediante el explorador o por palabras clave (`Cinematics`, `Extras`, `Samples`, etc.).
* **Caché persistente en SQLite (`hashes_cache.db`)**: Almacena los hashes calculados junto al tamaño y fecha de modificación para reanudar o repetir análisis al instante entre sesiones y actualizaciones.
* **Registro de vídeos con advertencias (`avisos_videos.log`)**: Intercepta los avisos internos de FFmpeg/OpenCV (como `first frame is no keyframe`) asociándolos a la ruta exacta del archivo afectado.
* **Configuración automática (`config.json`)**: Guarda y restaura tus rutas, exclusiones y preferencias al abrir y cerrar la aplicación.

---

## 🚀 Descarga e Instalación

### Opción 1: Ejecutables precompilados (Recomendado)
Descarga la última versión para tu sistema operativo desde la sección **[Releases](../../releases)**:
* **Windows**: `BuscadorVideosDuplicados-Windows-x64.exe`
* **Linux**: `BuscadorVideosDuplicados-Linux-x64.zip`
* **macOS**: `BuscadorVideosDuplicados-macOS-Universal.zip`

### Opción 2: Ejecutar desde el código fuente

1. Clona el repositorio:
   ```bash
   git clone https://github.com
   cd mi-busca-duplicados
   ```

2. Instala las dependencias:
   ```bash
   pip install -r requirements.txt
   ```
   *(En Linux asegúrate de tener Tkinter instalado: `sudo apt install python3-tk`)*

3. Ejecuta la aplicación:
   ```bash
   python video_duplicados.py
   ```

---

## 🛠️ Compilación automática (GitHub Actions)

El repositorio incluye un flujo de trabajo en `.github/workflows/release.yml` que compila automáticamente los binarios nativos para **Windows, Linux y macOS** mediante **PyInstaller** y los publica en **Releases** cada vez que un commit en `main` incluye `version x.x.x` en su mensaje:

```bash
git add .
git commit -m "Nuevas mejoras version 1.0.0"
git push origin main
```

---

## ⚠️ Nota sobre eliminación de archivos

* En **discos locales**, los archivos eliminados se envían de forma segura a la **Papelera de reciclaje** del sistema.
* En **ubicaciones de red (`\\Servidor\...`)**, el sistema operativo elimina el archivo de forma permanente (la aplicación muestra un aviso de confirmación explícito antes de proceder).

