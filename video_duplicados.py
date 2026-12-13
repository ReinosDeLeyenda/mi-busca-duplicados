import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from video_utils import (
    EXTS_VIDEO,
    listar_unidades_windows,
    eliminar_archivo_seguro,
    tamano_legible,
    normalizar_titulo_video,
    obtener_duracion_segundos,
    hash_rapido_video,
    extraer_info_y_frame,
)

CARPETAS_SISTEMA_IGNORAR = {
    "$recycle.bin",
    "system volume information",
    "windows",
    "program files",
    "program files (x86)",
    "appdata",
    "recovery",
}

class BuscadorVideosDuplicados(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Buscador y Comparador Multi-Disco / Red")
        self.geometry("1160x810")
        self.minsize(1000, 740)

        self.rutas_a_escanear = []
        self.parejas_duplicadas = []
        self.img_ref_a = None
        self.img_ref_b = None
        self.incluir_calidades_var = tk.BooleanVar(value=True)

        self._construir_ui()

    def _construir_ui(self):
        # --- Panel Superior: Selección múltiple de discos y red ---
        rutas_frame = ttk.LabelFrame(self, text="1. Discos, Carpetas y Ubicaciones de Red a Escanear", padding=8)
        rutas_frame.pack(fill=tk.X, padx=10, pady=(8, 4))

        ctrl_col = ttk.Frame(rutas_frame)
        ctrl_col.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))

        ttk.Button(ctrl_col, text="➕ Añadir Carpeta / Disco / Red (Explorador)", command=self._agregar_desde_explorador).pack(fill=tk.X, pady=2)
        ttk.Button(ctrl_col, text="💽 Añadir Todos los Discos Detectados", command=self._agregar_todas_unidades).pack(fill=tk.X, pady=2)

        red_row = ttk.Frame(ctrl_col)
        red_row.pack(fill=tk.X, pady=2)
        self.entry_ruta = ttk.Entry(red_row, width=32)
        self.entry_ruta.pack(side=tk.LEFT, padx=(0, 4))
        self.entry_ruta.insert(0, r"\\Servidor\Carpeta")
        ttk.Button(red_row, text="Añadir Ruta", command=self._agregar_ruta_manual).pack(side=tk.LEFT)

        ttk.Checkbutton(
            ctrl_col,
            text="Incluir duplicados de distinta calidad (ej. 1080p vs 4K)",
            variable=self.incluir_calidades_var
        ).pack(anchor="w", pady=(4, 0))

        list_col = ttk.Frame(rutas_frame)
        list_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.listbox_rutas = tk.Listbox(list_col, height=5, selectmode=tk.EXTENDED)
        self.listbox_rutas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        sb_r = ttk.Scrollbar(list_col, orient=tk.VERTICAL, command=self.listbox_rutas.yview)
        self.listbox_rutas.configure(yscrollcommand=sb_r.set)
        sb_r.pack(side=tk.RIGHT, fill=tk.Y)

        action_col = ttk.Frame(rutas_frame)
        action_col.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))

        ttk.Button(action_col, text="❌ Quitar Seleccionada", command=self._quitar_ruta).pack(fill=tk.X, pady=2)
        ttk.Button(action_col, text="🧹 Limpiar Lista", command=self._limpiar_rutas).pack(fill=tk.X, pady=2)
        ttk.Button(action_col, text="🔍 INICIAR BÚSQUEDA", command=self.iniciar_busqueda).pack(fill=tk.X, pady=(8, 0))

        # --- Barra de estado y progreso ---
        status_bar = ttk.Frame(self, padding=(10, 2))
        status_bar.pack(fill=tk.X)
        self.status_var = tk.StringVar(value="Añade uno o varios discos/carpetas de red y pulsa INICIAR BÚSQUEDA.")
        ttk.Label(status_bar, textvariable=self.status_var, font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
        self.progress = ttk.Progressbar(status_bar, mode="indeterminate", length=200)
        self.progress.pack(side=tk.RIGHT)

        # --- Lista de Parejas Detectadas ---
        list_frame = ttk.LabelFrame(self, text="2. Parejas de Vídeos Duplicados Detectados", padding=8)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)

        cols = ("tipo", "archivo", "tamanos", "carpeta_a", "carpeta_b")
        self.tv = ttk.Treeview(list_frame, columns=cols, show="headings", height=6, selectmode="browse")
        self.tv.heading("tipo", text="Coincidencia")
        self.tv.heading("archivo", text="Archivo")
        self.tv.heading("tamanos", text="Tamaños (A / B)")
        self.tv.heading("carpeta_a", text="Ubicación Copia A")
        self.tv.heading("carpeta_b", text="Ubicación Copia B")

        self.tv.column("tipo", width=110, anchor=tk.CENTER)
        self.tv.column("archivo", width=230)
        self.tv.column("tamanos", width=135, anchor=tk.CENTER)
        self.tv.column("carpeta_a", width=320)
        self.tv.column("carpeta_b", width=320)

        sb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.tv.bind("<<TreeviewSelect>>", self._al_seleccionar_pareja)

        # --- Panel Comparativo en 2 Columnas ---
        comp_frame = ttk.Frame(self, padding=(10, 0, 10, 10))
        comp_frame.pack(fill=tk.BOTH, expand=False)
        comp_frame.columnconfigure(0, weight=1)
        comp_frame.columnconfigure(1, weight=1)

        self.panel_a = self._crear_columna_preview(comp_frame, "COPIA A (Izquierda)", 0, "A")
        self.panel_b = self._crear_columna_preview(comp_frame, "COPIA B (Derecha)", 1, "B")

    def _crear_columna_preview(self, parent, titulo, col_idx, lado):
        box = ttk.LabelFrame(parent, text=titulo, padding=10)
        box.grid(row=0, column=col_idx, sticky="nsew", padx=(0 if col_idx == 0 else 6, 6 if col_idx == 0 else 0))

        canvas_img = tk.Label(box, text="Selecciona un duplicado arriba\npara ver el fotograma", bg="#1e1e1e", fg="#aaaaaa", width=50, height=13)
        canvas_img.pack(pady=(0, 8))

        lbl_nombre = ttk.Label(box, text="Archivo: -", font=("Segoe UI", 9, "bold"), wraplength=480)
        lbl_nombre.pack(anchor="w")

        lbl_meta = ttk.Label(box, text="Resolución: - | Duración: - | Tamaño: -", foreground="#444444")
        lbl_meta.pack(anchor="w", pady=2)

        lbl_ruta = ttk.Label(box, text="Ruta: -", font=("Segoe UI", 8), foreground="#666666", wraplength=480)
        lbl_ruta.pack(anchor="w", pady=(0, 8))

        btn_frame = ttk.Frame(box)
        btn_frame.pack(fill=tk.X)

        ttk.Button(btn_frame, text="Abrir carpeta", command=lambda: self._abrir_carpeta(lado)).pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="Reproducir", command=lambda: self._reproducir_video(lado)).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_frame, text="Eliminar archivo", command=lambda: self._borrar_copia(lado)).pack(side=tk.RIGHT)

        return {
            "img": canvas_img,
            "nombre": lbl_nombre,
            "meta": lbl_meta,
            "ruta": lbl_ruta,
            "ruta_actual": None
        }

    def _registrar_ruta(self, ruta):
        ruta_norm = os.path.normpath(ruta.strip())
        if not ruta_norm or ruta_norm == ".":
            return
        if not os.path.exists(ruta_norm):
            messagebox.showwarning("Ruta no accesible", f"No se puede acceder a:\n{ruta_norm}")
            return
        if ruta_norm not in self.rutas_a_escanear:
            self.rutas_a_escanear.append(ruta_norm)
            self.listbox_rutas.insert(tk.END, ruta_norm)

    def _agregar_desde_explorador(self):
        carpeta = filedialog.askdirectory(title="Selecciona disco, carpeta local o ubicación de red")
        if carpeta:
            self._registrar_ruta(carpeta)

    def _agregar_todas_unidades(self):
        for unidad in listar_unidades_windows():
            self._registrar_ruta(unidad)

    def _agregar_ruta_manual(self):
        texto = self.entry_ruta.get()
        if texto and texto != r"\\Servidor\Carpeta":
            self._registrar_ruta(texto)

    def _quitar_ruta(self):
        seleccion = list(self.listbox_rutas.curselection())
        for idx in reversed(seleccion):
            self.listbox_rutas.delete(idx)
            del self.rutas_a_escanear[idx]

    def _limpiar_rutas(self):
        self.listbox_rutas.delete(0, tk.END)
        self.rutas_a_escanear.clear()

    def iniciar_busqueda(self):
        if not self.rutas_a_escanear:
            messagebox.showinfo("Sin rutas", "Añade al menos un disco o carpeta antes de buscar.")
            return
        self.tv.delete(*self.tv.get_children())
        self.parejas_duplicadas.clear()
        self.progress.start(10)
        incluir_calidades = self.incluir_calidades_var.get()
        self.status_var.set(f"Escaneando {len(self.rutas_a_escanear)} ubicaciones...")
        threading.Thread(
            target=self._escanear_duplicados,
            args=(list(self.rutas_a_escanear), incluir_calidades),
            daemon=True
        ).start()

    def _escanear_duplicados(self, lista_rutas, incluir_calidades):
        try:
            por_tamano = {}
            todos_videos = []
            archivos_vistos = set()

            for raiz in lista_rutas:
                for root, dirs, files in os.walk(raiz):
                    dirs[:] = [d for d in dirs if d.lower() not in CARPETAS_SISTEMA_IGNORAR]
                    for f in files:
                        if os.path.splitext(f)[1].lower() in EXTS_VIDEO:
                            ruta = os.path.normpath(os.path.join(root, f))
                            ruta_key = ruta.lower()
                            if ruta_key in archivos_vistos:
                                continue
                            archivos_vistos.add(ruta_key)
                            try:
                                tam = os.path.getsize(ruta)
                                if tam > 0:
                                    por_tamano.setdefault(tam, []).append(ruta)
                                    if incluir_calidades:
                                        todos_videos.append((ruta, tam))
                            except OSError:
                                continue

            candidatos = [rutas for rutas in por_tamano.values() if len(rutas) > 1]
            self.after(0, lambda: self.status_var.set(f"Verificando huella digital en {len(candidatos)} grupos exactos..."))

            parejas = []
            pares_registrados = set()

            # 1. Duplicados exactos (mismo tamaño + mismo hash rápido)
            for grupo in candidatos:
                por_hash = {}
                for ruta in grupo:
                    try:
                        h = hash_rapido_video(ruta)
                        por_hash.setdefault(h, []).append(ruta)
                    except OSError:
                        continue

                for rutas_iguales in por_hash.values():
                    if len(rutas_iguales) > 1:
                        base = rutas_iguales[0]
                        for dup in rutas_iguales[1:]:
                            par_id = tuple(sorted((base.lower(), dup.lower())))
                            if par_id not in pares_registrados:
                                pares_registrados.add(par_id)
                                parejas.append(("Idéntico", base, dup))

            # 2. Duplicados de distinta calidad (1080p vs 4K) por título limpio + duración
            if incluir_calidades:
                self.after(0, lambda: self.status_var.set("Buscando versiones de distinta calidad (1080p vs 4K)..."))
                por_titulo = {}
                for ruta, tam in todos_videos:
                    titulo_limpio = normalizar_titulo_video(os.path.basename(ruta))
                    if len(titulo_limpio) >= 3:
                        por_titulo.setdefault(titulo_limpio, []).append((ruta, tam))

                for titulo_limpio, lista_items in por_titulo.items():
                    if len(lista_items) < 2:
                        continue
                    con_duracion = []
                    for ruta, tam in lista_items:
                        dur = obtener_duracion_segundos(ruta)
                        con_duracion.append((ruta, tam, dur))

                    for i in range(len(con_duracion)):
                        for j in range(i + 1, len(con_duracion)):
                            r1, t1, d1 = con_duracion[i]
                            r2, t2, d2 = con_duracion[j]
                            par_id = tuple(sorted((r1.lower(), r2.lower())))
                            if par_id in pares_registrados:
                                continue
                            # Coinciden si la duración es prácticamente igual (margen 3 seg) o ambos sin leer
                            if (d1 > 0 and d2 > 0 and abs(d1 - d2) <= 3) or (d1 == 0 and d2 == 0):
                                pares_registrados.add(par_id)
                                parejas.append(("1080p / 4K", r1, r2))

            self.after(0, lambda: self._mostrar_resultados(parejas))
        except Exception as e:
            self.after(0, lambda: messagebox.showerror("Error", str(e)))
        finally:
            self.after(0, self.progress.stop)

    def _mostrar_resultados(self, parejas):
        self.parejas_duplicadas = parejas
        if not parejas:
            self.status_var.set("Búsqueda finalizada: 0 vídeos duplicados encontrados.")
            messagebox.showinfo("Sin duplicados", "No se encontraron archivos de vídeo duplicados.")
            return

        self.status_var.set(f"Encontradas {len(parejas)} parejas de vídeos duplicados.")
        for idx, (tipo, ruta_a, ruta_b) in enumerate(parejas):
            tam_a = tamano_legible(os.path.getsize(ruta_a))
            tam_b = tamano_legible(os.path.getsize(ruta_b))
            tamanos_txt = tam_a if tam_a == tam_b else f"{tam_a} / {tam_b}"
            self.tv.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(
                    tipo,
                    os.path.basename(ruta_a),
                    tamanos_txt,
                    os.path.dirname(ruta_a),
                    os.path.dirname(ruta_b)
                )
            )
        self.tv.selection_set("0")

    def _al_seleccionar_pareja(self, _event):
        sel = self.tv.selection()
        if not sel:
            return
        idx = int(sel[0])
        _, ruta_a, ruta_b = self.parejas_duplicadas[idx]

        self.status_var.set("Generando vista previa de fotogramas...")
        threading.Thread(target=self._cargar_previews_async, args=(ruta_a, ruta_b), daemon=True).start()

    def _cargar_previews_async(self, ruta_a, ruta_b):
        info_a = extraer_info_y_frame(ruta_a)
        info_b = extraer_info_y_frame(ruta_b)
        self.after(0, lambda: self._actualizar_ui_previews(info_a, info_b))

    def _actualizar_ui_previews(self, info_a, info_b):
        self.img_ref_a = info_a["imagen"]
        self.img_ref_b = info_b["imagen"]

        for panel, info, img_ref in [(self.panel_a, info_a, self.img_ref_a), (self.panel_b, info_b, self.img_ref_b)]:
            panel["ruta_actual"] = info["ruta"]
            panel["nombre"].config(text=f"Archivo: {info['nombre']}")
            panel["meta"].config(text=f"Resolución: {info['resolucion']}  |  Duración: {info['duracion']}  |  Tamaño: {info['tamano']}")
            panel["ruta"].config(text=f"Ruta: {info['ruta']}")

            if img_ref:
                panel["img"].config(image=img_ref, text="", width=360, height=202)
            else:
                panel["img"].config(image="", text="No se pudo extraer fotograma", width=50, height=13)

        self.status_var.set("Vista previa cargada. Compara ambas columnas antes de eliminar.")

    def _abrir_carpeta(self, lado):
        panel = self.panel_a if lado == "A" else self.panel_b
        ruta = panel["ruta_actual"]
        if ruta and os.path.exists(os.path.dirname(ruta)):
            os.startfile(os.path.dirname(ruta))

    def _reproducir_video(self, lado):
        panel = self.panel_a if lado == "A" else self.panel_b
        ruta = panel["ruta_actual"]
        if ruta and os.path.exists(ruta):
            os.startfile(ruta)

    def _borrar_copia(self, lado):
        sel = self.tv.selection()
        if not sel:
            return
        panel = self.panel_a if lado == "A" else self.panel_b
        ruta = panel["ruta_actual"]
        if not ruta or not os.path.exists(ruta):
            messagebox.showwarning("Aviso", "El archivo ya no existe.")
            return

        es_red = ruta.startswith("\\\\")
        aviso = (
            f"ATENCIÓN: Al estar en red, Windows lo borrará PERMANENTEMENTE (sin Papelera).\n\n¿Eliminar Copia {lado}?\n{ruta}"
            if es_red else
            f"¿Enviar la Copia {lado} a la Papelera de reciclaje?\n\n{ruta}"
        )

        if not messagebox.askyesno("Confirmar eliminación", aviso):
            return

        if eliminar_archivo_seguro(ruta):
            self.tv.delete(sel[0])
            panel["img"].config(image="", text="Archivo eliminado", width=50, height=13)
            panel["ruta_actual"] = None
            messagebox.showinfo("Eliminado", "El vídeo se ha eliminado correctamente.")
        else:
            messagebox.showerror("Error", "No se pudo eliminar el archivo (comprueba permisos de escritura en red).")


if __name__ == "__main__":
    app = BuscadorVideosDuplicados()
    app.mainloop()
