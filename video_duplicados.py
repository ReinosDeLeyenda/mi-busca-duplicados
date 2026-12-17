import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from video_utils import (
    EXTS_VIDEO,
    HashCacheDB,
    detectar_idiomas,
    listar_unidades_windows,
    es_ruta_red,
    enviar_a_papelera_solo,
    eliminar_permanente,
    abrir_ruta_sistema,
    tamano_legible,
    normalizar_titulo_video,
    obtener_duracion_segundos,
    hash_rapido_video,
    hash_completo_video,
    extraer_info_y_frame,
    cargar_config,
    guardar_config,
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
        self.geometry("1180x860")
        self.minsize(1020, 770)

        cfg = cargar_config()
        self.cache_db = HashCacheDB()
        self.rutas_a_escanear = []
        self.rutas_ignoradas = []
        self.parejas_duplicadas = []
        self.img_ref_a = None
        self.img_ref_b = None
        self.incluir_calidades_var = tk.BooleanVar(value=cfg.get("incluir_calidades", True))
        self.ignorar_idiomas_var = tk.BooleanVar(value=cfg.get("ignorar_idiomas", True))
        self.hash_completo_var = tk.BooleanVar(value=cfg.get("hash_completo", False))

        self._construir_ui()
        self._restaurar_listas_config(cfg)
        self.protocol("WM_DELETE_WINDOW", self._al_cerrar)

    def _construir_ui(self):
        top_container = ttk.Frame(self, padding=(10, 8, 10, 4))
        top_container.pack(fill=tk.X)
        top_container.columnconfigure(0, weight=3)
        top_container.columnconfigure(1, weight=2)

        rutas_frame = ttk.LabelFrame(top_container, text="1. Discos, Carpetas y Red a Escanear", padding=8)
        rutas_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        ctrl_col = ttk.Frame(rutas_frame)
        ctrl_col.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))

        ttk.Button(ctrl_col, text="➕ Añadir Carpeta / Disco / Red", command=self._agregar_desde_explorador).pack(fill=tk.X, pady=2)
        ttk.Button(ctrl_col, text="💽 Añadir Todos los Discos", command=self._agregar_todas_unidades).pack(fill=tk.X, pady=2)

        red_row = ttk.Frame(ctrl_col)
        red_row.pack(fill=tk.X, pady=2)
        self.entry_ruta = ttk.Entry(red_row, width=26)
        self.entry_ruta.pack(side=tk.LEFT, padx=(0, 4))
        self.entry_ruta.insert(0, r"\\Servidor\Carpeta")
        ttk.Button(red_row, text="Añadir", command=self._agregar_ruta_manual).pack(side=tk.LEFT)

        ttk.Checkbutton(
            ctrl_col,
            text="Incluir distinta calidad (1080p vs 4K)",
            variable=self.incluir_calidades_var
        ).pack(anchor="w", pady=(3, 0))

        ttk.Checkbutton(
            ctrl_col,
            text="Ignorar diferentes idiomas (Latino / Cast / VOSE)",
            variable=self.ignorar_idiomas_var
        ).pack(anchor="w", pady=(1, 0))

        ttk.Checkbutton(
            ctrl_col,
            text="Hash SHA-256 completo (con caché SQLite)",
            variable=self.hash_completo_var
        ).pack(anchor="w", pady=(1, 0))

        list_col = ttk.Frame(rutas_frame)
        list_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.listbox_rutas = tk.Listbox(list_col, height=6, selectmode=tk.EXTENDED)
        self.listbox_rutas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb_r = ttk.Scrollbar(list_col, orient=tk.VERTICAL, command=self.listbox_rutas.yview)
        self.listbox_rutas.configure(yscrollcommand=sb_r.set)
        sb_r.pack(side=tk.RIGHT, fill=tk.Y)

        action_col = ttk.Frame(rutas_frame)
        action_col.pack(side=tk.RIGHT, fill=tk.Y, padx=(8, 0))
        ttk.Button(action_col, text="❌ Quitar", command=self._quitar_ruta).pack(fill=tk.X, pady=2)
        ttk.Button(action_col, text="🧹 Limpiar", command=self._limpiar_rutas).pack(fill=tk.X, pady=2)
        ttk.Button(action_col, text="🔍 BUSCAR", command=self.iniciar_busqueda).pack(fill=tk.X, pady=(12, 0))

        ign_frame = ttk.LabelFrame(top_container, text="2. Carpetas o Patrones a Ignorar", padding=8)
        ign_frame.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        ign_ctrl = ttk.Frame(ign_frame)
        ign_ctrl.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))

        ttk.Button(ign_ctrl, text="🚫 Ignorar Carpeta (Explorador)", command=self._agregar_ignorada_explorador).pack(fill=tk.X, pady=2)

        ign_row = ttk.Frame(ign_ctrl)
        ign_row.pack(fill=tk.X, pady=2)
        self.entry_ignorar = ttk.Entry(ign_row, width=20)
        self.entry_ignorar.pack(side=tk.LEFT, padx=(0, 4))
        self.entry_ignorar.insert(0, "Cinematics")
        ttk.Button(ign_row, text="Ignorar", command=self._agregar_ignorada_manual).pack(side=tk.LEFT)

        ttk.Label(ign_ctrl, text="Ej: ruta completa o nombre\n(wow, extras, samples...)", font=("Segoe UI", 8), foreground="#555555").pack(anchor="w", pady=(2, 0))

        ign_list_col = ttk.Frame(ign_frame)
        ign_list_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.listbox_ignoradas = tk.Listbox(ign_list_col, height=6, selectmode=tk.EXTENDED)
        self.listbox_ignoradas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb_i = ttk.Scrollbar(ign_list_col, orient=tk.VERTICAL, command=self.listbox_ignoradas.yview)
        self.listbox_ignoradas.configure(yscrollcommand=sb_i.set)
        sb_i.pack(side=tk.RIGHT, fill=tk.Y)

        ign_act = ttk.Frame(ign_frame)
        ign_act.pack(side=tk.RIGHT, fill=tk.Y, padx=(8, 0))
        ttk.Button(ign_act, text="❌ Quitar", command=self._quitar_ignorada).pack(fill=tk.X, pady=2)
        ttk.Button(ign_act, text="🧹 Limpiar", command=self._limpiar_ignoradas).pack(fill=tk.X, pady=2)

        status_bar = ttk.Frame(self, padding=(10, 2))
        status_bar.pack(fill=tk.X)
        self.status_var = tk.StringVar(value="Listo. (ROJO = Hash SHA-256 idéntico | Caché SQLite activa)")
        ttk.Label(status_bar, textvariable=self.status_var, font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
        self.progress = ttk.Progressbar(status_bar, mode="indeterminate", length=200)
        self.progress.pack(side=tk.RIGHT)

        list_frame = ttk.LabelFrame(self, text="3. Parejas de Vídeos Duplicados Detectados (Rojo = Hash Idéntico)", padding=8)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)

        cols = ("tipo", "archivo", "tamanos", "carpeta_a", "carpeta_b")
        self.tv = ttk.Treeview(list_frame, columns=cols, show="headings", height=6, selectmode="browse")
        self.tv.heading("tipo", text="Coincidencia / Hash")
        self.tv.heading("archivo", text="Archivo")
        self.tv.heading("tamanos", text="Tamaños (A / B)")
        self.tv.heading("carpeta_a", text="Ubicación Copia A")
        self.tv.heading("carpeta_b", text="Ubicación Copia B")

        self.tv.column("tipo", width=155, anchor=tk.CENTER)
        self.tv.column("archivo", width=220)
        self.tv.column("tamanos", width=130, anchor=tk.CENTER)
        self.tv.column("carpeta_a", width=310)
        self.tv.column("carpeta_b", width=310)

        self.tv.tag_configure("hash_exacto", background="#ffd6d6", foreground="#990000")
        self.tv.tag_configure("hash_probable", background="#ffedd5", foreground="#9a3412")
        self.tv.tag_configure("calidad_distinta", background="#ffffff", foreground="#1f2937")

        sb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.tv.bind("<<TreeviewSelect>>", self._al_seleccionar_pareja)

        comp_frame = ttk.Frame(self, padding=(10, 0, 10, 10))
        comp_frame.pack(fill=tk.BOTH, expand=False)
        comp_frame.columnconfigure(0, weight=1, uniform="cols")
        comp_frame.columnconfigure(1, weight=1, uniform="cols")

        self.panel_a = self._crear_columna_preview(comp_frame, "COPIA A (Izquierda)", 0, "A")
        self.panel_b = self._crear_columna_preview(comp_frame, "COPIA B (Derecha)", 1, "B")
    def _restaurar_listas_config(self, cfg):
        for r in cfg.get("rutas_escanear", []):
            if os.path.exists(r) and r not in self.rutas_a_escanear:
                self.rutas_a_escanear.append(r)
                self.listbox_rutas.insert(tk.END, r)
        for ign in cfg.get("rutas_ignoradas", []):
            if ign not in self.rutas_ignoradas:
                self.rutas_ignoradas.append(ign)
                self.listbox_ignoradas.insert(tk.END, ign)

    def _persistir_config(self):
        guardar_config(
            self.rutas_a_escanear,
            self.rutas_ignoradas,
            self.incluir_calidades_var.get(),
            self.ignorar_idiomas_var.get(),
            self.hash_completo_var.get()
        )

    def _al_cerrar(self):
        self._persistir_config()
        self.destroy()

    def _crear_columna_preview(self, parent, titulo, col_idx, lado):
        box = ttk.LabelFrame(parent, text=titulo, padding=10)
        box.grid(row=0, column=col_idx, sticky="nsew", padx=(0 if col_idx == 0 else 6, 6 if col_idx == 0 else 0))

        canvas_img = tk.Label(box, text="Selecciona un duplicado arriba\npara ver el fotograma", bg="#1e1e1e", fg="#aaaaaa", width=48, height=12)
        canvas_img.pack(pady=(0, 8))

        lbl_nombre = ttk.Label(box, text="Archivo: -", font=("Segoe UI", 9, "bold"), wraplength=500)
        lbl_nombre.pack(anchor="w")

        lbl_meta = ttk.Label(box, text="Resolución: - | Duración: - | Tamaño: -", foreground="#444444")
        lbl_meta.pack(anchor="w", pady=2)

        lbl_ruta = ttk.Label(box, text="Ruta: -", font=("Segoe UI", 8), foreground="#666666", wraplength=500)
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
        for idx in reversed(list(self.listbox_rutas.curselection())):
            self.listbox_rutas.delete(idx)
            del self.rutas_a_escanear[idx]

    def _limpiar_rutas(self):
        self.listbox_rutas.delete(0, tk.END)
        self.rutas_a_escanear.clear()

    def _registrar_ignorada(self, patron):
        p = patron.strip()
        if not p:
            return
        if os.path.isabs(p) or p.startswith("\\\\"):
            p = os.path.normpath(p)
        if p not in self.rutas_ignoradas:
            self.rutas_ignoradas.append(p)
            self.listbox_ignoradas.insert(tk.END, p)

    def _agregar_ignorada_explorador(self):
        carpeta = filedialog.askdirectory(title="Selecciona carpeta a ignorar")
        if carpeta:
            self._registrar_ignorada(carpeta)

    def _agregar_ignorada_manual(self):
        self._registrar_ignorada(self.entry_ignorar.get())
        self.entry_ignorar.delete(0, tk.END)

    def _quitar_ignorada(self):
        for idx in reversed(list(self.listbox_ignoradas.curselection())):
            self.listbox_ignoradas.delete(idx)
            del self.rutas_ignoradas[idx]

    def _limpiar_ignoradas(self):
        self.listbox_ignoradas.delete(0, tk.END)
        self.rutas_ignoradas.clear()

    def _debe_ignorar_ruta(self, ruta_carpeta, ignoradas_norm):
        ruta_low = os.path.normpath(ruta_carpeta).lower()
        partes = set(ruta_low.split(os.sep))
        for ign in ignoradas_norm:
            if os.path.isabs(ign) or ign.startswith("\\\\"):
                if ruta_low == ign or ruta_low.startswith(ign + os.sep):
                    return True
            else:
                if ign in partes or ign in os.path.basename(ruta_low):
                    return True
        return False

    def iniciar_busqueda(self):
        if not self.rutas_a_escanear:
            messagebox.showinfo("Sin rutas", "Añade al menos un disco o carpeta antes de buscar.")
            return
        self._persistir_config()
        self.tv.delete(*self.tv.get_children())
        self.parejas_duplicadas.clear()
        self.progress.start(10)
        incluir_calidades = self.incluir_calidades_var.get()
        ignorar_idiomas = self.ignorar_idiomas_var.get()
        usar_hash_completo = self.hash_completo_var.get()
        ignoradas_norm = [os.path.normpath(x).lower() if (os.path.isabs(x) or x.startswith("\\\\")) else x.lower() for x in self.rutas_ignoradas]
        self.status_var.set(f"Escaneando {len(self.rutas_a_escanear)} ubicaciones...")
        threading.Thread(
            target=self._escanear_duplicados,
            args=(list(self.rutas_a_escanear), ignoradas_norm, incluir_calidades, ignorar_idiomas, usar_hash_completo),
            daemon=True
        ).start()

    def _insertar_pareja_en_vivo(self, tipo, tag_color, ruta_a, ruta_b):
        idx = len(self.parejas_duplicadas)
        self.parejas_duplicadas.append((tipo, tag_color, ruta_a, ruta_b))
        try:
            tam_a = tamano_legible(os.path.getsize(ruta_a))
            tam_b = tamano_legible(os.path.getsize(ruta_b))
            tamanos_txt = tam_a if tam_a == tam_b else f"{tam_a} / {tam_b}"
        except OSError:
            tamanos_txt = "?"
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
            ),
            tags=(tag_color,)
        )
        if idx == 0:
            self.tv.selection_set("0")

    def _obtener_hash_con_cache(self, ruta, usar_hash_completo):
        st = os.stat(ruta)
        tam, mtime = st.st_size, st.st_mtime
        h = self.cache_db.obtener_hash(ruta, tam, mtime, completo=usar_hash_completo)
        if h:
            return h, True
        func = hash_completo_video if usar_hash_completo else hash_rapido_video
        h = func(ruta)
        self.cache_db.guardar_hash(ruta, tam, mtime, h, completo=usar_hash_completo)
        return h, False
    def _escanear_duplicados(self, lista_rutas, ignoradas_norm, incluir_calidades, ignorar_idiomas, usar_hash_completo):
        try:
            por_tamano = {}
            todos_videos = []
            archivos_vistos = set()

            for raiz in lista_rutas:
                for root, dirs, files in os.walk(raiz):
                    if self._debe_ignorar_ruta(root, ignoradas_norm):
                        dirs[:] = []
                        continue
                    dirs[:] = [
                        d for d in dirs
                        if d.lower() not in CARPETAS_SISTEMA_IGNORAR
                        and not self._debe_ignorar_ruta(os.path.join(root, d), ignoradas_norm)
                    ]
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
            total_cand = len(candidatos)
            modo_txt = "SHA-256 completo" if usar_hash_completo else "SHA-256 rápido"
            pares_registrados = set()
            en_cache = 0

            for idx_g, grupo in enumerate(candidatos, 1):
                nombre_muestra = os.path.basename(grupo[0])
                self.after(0, lambda i=idx_g, t=total_cand, n=nombre_muestra, c=en_cache: self.status_var.set(
                    f"[{i}/{t}] {modo_txt} (Caché: {c}): {n}"
                ))
                por_hash = {}
                for ruta in grupo:
                    try:
                        h, desde_cache = self._obtener_hash_con_cache(ruta, usar_hash_completo)
                        if desde_cache:
                            en_cache += 1
                        por_hash.setdefault(h, []).append(ruta)
                    except OSError:
                        continue

                for h_val, rutas_iguales in por_hash.items():
                    if len(rutas_iguales) > 1:
                        base = rutas_iguales[0]
                        for dup in rutas_iguales[1:]:
                            par_id = tuple(sorted((base.lower(), dup.lower())))
                            if par_id not in pares_registrados:
                                pares_registrados.add(par_id)
                                etiqueta = f"IDÉNTICO [{h_val[:8]}]" if usar_hash_completo else f"PROBABLE [{h_val[:8]}]"
                                tag_css = "hash_exacto" if usar_hash_completo else "hash_probable"
                                item = (etiqueta, tag_css, base, dup)
                                self.after(0, lambda it=item: self._insertar_pareja_en_vivo(*it))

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
                        idiomas = detectar_idiomas(ruta) if ignorar_idiomas else set()
                        con_duracion.append((ruta, tam, dur, idiomas))

                    for i in range(len(con_duracion)):
                        for j in range(i + 1, len(con_duracion)):
                            r1, t1, d1, id1 = con_duracion[i]
                            r2, t2, d2, id2 = con_duracion[j]
                            par_id = tuple(sorted((r1.lower(), r2.lower())))
                            if par_id in pares_registrados:
                                continue
                            if ignorar_idiomas and id1 and id2 and id1 != id2:
                                continue
                            if (d1 > 0 and d2 > 0 and abs(d1 - d2) <= 3) or (d1 == 0 and d2 == 0):
                                pares_registrados.add(par_id)
                                item = ("1080p / 4K", "calidad_distinta", r1, r2)
                                self.after(0, lambda it=item: self._insertar_pareja_en_vivo(*it))

            self.after(0, lambda: self._finalizar_busqueda(en_cache))
        except Exception as e:
            self.after(0, lambda: messagebox.showerror("Error", str(e)))
        finally:
            self.after(0, self.progress.stop)

    def _finalizar_busqueda(self, en_cache):
        if not self.parejas_duplicadas:
            self.status_var.set(f"Finalizado: 0 duplicados (Hashes reutilizados desde caché: {en_cache}).")
            messagebox.showinfo("Sin duplicados", "No se encontraron archivos de vídeo duplicados.")
            return
        total_hash = sum(1 for p in self.parejas_duplicadas if p[1] == "hash_exacto")
        self.status_var.set(
            f"Finalizado: {len(self.parejas_duplicadas)} parejas ({total_hash} en ROJO por Hash | Caché usada: {en_cache})."
        )

    def _al_seleccionar_pareja(self, _event):
        sel = self.tv.selection()
        if not sel:
            return
        idx = int(sel[0])
        _, _, ruta_a, ruta_b = self.parejas_duplicadas[idx]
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
                panel["img"].config(image=img_ref, text="", width=340, height=190)
            else:
                panel["img"].config(image="", text="No se pudo extraer fotograma", width=48, height=12)
        self.status_var.set("Vista previa cargada. Compara ambas columnas antes de eliminar.")

    def _abrir_carpeta(self, lado):
        panel = self.panel_a if lado == "A" else self.panel_b
        ruta = panel["ruta_actual"]
        if ruta and os.path.exists(os.path.dirname(ruta)):
            abrir_ruta_sistema(os.path.dirname(ruta))

    def _reproducir_video(self, lado):
        panel = self.panel_a if lado == "A" else self.panel_b
        ruta = panel["ruta_actual"]
        if ruta and os.path.exists(ruta):
            abrir_ruta_sistema(ruta)

    def _borrar_copia(self, lado):
        sel = self.tv.selection()
        if not sel:
            return
        idx = int(sel[0])
        tipo_actual, tag_actual, ruta_a, ruta_b = self.parejas_duplicadas[idx]
        panel = self.panel_a if lado == "A" else self.panel_b
        ruta = panel["ruta_actual"]
        if not ruta or not os.path.exists(ruta):
            messagebox.showwarning("Aviso", "El archivo ya no existe.")
            return

        # Si era PROBABLE (solo 5 puntos), verificar SHA-256 al 100% antes de borrar
        if tag_actual == "hash_probable" and os.path.exists(ruta_a) and os.path.exists(ruta_b):
            self.status_var.set("Verificando SHA-256 completo (100% de los bytes) antes de borrar...")
            self.update_idletasks()
            try:
                ha, _ = self._obtener_hash_con_cache(ruta_a, usar_hash_completo=True)
                hb, _ = self._obtener_hash_con_cache(ruta_b, usar_hash_completo=True)
                if ha != hb:
                    self.status_var.set("¡ALERTA! Los archivos NO son idénticos al 100%.")
                    if not messagebox.askyesno(
                        "⚠️ Archivos diferentes detectados",
                        "La verificación SHA-256 del 100% indica que ambos archivos tienen bytes distintos "
                        "(aunque coincidían en los 5 puntos de muestreo).\n\n"
                        f"¿Seguro que quieres continuar con el borrado de la Copia {lado}?\n{ruta}",
                        icon="warning"
                    ):
                        return
                else:
                    self.status_var.set("Verificado: SHA-256 idéntico al 100%.")
            except Exception as e:
                messagebox.showerror("Error verificando hash", f"No se pudo verificar el archivo al 100%:\n{e}")
                return

        # Comprobar si es unidad de red (UNC o unidad mapeada Z:\ / /mnt)
        if es_ruta_red(ruta):
            aviso_red = (
                f"ATENCIÓN: '{ruta}' está en una unidad de red o volumen externo sin Papelera.\n\n"
                "El archivo se eliminará PERMANENTEMENTE y no se podrá recuperar.\n\n"
                f"¿Eliminar definitivamente la Copia {lado}?"
            )
            if not messagebox.askyesno("Confirmar borrado permanente", aviso_red, icon="warning"):
                return
            ok, err = eliminar_permanente(ruta)
            if ok:
                self._marcar_eliminado_ui(sel[0], panel, "Eliminado permanentemente.")
            else:
                messagebox.showerror("Error", f"No se pudo eliminar el archivo:\n{err}")
            return

        # Disco local: intentar Papelera primero y pedir permiso explícito si falla
        if not messagebox.askyesno("Confirmar eliminación", f"¿Enviar la Copia {lado} a la Papelera de reciclaje?\n\n{ruta}"):
            return

        ok, err = enviar_a_papelera_solo(ruta)
        if ok:
            self._marcar_eliminado_ui(sel[0], panel, "Movido a la Papelera de reciclaje.")
        else:
            permiso_def = messagebox.askyesno(
                "No se pudo enviar a la Papelera",
                f"Windows/Sistema no pudo mover el archivo a la Papelera:\n{err}\n\n"
                f"¿Deseas BORRARLO DEFINITIVAMENTE (sin recuperación)?\n{ruta}",
                icon="warning"
            )
            if permiso_def:
                ok_perm, err_perm = eliminar_permanente(ruta)
                if ok_perm:
                    self._marcar_eliminado_ui(sel[0], panel, "Eliminado permanentemente.")
                else:
                    messagebox.showerror("Error", f"No se pudo borrar el archivo:\n{err_perm}")

    def _marcar_eliminado_ui(self, item_id, panel, msg):
        self.tv.delete(item_id)
        panel["img"].config(image="", text="Archivo eliminado", width=48, height=12)
        panel["ruta_actual"] = None
        self.status_var.set(msg)
        messagebox.showinfo("Eliminado", msg)

if __name__ == "__main__":
    app = BuscadorVideosDuplicados()
    app.mainloop()

