"""
pdf_ocr_gui.py
==============
Interfaz gráfica (Tkinter) para pdf_ocr_tools.py.
Dos pestañas:
  • Convertir OCR  – procesa un directorio de PDFs.
  • Buscar en PDF  – busca una cadena en páginas específicas.

Ejecutar:
  python pdf_ocr_gui.py
"""

from __future__ import annotations

import json
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional

# ── Importar lógica del módulo principal ────────────────────────────────────
try:
    from pdf_ocr_tools import buscar_en_pdf, procesar_directorio, procesar_pdfs
except ImportError:
    messagebox.showerror(
        "Error de importación",
        "No se encontró 'pdf_ocr_tools.py'.\n"
        "Asegúrate de que esté en el mismo directorio que esta GUI.",
    )
    raise SystemExit(1)


# ============================================================================
# Paleta de colores y constantes de estilo
# ============================================================================
FONDO         = "#1C1C2E"      # azul marino muy oscuro
FONDO_PANEL   = "#252540"      # panel ligeramente más claro
FONDO_ENTRADA = "#0F0F1E"      # campo de texto oscuro
ACENTO        = "#7C5CBF"      # violeta principal
ACENTO_HOVER  = "#9B7FD4"      # violeta claro (hover)
ACENTO_OK     = "#4CAF82"      # verde éxito
ACENTO_ERROR  = "#E05C6B"      # rojo error
ACENTO_WARN   = "#F0A050"      # naranja advertencia
TEXTO         = "#E8E8F0"      # texto principal
TEXTO_DIM     = "#8888AA"      # texto secundario
BORDE         = "#3A3A5C"      # bordes sutiles

FUENTE_TITULO  = ("Georgia", 18, "bold")
FUENTE_SUBTIT  = ("Georgia", 11, "italic")
FUENTE_LABEL   = ("Consolas", 10)
FUENTE_BOTON   = ("Consolas", 10, "bold")
FUENTE_LOG     = ("Consolas", 9)
FUENTE_TAB     = ("Consolas", 10, "bold")

PAD = 12


# ============================================================================
# Componentes reutilizables
# ============================================================================

def _entrada_con_boton(
    padre: tk.Widget,
    variable: tk.StringVar,
    texto_boton: str,
    comando,
    row: int,
    label: str,
) -> None:
    """Fila: Label | Entry | Button en un grid."""
    tk.Label(
        padre, text=label, font=FUENTE_LABEL,
        bg=FONDO_PANEL, fg=TEXTO_DIM, anchor="w",
    ).grid(row=row, column=0, sticky="w", padx=(PAD, 6), pady=4)

    entry = tk.Entry(
        padre, textvariable=variable, font=FUENTE_LABEL,
        bg=FONDO_ENTRADA, fg=TEXTO, insertbackground=ACENTO,
        relief="flat", bd=0,
        highlightthickness=1, highlightbackground=BORDE,
        highlightcolor=ACENTO,
    )
    entry.grid(row=row, column=1, sticky="ew", pady=4)

    _boton(padre, texto_boton, comando, width=10).grid(
        row=row, column=2, padx=(6, PAD), pady=4,
    )


def _boton(
    padre: tk.Widget,
    texto: str,
    comando,
    width: int = 18,
    color: str = ACENTO,
) -> tk.Button:
    btn = tk.Button(
        padre, text=texto, command=comando,
        font=FUENTE_BOTON, bg=color, fg=TEXTO,
        activebackground=ACENTO_HOVER, activeforeground=TEXTO,
        relief="flat", bd=0, cursor="hand2",
        padx=10, pady=6, width=width,
    )
    btn.bind("<Enter>", lambda e: btn.config(bg=ACENTO_HOVER))
    btn.bind("<Leave>", lambda e: btn.config(bg=color))
    return btn


def _log_widget(padre: tk.Widget) -> tk.Text:
    """Área de log de solo lectura con scrollbar."""
    frame = tk.Frame(padre, bg=FONDO_PANEL)
    frame.pack(fill="both", expand=True, padx=PAD, pady=(0, PAD))

    txt = tk.Text(
        frame, font=FUENTE_LOG,
        bg=FONDO_ENTRADA, fg=TEXTO,
        insertbackground=ACENTO,
        relief="flat", bd=0,
        highlightthickness=1, highlightbackground=BORDE,
        state="disabled", wrap="word",
    )
    scroll = ttk.Scrollbar(frame, orient="vertical", command=txt.yview)
    txt.configure(yscrollcommand=scroll.set)

    scroll.pack(side="right", fill="y")
    txt.pack(side="left", fill="both", expand=True)

    # Tags de color para el log
    txt.tag_config("ok",    foreground=ACENTO_OK)
    txt.tag_config("error", foreground=ACENTO_ERROR)
    txt.tag_config("warn",  foreground=ACENTO_WARN)
    txt.tag_config("info",  foreground=TEXTO_DIM)
    txt.tag_config("titulo",foreground=ACENTO, font=("Consolas", 9, "bold"))

    return txt


def _escribir_log(widget: tk.Text, mensaje: str, tag: str = "") -> None:
    widget.config(state="normal")
    widget.insert("end", mensaje + "\n", tag)
    widget.see("end")
    widget.config(state="disabled")


def _limpiar_log(widget: tk.Text) -> None:
    widget.config(state="normal")
    widget.delete("1.0", "end")
    widget.config(state="disabled")


# ============================================================================
# Pestaña 1 – Conversión OCR
# ============================================================================

class PestañaOCR(tk.Frame):
    def __init__(self, padre: tk.Widget) -> None:
        super().__init__(padre, bg=FONDO)

        self._archivos     = []          # lista de rutas de PDFs seleccionados
        self._dir_salida   = tk.StringVar()
        self._idioma       = tk.StringVar(value="spa+eng")
        self._forzar_ocr   = tk.BooleanVar(value=False)
        self._en_proceso   = False

        self._construir_ui()

    # ── Construcción ───────────────────────────────────────────────────────

    def _construir_ui(self) -> None:
        # Encabezado
        tk.Label(
            self, text="Conversión OCR", font=FUENTE_TITULO,
            bg=FONDO, fg=ACENTO,
        ).pack(anchor="w", padx=PAD, pady=(PAD, 0))
        tk.Label(
            self,
            text="Elige archivos sueltos o una carpeta y genera versiones con texto buscable.",
            font=FUENTE_SUBTIT, bg=FONDO, fg=TEXTO_DIM,
        ).pack(anchor="w", padx=PAD, pady=(2, PAD))

        # ── Panel: selección de origen ──────────────────────────────────
        panel = tk.Frame(self, bg=FONDO_PANEL, bd=0)
        panel.pack(fill="x", padx=PAD, pady=(0, PAD))
        panel.columnconfigure(1, weight=1)

        # Botones para elegir archivos / carpeta
        tk.Label(
            panel, text="Origen:", font=FUENTE_LABEL,
            bg=FONDO_PANEL, fg=TEXTO_DIM, anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=(PAD, 6), pady=(PAD, 4))

        fila_origen = tk.Frame(panel, bg=FONDO_PANEL)
        fila_origen.grid(row=0, column=1, columnspan=2, sticky="w", pady=(PAD, 4))

        _boton(fila_origen, "📄 Elegir archivos", self._seleccionar_archivos,
               width=18).pack(side="left", padx=(0, 8))
        _boton(fila_origen, "📂 Elegir carpeta", self._seleccionar_carpeta,
               width=18).pack(side="left", padx=(0, 8))
        _boton(fila_origen, "✖ Quitar", self._limpiar_seleccion,
               width=10, color="#3A3A5C").pack(side="left")

        # Lista de archivos seleccionados
        tk.Label(
            panel, text="Seleccionados:", font=FUENTE_LABEL,
            bg=FONDO_PANEL, fg=TEXTO_DIM, anchor="nw",
        ).grid(row=1, column=0, sticky="nw", padx=(PAD, 6), pady=4)

        marco_lista = tk.Frame(panel, bg=FONDO_PANEL)
        marco_lista.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(0, PAD), pady=4)

        self._lista = tk.Listbox(
            marco_lista, height=5, font=("Consolas", 9),
            bg=FONDO_ENTRADA, fg=TEXTO,
            selectbackground=ACENTO, selectforeground=TEXTO,
            relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDE,
            activestyle="none",
        )
        scroll_lista = ttk.Scrollbar(marco_lista, orient="vertical",
                                     command=self._lista.yview)
        self._lista.configure(yscrollcommand=scroll_lista.set)
        scroll_lista.pack(side="right", fill="y")
        self._lista.pack(side="left", fill="both", expand=True)

        self._etq_conteo = tk.Label(
            panel, text="0 archivo(s) seleccionado(s).", font=("Consolas", 9),
            bg=FONDO_PANEL, fg=TEXTO_DIM, anchor="w",
        )
        self._etq_conteo.grid(row=2, column=1, columnspan=2, sticky="w", padx=(0, PAD), pady=(0, 4))

        # Directorio de salida
        _entrada_con_boton(
            panel, self._dir_salida, "📂 Explorar",
            self._seleccionar_salida, row=3, label="Carpeta de salida:",
        )

        # Idioma + checkbox
        tk.Label(
            panel, text="Idioma Tesseract:", font=FUENTE_LABEL,
            bg=FONDO_PANEL, fg=TEXTO_DIM, anchor="w",
        ).grid(row=4, column=0, sticky="w", padx=(PAD, 6), pady=(4, PAD))

        fila_opc = tk.Frame(panel, bg=FONDO_PANEL)
        fila_opc.grid(row=4, column=1, columnspan=2, sticky="w", pady=(4, PAD))

        tk.Entry(
            fila_opc, textvariable=self._idioma, font=FUENTE_LABEL,
            bg=FONDO_ENTRADA, fg=TEXTO, insertbackground=ACENTO,
            relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDE,
            highlightcolor=ACENTO, width=18,
        ).pack(side="left", padx=(0, 20))

        tk.Checkbutton(
            fila_opc, text="Forzar OCR (reescribir texto existente)",
            variable=self._forzar_ocr,
            font=FUENTE_LABEL, bg=FONDO_PANEL, fg=TEXTO,
            activebackground=FONDO_PANEL, activeforeground=TEXTO,
            selectcolor=FONDO_ENTRADA,
        ).pack(side="left")

        # Separador
        tk.Frame(self, bg=BORDE, height=1).pack(fill="x", padx=PAD, pady=(0, PAD))

        # Botones acción
        fila_botones = tk.Frame(self, bg=FONDO)
        fila_botones.pack(fill="x", padx=PAD, pady=(0, PAD))

        self._btn_iniciar = _boton(fila_botones, "▶  Iniciar conversión", self._iniciar)
        self._btn_iniciar.pack(side="left", padx=(0, 10))

        _boton(
            fila_botones, "🗑  Limpiar log", self._limpiar,
            width=14, color="#3A3A5C",
        ).pack(side="left")

        # Barra de progreso (determinada: muestra porcentaje real)
        marco_barra = tk.Frame(self, bg=FONDO)
        marco_barra.pack(fill="x", padx=PAD, pady=(0, 2))

        self._barra = ttk.Progressbar(
            marco_barra, orient="horizontal", mode="determinate",
            maximum=100, value=0,
        )
        self._barra.pack(side="left", fill="x", expand=True)

        self._etq_pct = tk.Label(
            marco_barra, text="0%", font=("Consolas", 10, "bold"),
            bg=FONDO, fg=ACENTO, width=5,
        )
        self._etq_pct.pack(side="left", padx=(8, 0))

        # Etiqueta de estado
        self._etq_estado = tk.Label(
            self, text="Listo.", font=FUENTE_LABEL,
            bg=FONDO, fg=TEXTO_DIM, anchor="w",
        )
        self._etq_estado.pack(fill="x", padx=PAD, pady=(2, 4))

        # Log
        tk.Label(
            self, text="Registro de actividad", font=FUENTE_LABEL,
            bg=FONDO, fg=TEXTO_DIM, anchor="w",
        ).pack(fill="x", padx=PAD)
        self._log = _log_widget(self)

    # ── Selección de origen ─────────────────────────────────────────────────

    def _seleccionar_archivos(self) -> None:
        rutas = filedialog.askopenfilenames(
            title="Seleccionar archivos PDF",
            filetypes=[("Archivos PDF", "*.pdf"), ("Todos", "*.*")],
        )
        if rutas:
            for r in rutas:
                p = Path(r)
                if p not in self._archivos:
                    self._archivos.append(p)
            self._refrescar_lista()

    def _seleccionar_carpeta(self) -> None:
        carpeta = filedialog.askdirectory(title="Seleccionar carpeta con PDFs")
        if carpeta:
            pdfs = sorted(Path(carpeta).glob("*.pdf"))
            if not pdfs:
                messagebox.showinfo(
                    "Sin PDFs", f"No se encontraron archivos PDF en:\n{carpeta}"
                )
                return
            for p in pdfs:
                if p not in self._archivos:
                    self._archivos.append(p)
            self._refrescar_lista()

    def _limpiar_seleccion(self) -> None:
        # Si hay elementos marcados, quita solo esos; si no, limpia todo.
        seleccion = list(self._lista.curselection())
        if seleccion:
            for indice in reversed(seleccion):
                del self._archivos[indice]
        else:
            self._archivos.clear()
        self._refrescar_lista()

    def _refrescar_lista(self) -> None:
        self._lista.delete(0, "end")
        for p in self._archivos:
            self._lista.insert("end", f"  {p.name}")
        self._etq_conteo.config(
            text=f"{len(self._archivos)} archivo(s) seleccionado(s)."
        )

    def _seleccionar_salida(self) -> None:
        ruta = filedialog.askdirectory(title="Seleccionar directorio de salida")
        if ruta:
            self._dir_salida.set(ruta)

    def _limpiar(self) -> None:
        _limpiar_log(self._log)
        self._etq_estado.config(text="Listo.", fg=TEXTO_DIM)
        self._barra.config(value=0)
        self._etq_pct.config(text="0%")

    # ── Ejecución ────────────────────────────────────────────────────────────

    def _iniciar(self) -> None:
        if self._en_proceso:
            return

        salida = self._dir_salida.get().strip()

        if not self._archivos:
            messagebox.showwarning(
                "Falta dato",
                "Selecciona al menos un archivo PDF o una carpeta.",
            )
            return
        if not salida:
            messagebox.showwarning("Falta dato", "Selecciona la carpeta de salida.")
            return

        self._en_proceso = True
        self._btn_iniciar.config(state="disabled", bg="#3A3A5C")
        self._barra.config(value=0)
        self._etq_pct.config(text="0%")
        self._etq_estado.config(text="Procesando…", fg=ACENTO_WARN)
        _limpiar_log(self._log)

        _escribir_log(self._log, "═" * 50, "titulo")
        _escribir_log(self._log, f"  Archivos : {len(self._archivos)}", "info")
        _escribir_log(self._log, f"  Salida   : {salida}",  "info")
        _escribir_log(self._log, f"  Idioma   : {self._idioma.get()}", "info")
        _escribir_log(self._log, f"  Forzar   : {self._forzar_ocr.get()}", "info")
        _escribir_log(self._log, "═" * 50, "titulo")

        hilo = threading.Thread(target=self._ejecutar_ocr, daemon=True)
        hilo.start()

    def _ejecutar_ocr(self) -> None:
        try:
            procesar_pdfs(
                archivos=list(self._archivos),
                dir_salida=self._dir_salida.get().strip(),
                idioma=self._idioma.get().strip() or "spa+eng",
                forzar_ocr=self._forzar_ocr.get(),
                callback_progreso=self._on_progreso,
            )
        except Exception as exc:  # pylint: disable=broad-except
            self.after(0, self._mostrar_error, str(exc))

    # ── Manejo de progreso (se llama desde el hilo de trabajo) ───────────────

    def _on_progreso(self, evento: dict) -> None:
        # Reenviar al hilo de la GUI con after()
        self.after(0, self._aplicar_progreso, evento)

    def _aplicar_progreso(self, ev: dict) -> None:
        tipo = ev.get("tipo")

        if tipo == "archivo_inicio":
            self._actualizar_barra(ev["porcentaje"])
            self._etq_estado.config(
                text=f"Convirtiendo ({ev['indice']}/{ev['total']}): {ev['nombre']}",
                fg=ACENTO_WARN,
            )
            _escribir_log(
                self._log,
                f"\n[{ev['porcentaje']:3d}%] ▶ {ev['nombre']}  ({ev['indice']}/{ev['total']})",
                "titulo",
            )

        elif tipo == "pagina":
            self._actualizar_barra(ev["porcentaje"])
            self._etq_estado.config(
                text=f"{ev['nombre']} — página {ev['pagina']}/{ev['paginas']}",
                fg=ACENTO_WARN,
            )

        elif tipo == "archivo_ok":
            self._actualizar_barra(ev["porcentaje"])
            _escribir_log(self._log, f"        ✓ Convertido correctamente", "ok")

        elif tipo == "archivo_error":
            self._actualizar_barra(ev["porcentaje"])
            _escribir_log(self._log, f"        ✗ {ev['motivo']}", "error")

        elif tipo == "fin":
            self._finalizar(ev["exitosos"], ev["problematicos"])

    def _actualizar_barra(self, porcentaje: int) -> None:
        self._barra.config(value=porcentaje)
        self._etq_pct.config(text=f"{porcentaje}%")

    def _finalizar(self, exitosos: list, problematicos: list) -> None:
        self._detener_proceso()
        total = len(exitosos) + len(problematicos)

        _escribir_log(self._log, "\n  RESULTADO FINAL", "titulo")
        _escribir_log(self._log, f"  Total procesados : {total}",          "info")
        _escribir_log(self._log, f"  Exitosos         : {len(exitosos)}",  "ok")
        _escribir_log(self._log, f"  Con problemas    : {len(problematicos)}",
                      "error" if problematicos else "ok")

        if problematicos:
            _escribir_log(self._log, "\n  ARCHIVOS PROBLEMÁTICOS:", "warn")
            for item in problematicos:
                _escribir_log(self._log, f"  ✗  {item['archivo']}", "error")
                _escribir_log(self._log, f"     → {item['motivo']}", "warn")

        _escribir_log(self._log, "═" * 50, "titulo")

        estado = f"Completado — {len(exitosos)}/{total} exitosos."
        color  = ACENTO_OK if not problematicos else ACENTO_WARN
        self._etq_estado.config(text=estado, fg=color)
        self._actualizar_barra(100)

    def _mostrar_error(self, mensaje: str) -> None:
        self._detener_proceso()
        _escribir_log(self._log, f"\n  ERROR CRÍTICO: {mensaje}", "error")
        self._etq_estado.config(text="Error al procesar.", fg=ACENTO_ERROR)

    def _detener_proceso(self) -> None:
        self._en_proceso = False
        self._btn_iniciar.config(state="normal", bg=ACENTO)


# ============================================================================
# Pestaña 2 – Búsqueda en PDF
# ============================================================================

class PestañaBuscar(tk.Frame):
    def __init__(self, padre: tk.Widget) -> None:
        super().__init__(padre, bg=FONDO)

        self._ruta_pdf        = tk.StringVar()
        self._cadena          = tk.StringVar()
        self._paginas_texto   = tk.StringVar()
        self._ignorar_mayus   = tk.BooleanVar(value=True)

        self._construir_ui()

    # ── Construcción ───────────────────────────────────────────────────────

    def _construir_ui(self) -> None:
        # Encabezado
        tk.Label(
            self, text="Búsqueda en PDF", font=FUENTE_TITULO,
            bg=FONDO, fg=ACENTO,
        ).pack(anchor="w", padx=PAD, pady=(PAD, 0))
        tk.Label(
            self,
            text="Busca una cadena de texto en un PDF. Puedes limitar la búsqueda a páginas concretas.",
            font=FUENTE_SUBTIT, bg=FONDO, fg=TEXTO_DIM,
        ).pack(anchor="w", padx=PAD, pady=(2, PAD))

        # Panel de configuración
        panel = tk.Frame(self, bg=FONDO_PANEL, bd=0)
        panel.pack(fill="x", padx=PAD, pady=(0, PAD))
        panel.columnconfigure(1, weight=1)

        _entrada_con_boton(
            panel, self._ruta_pdf, "📄 Explorar",
            self._seleccionar_pdf, row=0, label="Archivo PDF:",
        )

        # Cadena de búsqueda
        tk.Label(
            panel, text="Cadena a buscar:", font=FUENTE_LABEL,
            bg=FONDO_PANEL, fg=TEXTO_DIM, anchor="w",
        ).grid(row=1, column=0, sticky="w", padx=(PAD, 6), pady=4)

        tk.Entry(
            panel, textvariable=self._cadena, font=FUENTE_LABEL,
            bg=FONDO_ENTRADA, fg=TEXTO, insertbackground=ACENTO,
            relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDE,
            highlightcolor=ACENTO,
        ).grid(row=1, column=1, columnspan=2, sticky="ew", padx=(0, PAD), pady=4)

        # Páginas / celdas
        tk.Label(
            panel, text="Páginas a buscar:", font=FUENTE_LABEL,
            bg=FONDO_PANEL, fg=TEXTO_DIM, anchor="w",
        ).grid(row=2, column=0, sticky="w", padx=(PAD, 6), pady=4)

        fila_pag = tk.Frame(panel, bg=FONDO_PANEL)
        fila_pag.grid(row=2, column=1, columnspan=2, sticky="w", pady=4)

        tk.Entry(
            fila_pag, textvariable=self._paginas_texto, font=FUENTE_LABEL,
            bg=FONDO_ENTRADA, fg=TEXTO, insertbackground=ACENTO,
            relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDE,
            highlightcolor=ACENTO, width=24,
        ).pack(side="left", padx=(0, 12))

        tk.Label(
            fila_pag,
            text="Ej: 1 3 5   (vacío = todas)",
            font=("Consolas", 9), bg=FONDO_PANEL, fg=TEXTO_DIM,
        ).pack(side="left")

        # Checkbox mayúsculas
        tk.Checkbutton(
            panel, text="Ignorar mayúsculas/minúsculas",
            variable=self._ignorar_mayus,
            font=FUENTE_LABEL, bg=FONDO_PANEL, fg=TEXTO,
            activebackground=FONDO_PANEL, activeforeground=TEXTO,
            selectcolor=FONDO_ENTRADA,
        ).grid(row=3, column=1, sticky="w", padx=(0, PAD), pady=(4, PAD))

        # Separador
        tk.Frame(self, bg=BORDE, height=1).pack(fill="x", padx=PAD, pady=(0, PAD))

        # Botones acción
        fila_botones = tk.Frame(self, bg=FONDO)
        fila_botones.pack(fill="x", padx=PAD, pady=(0, PAD))

        _boton(fila_botones, "🔍  Buscar", self._buscar).pack(side="left", padx=(0, 10))
        _boton(
            fila_botones, "🗑  Limpiar", self._limpiar,
            width=12, color="#3A3A5C",
        ).pack(side="left")

        # Etiqueta de estado
        self._etq_estado = tk.Label(
            self, text="Listo.", font=FUENTE_LABEL,
            bg=FONDO, fg=TEXTO_DIM, anchor="w",
        )
        self._etq_estado.pack(fill="x", padx=PAD, pady=(0, 4))

        # Log de resultados
        tk.Label(
            self, text="Resultados", font=FUENTE_LABEL,
            bg=FONDO, fg=TEXTO_DIM, anchor="w",
        ).pack(fill="x", padx=PAD)
        self._log = _log_widget(self)

    # ── Acciones ───────────────────────────────────────────────────────────

    def _seleccionar_pdf(self) -> None:
        ruta = filedialog.askopenfilename(
            title="Seleccionar archivo PDF",
            filetypes=[("Archivos PDF", "*.pdf"), ("Todos", "*.*")],
        )
        if ruta:
            self._ruta_pdf.set(ruta)

    def _limpiar(self) -> None:
        _limpiar_log(self._log)
        self._etq_estado.config(text="Listo.", fg=TEXTO_DIM)

    def _buscar(self) -> None:
        ruta   = self._ruta_pdf.get().strip()
        cadena = self._cadena.get().strip()

        if not ruta:
            messagebox.showwarning("Falta dato", "Selecciona un archivo PDF.")
            return
        if not cadena:
            messagebox.showwarning("Falta dato", "Escribe la cadena a buscar.")
            return
        if not Path(ruta).exists():
            messagebox.showerror("Error", f"El archivo no existe:\n{ruta}")
            return

        # Parsear páginas
        paginas: Optional[list[int]] = None
        texto_pag = self._paginas_texto.get().strip()
        if texto_pag:
            try:
                paginas = [int(p) for p in texto_pag.split()]
                if any(p < 1 for p in paginas):
                    raise ValueError
            except ValueError:
                messagebox.showerror(
                    "Formato inválido",
                    "Las páginas deben ser números enteros positivos separados por espacios.\n"
                    "Ejemplo: 1 3 5",
                )
                return

        _limpiar_log(self._log)
        self._etq_estado.config(text="Buscando…", fg=ACENTO_WARN)

        hilo = threading.Thread(
            target=self._ejecutar_busqueda,
            args=(ruta, cadena, paginas, self._ignorar_mayus.get()),
            daemon=True,
        )
        hilo.start()

    def _ejecutar_busqueda(
        self,
        ruta: str,
        cadena: str,
        paginas: Optional[list[int]],
        ignorar: bool,
    ) -> None:
        try:
            resultado = buscar_en_pdf(
                ruta_pdf=ruta,
                cadena=cadena,
                paginas=paginas,
                ignorar_mayusculas=ignorar,
            )
            self.after(0, self._mostrar_resultado, resultado)
        except Exception as exc:  # pylint: disable=broad-except
            self.after(0, self._mostrar_error_busqueda, str(exc))

    def _mostrar_resultado(self, resultado: dict) -> None:
        pdf_nombre = Path(resultado["archivo"]).name
        cadena     = resultado["cadena_buscada"]
        buscadas   = resultado["paginas_buscadas"]
        encontrado = resultado["encontrado"]
        coincid    = resultado["coincidencias"]

        _escribir_log(self._log, "═" * 50, "titulo")
        _escribir_log(self._log, f"  Archivo  : {pdf_nombre}", "info")
        _escribir_log(self._log, f"  Cadena   : «{cadena}»",  "info")
        _escribir_log(
            self._log,
            f"  Páginas  : {buscadas if len(buscadas) <= 10 else f'{buscadas[:10]}… (+{len(buscadas)-10})'}",
            "info",
        )
        _escribir_log(self._log, "═" * 50, "titulo")

        if not encontrado:
            _escribir_log(self._log, "\n  ❌  Cadena NO encontrada en las páginas buscadas.\n", "error")
            self._etq_estado.config(text="Sin coincidencias.", fg=ACENTO_ERROR)
        else:
            total_oc = sum(c["num_ocurrencias"] for c in coincid)
            _escribir_log(
                self._log,
                f"\n  ✅  Encontrada en {len(coincid)} página(s) | {total_oc} ocurrencia(s) total.\n",
                "ok",
            )
            for coin in coincid:
                _escribir_log(
                    self._log,
                    f"  📄  Página {coin['pagina']}  —  {coin['num_ocurrencias']} ocurrencia(s)",
                    "titulo",
                )
                for frag in coin["fragmentos"]:
                    _escribir_log(self._log, f"      › {frag}", "")
                _escribir_log(self._log, "", "")

            self._etq_estado.config(
                text=f"Encontrada: {len(coincid)} página(s), {total_oc} ocurrencia(s).",
                fg=ACENTO_OK,
            )

    def _mostrar_error_busqueda(self, mensaje: str) -> None:
        _escribir_log(self._log, f"\n  ERROR: {mensaje}", "error")
        self._etq_estado.config(text="Error al buscar.", fg=ACENTO_ERROR)


# ============================================================================
# Ventana principal
# ============================================================================

class AplicacionOCR(tk.Tk):
    def __init__(self) -> None:
        super().__init__()

        self.title("PDF OCR Tools")
        self.geometry("820x680")
        self.minsize(700, 560)
        self.configure(bg=FONDO)

        self._aplicar_estilo_ttk()
        self._construir_ui()

    def _aplicar_estilo_ttk(self) -> None:
        estilo = ttk.Style(self)
        estilo.theme_use("clam")

        # Notebook (pestañas)
        estilo.configure(
            "TNotebook",
            background=FONDO, borderwidth=0, tabmargins=[0, 0, 0, 0],
        )
        estilo.configure(
            "TNotebook.Tab",
            background=FONDO_PANEL, foreground=TEXTO_DIM,
            font=FUENTE_TAB, padding=[18, 8],
            borderwidth=0,
        )
        estilo.map(
            "TNotebook.Tab",
            background=[("selected", ACENTO), ("active", BORDE)],
            foreground=[("selected", TEXTO),  ("active", TEXTO)],
        )

        # Progressbar
        estilo.configure(
            "TProgressbar",
            troughcolor=FONDO_ENTRADA,
            background=ACENTO,
            borderwidth=0, thickness=4,
        )

        # Scrollbar
        estilo.configure(
            "Vertical.TScrollbar",
            background=BORDE, troughcolor=FONDO_ENTRADA,
            borderwidth=0, arrowsize=12,
        )
        estilo.map(
            "Vertical.TScrollbar",
            background=[("active", ACENTO)],
        )

    def _construir_ui(self) -> None:
        # ── Cabecera de la app ──────────────────────────────────────────
        cabecera = tk.Frame(self, bg=FONDO_PANEL)
        cabecera.pack(fill="x")

        tk.Label(
            cabecera, text="PDF OCR Tools",
            font=("Georgia", 20, "bold"),
            bg=FONDO_PANEL, fg=ACENTO,
            padx=PAD, pady=10,
        ).pack(side="left")

        tk.Label(
            cabecera,
            text="Conversión OCR  ·  Búsqueda de texto",
            font=("Consolas", 9),
            bg=FONDO_PANEL, fg=TEXTO_DIM,
        ).pack(side="left", padx=(0, PAD))

        # Línea decorativa
        tk.Frame(self, bg=ACENTO, height=2).pack(fill="x")

        # ── Notebook ────────────────────────────────────────────────────
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, pady=(0, 0))

        tab_ocr    = PestañaOCR(nb)
        tab_buscar = PestañaBuscar(nb)

        nb.add(tab_ocr,    text="  ⚙  Convertir OCR  ")
        nb.add(tab_buscar, text="  🔍  Buscar en PDF  ")

        # ── Pie de página ───────────────────────────────────────────────
        pie = tk.Frame(self, bg=FONDO_PANEL)
        pie.pack(fill="x", side="bottom")
        tk.Label(
            pie,
            text="Powered by ocrmypdf · Tesseract · pypdf",
            font=("Consolas", 8), bg=FONDO_PANEL, fg=TEXTO_DIM,
            pady=5,
        ).pack()


# ============================================================================
# Punto de entrada
# ============================================================================

if __name__ == "__main__":
    app = AplicacionOCR()
    app.mainloop()
