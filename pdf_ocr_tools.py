"""
pdf_ocr_tools.py
================
Herramientas para:
  1. Convertir PDFs a versiones con capa OCR (texto buscable).
  2. Buscar cadenas de texto dentro de archivos PDF.

Uso desde línea de comandos:
  python pdf_ocr_tools.py ocr   --entrada ./pdfs --salida ./pdfs_ocr
  python pdf_ocr_tools.py buscar --archivo ./pdfs_ocr/doc.pdf --cadena "factura"
  python pdf_ocr_tools.py buscar --archivo ./pdfs_ocr/doc.pdf --cadena "factura" --celdas 2 5 10
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

# ---------------------------------------------------------------------------
# Configuración de logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── Rutas comunes de Tesseract en Windows ───────────────────────────────────
_RUTAS_TESSERACT_WINDOWS = [
    r"C:\Tesseract",
    r"C:\Program Files\Tesseract-OCR",
    r"C:\Program Files (x86)\Tesseract-OCR",
]

def _configurar_tesseract_windows() -> None:
    """Agrega la ruta de Tesseract al PATH del proceso si estamos en Windows."""
    if sys.platform != "win32":
        return
    for ruta in _RUTAS_TESSERACT_WINDOWS:
        exe = Path(ruta, "tesseract.exe")
        if exe.exists():
            os.environ["PATH"] = ruta + os.pathsep + os.environ.get("PATH", "")
            # Indicar a pytesseract la ruta exacta del ejecutable.
            try:
                import pytesseract
                pytesseract.pytesseract.tesseract_cmd = str(exe)
            except ImportError:
                pass
            return

_configurar_tesseract_windows()


# ===========================================================================
# MÓDULO 1 – Conversión masiva de PDFs a OCR
# ===========================================================================

def _texto_buscable_pdf(ruta_pdf: Path) -> bool:
    """Devuelve True si el PDF ya tiene una capa de texto extraíble."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(ruta_pdf))
        for pagina in reader.pages:
            if (pagina.extract_text() or "").strip():
                return True
    except Exception:  # pylint: disable=broad-except
        pass
    return False


def convertir_pdf_a_ocr(
    ruta_entrada: Path,
    ruta_salida: Path,
    idioma: str = "spa+eng",
    forzar_ocr: bool = False,
    dpi: int = 200,
    callback_pagina: Optional[Callable[[int, int], None]] = None,
) -> bool:
    """
    Convierte un PDF a una versión con capa OCR (texto buscable).

    Usa pypdfium2 para rasterizar cada página y pytesseract para generar
    un PDF con texto invisible superpuesto. No requiere Ghostscript ni
    Poppler: solo Tesseract instalado en el sistema.

    Parámetros
    ----------
    ruta_entrada : Path
        Ruta al PDF original.
    ruta_salida : Path
        Ruta donde se guardará el PDF con OCR.
    idioma : str
        Código(s) de idioma de Tesseract separados por '+'. Ej: 'spa+eng'.
    forzar_ocr : bool
        Si True, aplica OCR aunque el PDF ya tenga texto.
    dpi : int
        Resolución de rasterizado. Más alto = mejor OCR pero más lento.
    callback_pagina : Callable[[int, int], None] | None
        Función opcional que se llama tras procesar cada página, con
        (pagina_actual, paginas_totales). Útil para mostrar progreso.

    Retorna
    -------
    bool
        True si la conversión fue exitosa.
    """
    import io

    import pypdfium2 as pdfium
    import pytesseract
    from pypdf import PdfWriter

    # Si ya tiene texto y no se fuerza OCR, copiar tal cual.
    if not forzar_ocr and _texto_buscable_pdf(ruta_entrada):
        logger.info("  '%s' ya contiene texto; se copia sin reprocesar.", ruta_entrada.name)
        shutil.copy2(ruta_entrada, ruta_salida)
        if callback_pagina:
            callback_pagina(1, 1)
        return True

    escala = dpi / 72.0  # pdfium trabaja en puntos (72 dpi base)
    documento = pdfium.PdfDocument(str(ruta_entrada))
    escritor = PdfWriter()
    total_paginas = len(documento)

    try:
        for indice in range(total_paginas):
            pagina = documento[indice]
            imagen = pagina.render(scale=escala).to_pil()

            # Tesseract genera un PDF de 1 página con texto invisible + imagen.
            pdf_bytes = pytesseract.image_to_pdf_or_hocr(
                imagen, lang=idioma, extension="pdf"
            )
            from pypdf import PdfReader
            lector_pagina = PdfReader(io.BytesIO(pdf_bytes))
            escritor.add_page(lector_pagina.pages[0])

            if callback_pagina:
                callback_pagina(indice + 1, total_paginas)
    finally:
        documento.close()

    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta_salida, "wb") as salida:
        escritor.write(salida)

    return True


def procesar_pdfs(
    archivos: list[str | Path],
    dir_salida: str | Path,
    idioma: str = "spa+eng",
    forzar_ocr: bool = False,
    archivo_reporte: Optional[str | Path] = None,
    callback_progreso: Optional[Callable[[dict], None]] = None,
) -> dict:
    """
    Convierte una lista específica de PDFs a OCR y los guarda en *dir_salida*.
    Los archivos problemáticos se omiten y se registran.

    Parámetros
    ----------
    archivos : list[str | Path]
        Lista de rutas a archivos PDF a convertir.
    dir_salida : str | Path
        Directorio donde se guardarán los PDFs con OCR.
    idioma : str
        Código(s) de idioma de Tesseract.
    forzar_ocr : bool
        Si True, aplica OCR aunque el PDF ya tenga texto.
    archivo_reporte : str | Path | None
        Ruta del reporte JSON. Si es None, se crea en *dir_salida*.
    callback_progreso : Callable[[dict], None] | None
        Función llamada durante el proceso con un diccionario de evento.
        Tipos de evento (clave 'tipo'):
          • 'inicio'        : {tipo, total}
          • 'archivo_inicio': {tipo, indice, total, nombre, porcentaje}
          • 'pagina'        : {tipo, indice, total, nombre, pagina, paginas, porcentaje}
          • 'archivo_ok'    : {tipo, indice, total, nombre, porcentaje}
          • 'archivo_error' : {tipo, indice, total, nombre, motivo, porcentaje}
          • 'fin'           : {tipo, exitosos, problematicos}

    Retorna
    -------
    dict
        Reporte con listas de archivos procesados y problemáticos.
    """
    dir_salida = Path(dir_salida).resolve()
    dir_salida.mkdir(parents=True, exist_ok=True)

    # Normalizar y filtrar solo PDFs existentes
    rutas = [Path(a).resolve() for a in archivos]
    total = len(rutas)

    reporte: dict = {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "dir_salida": str(dir_salida),
        "exitosos": [],
        "problematicos": [],
    }

    def _emitir(evento: dict) -> None:
        if callback_progreso:
            callback_progreso(evento)

    _emitir({"tipo": "inicio", "total": total})
    logger.info("Se procesarán %d PDF(s).", total)

    for indice, pdf in enumerate(rutas):
        nombre = pdf.name
        # Porcentaje al iniciar este archivo (archivos ya completados / total)
        pct_inicio = round(indice / total * 100) if total else 0

        _emitir({
            "tipo": "archivo_inicio",
            "indice": indice + 1, "total": total,
            "nombre": nombre, "porcentaje": pct_inicio,
        })
        logger.info("Procesando: %s …", nombre)

        # Callback por página → porcentaje global suave
        def _cb_pagina(pagina: int, paginas: int, _i=indice) -> None:
            avance_archivo = pagina / paginas if paginas else 1
            pct = round((_i + avance_archivo) / total * 100) if total else 0
            _emitir({
                "tipo": "pagina",
                "indice": _i + 1, "total": total,
                "nombre": nombre,
                "pagina": pagina, "paginas": paginas,
                "porcentaje": pct,
            })

        try:
            if not pdf.exists():
                raise FileNotFoundError(f"No existe el archivo: {pdf}")

            destino = dir_salida / nombre
            convertir_pdf_a_ocr(
                pdf, destino,
                idioma=idioma, forzar_ocr=forzar_ocr,
                callback_pagina=_cb_pagina,
            )
            reporte["exitosos"].append(nombre)
            pct_fin = round((indice + 1) / total * 100) if total else 100
            _emitir({
                "tipo": "archivo_ok",
                "indice": indice + 1, "total": total,
                "nombre": nombre, "porcentaje": pct_fin,
            })
            logger.info("  ✓ Guardado en '%s'.", destino)

        except PermissionError as exc:
            _fallo(reporte, nombre, "Archivo bloqueado o sin permisos", str(exc),
                   indice, total, _emitir)
        except FileNotFoundError as exc:
            _fallo(reporte, nombre, "Archivo no encontrado", str(exc),
                   indice, total, _emitir)
        except Exception as exc:  # pylint: disable=broad-except
            _fallo(reporte, nombre, "Error inesperado", str(exc),
                   indice, total, _emitir)

    # Guardar reporte JSON
    if archivo_reporte is None:
        archivo_reporte = dir_salida / "reporte_ocr.json"
    archivo_reporte = Path(archivo_reporte)
    archivo_reporte.write_text(
        json.dumps(reporte, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    ok = len(reporte["exitosos"])
    problemas = len(reporte["problematicos"])
    logger.info("\nResumen: %d procesados, %d exitosos, %d con problemas.",
                total, ok, problemas)
    logger.info("Reporte guardado en '%s'.", archivo_reporte)

    _emitir({
        "tipo": "fin",
        "exitosos": reporte["exitosos"],
        "problematicos": reporte["problematicos"],
    })
    return reporte


def _fallo(
    reporte: dict, nombre: str, motivo: str, detalle: str,
    indice: int, total: int, emitir: Callable[[dict], None],
) -> None:
    """Registra un error y emite el evento correspondiente."""
    _registrar_error(reporte, nombre, motivo, detalle)
    pct = round((indice + 1) / total * 100) if total else 100
    emitir({
        "tipo": "archivo_error",
        "indice": indice + 1, "total": total,
        "nombre": nombre, "motivo": motivo, "porcentaje": pct,
    })


def procesar_directorio(
    dir_entrada: str | Path,
    dir_salida: str | Path,
    idioma: str = "spa+eng",
    forzar_ocr: bool = False,
    archivo_reporte: Optional[str | Path] = None,
    callback_progreso: Optional[Callable[[dict], None]] = None,
) -> dict:
    """
    Lee todos los PDFs de *dir_entrada*, los convierte a OCR y los guarda
    en *dir_salida*. Los archivos problemáticos se omiten y se registran.

    Es un envoltorio sobre procesar_pdfs() que recolecta todos los .pdf
    del directorio indicado.

    Parámetros
    ----------
    dir_entrada : str | Path
        Directorio que contiene los PDFs originales.
    dir_salida : str | Path
        Directorio donde se guardarán los PDFs con OCR.
    idioma : str
        Código(s) de idioma de Tesseract.
    forzar_ocr : bool
        Si True, aplica OCR aunque el PDF ya tenga texto.
    archivo_reporte : str | Path | None
        Ruta del archivo JSON donde se guardará el reporte. Si es None,
        se crea automáticamente en *dir_salida*.

    Retorna
    -------
    dict
        Reporte con listas de archivos procesados, omitidos y errores.
    """
    dir_entrada = Path(dir_entrada).resolve()

    if not dir_entrada.exists():
        raise FileNotFoundError(f"El directorio de entrada no existe: {dir_entrada}")

    pdfs = sorted(dir_entrada.glob("*.pdf"))
    if not pdfs:
        logger.warning("No se encontraron archivos PDF en '%s'.", dir_entrada)

    return procesar_pdfs(
        archivos=pdfs,
        dir_salida=dir_salida,
        idioma=idioma,
        forzar_ocr=forzar_ocr,
        archivo_reporte=archivo_reporte,
        callback_progreso=callback_progreso,
    )


def _registrar_error(reporte: dict, nombre: str, motivo: str, detalle: str) -> None:
    """Agrega un registro de error al reporte y lo muestra en el log."""
    reporte["problematicos"].append(
        {"archivo": nombre, "motivo": motivo, "detalle": detalle}
    )
    logger.warning("  ✗ Omitido '%s': %s", nombre, motivo)
    if detalle:
        logger.debug("    Detalle: %s", detalle)


# ===========================================================================
# MÓDULO 2 – Búsqueda de cadenas en un PDF (por página / "celda")
# ===========================================================================

def buscar_en_pdf(
    ruta_pdf: str | Path,
    cadena: str,
    paginas: Optional[list[int]] = None,
    ignorar_mayusculas: bool = True,
) -> dict:
    """
    Busca una cadena de texto en un PDF con capa de texto.

    Parámetros
    ----------
    ruta_pdf : str | Path
        Ruta al archivo PDF (debe tener capa de texto / OCR).
    cadena : str
        Cadena a buscar.
    paginas : list[int] | None
        Lista de números de página (base 1) donde buscar.
        Si es None, se busca en todas las páginas.
    ignorar_mayusculas : bool
        Si True, la búsqueda no distingue mayúsculas de minúsculas.

    Retorna
    -------
    dict con las claves:
        - encontrado (bool)
        - cadena_buscada (str)
        - paginas_buscadas (list[int])
        - coincidencias (list[dict]):  página, fragmentos, num_ocurrencias
    """
    try:
        from pypdf import PdfReader  # importación local para no bloquear el módulo OCR
    except ImportError:
        raise ImportError("Instala pypdf: pip install pypdf")

    ruta_pdf = Path(ruta_pdf).resolve()
    if not ruta_pdf.exists():
        raise FileNotFoundError(f"No se encontró el archivo: {ruta_pdf}")

    reader = PdfReader(str(ruta_pdf))
    total_paginas = len(reader.pages)

    # Validar y normalizar lista de páginas
    if paginas:
        paginas_invalidas = [p for p in paginas if not (1 <= p <= total_paginas)]
        if paginas_invalidas:
            raise ValueError(
                f"Páginas fuera de rango (el PDF tiene {total_paginas} páginas): "
                + ", ".join(map(str, paginas_invalidas))
            )
        paginas_a_buscar = sorted(set(paginas))
    else:
        paginas_a_buscar = list(range(1, total_paginas + 1))

    cadena_busqueda = cadena.lower() if ignorar_mayusculas else cadena
    coincidencias: list[dict] = []

    for num_pagina in paginas_a_buscar:
        pagina = reader.pages[num_pagina - 1]
        texto = pagina.extract_text() or ""
        texto_comparar = texto.lower() if ignorar_mayusculas else texto

        if cadena_busqueda in texto_comparar:
            # Extraer fragmentos de contexto (±40 caracteres)
            fragmentos = _extraer_fragmentos(texto_comparar, texto, cadena_busqueda, cadena)
            coincidencias.append(
                {
                    "pagina": num_pagina,
                    "num_ocurrencias": texto_comparar.count(cadena_busqueda),
                    "fragmentos": fragmentos,
                }
            )

    resultado = {
        "archivo": str(ruta_pdf),
        "cadena_buscada": cadena,
        "ignorar_mayusculas": ignorar_mayusculas,
        "total_paginas_pdf": total_paginas,
        "paginas_buscadas": paginas_a_buscar,
        "encontrado": bool(coincidencias),
        "coincidencias": coincidencias,
    }
    return resultado


def _extraer_fragmentos(
    texto_comp: str, texto_orig: str, cadena_comp: str, cadena_orig: str, contexto: int = 40
) -> list[str]:
    """Devuelve fragmentos de texto con contexto alrededor de cada coincidencia."""
    fragmentos = []
    inicio = 0
    while True:
        pos = texto_comp.find(cadena_comp, inicio)
        if pos == -1:
            break
        ini_ctx = max(0, pos - contexto)
        fin_ctx = min(len(texto_orig), pos + len(cadena_orig) + contexto)
        fragmento = ("…" if ini_ctx > 0 else "") + texto_orig[ini_ctx:fin_ctx] + ("…" if fin_ctx < len(texto_orig) else "")
        fragmentos.append(fragmento.replace("\n", " "))
        inicio = pos + len(cadena_comp)
    return fragmentos


def imprimir_resultado_busqueda(resultado: dict) -> None:
    """Imprime en consola el resultado de una búsqueda de forma legible."""
    print(f"\n{'='*60}")
    print(f"Archivo  : {Path(resultado['archivo']).name}")
    print(f"Buscando : «{resultado['cadena_buscada']}»")
    print(f"Páginas  : {resultado['paginas_buscadas']}")
    print(f"{'='*60}")

    if not resultado["encontrado"]:
        print("❌  Cadena NO encontrada.")
    else:
        total_ocurrencias = sum(c["num_ocurrencias"] for c in resultado["coincidencias"])
        print(f"✅  Encontrada en {len(resultado['coincidencias'])} página(s) "
              f"| {total_ocurrencias} ocurrencia(s) en total.\n")
        for coin in resultado["coincidencias"]:
            print(f"  📄 Página {coin['pagina']} — {coin['num_ocurrencias']} ocurrencia(s):")
            for frag in coin["fragmentos"]:
                print(f"      › {frag}")
    print()


# ===========================================================================
# Interfaz de línea de comandos
# ===========================================================================

def _cli_ocr(args: argparse.Namespace) -> None:
    procesar_directorio(
        dir_entrada=args.entrada,
        dir_salida=args.salida,
        idioma=args.idioma,
        forzar_ocr=args.forzar,
        archivo_reporte=args.reporte,
    )


def _cli_buscar(args: argparse.Namespace) -> None:
    paginas = [int(p) for p in args.celdas] if args.celdas else None
    resultado = buscar_en_pdf(
        ruta_pdf=args.archivo,
        cadena=args.cadena,
        paginas=paginas,
        ignorar_mayusculas=not args.exacto,
    )
    imprimir_resultado_busqueda(resultado)

    if args.json:
        salida_json = Path(args.json)
        salida_json.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info("Resultado guardado en '%s'.", salida_json)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="pdf_ocr_tools",
        description="Herramientas PDF: conversión OCR y búsqueda de texto.",
    )
    subparsers = parser.add_subparsers(dest="comando", required=True)

    # ── Subcomando: ocr ──────────────────────────────────────────────────
    p_ocr = subparsers.add_parser("ocr", help="Convierte PDFs a versión con OCR.")
    p_ocr.add_argument(
        "--entrada", "-e", required=True,
        help="Directorio con los PDFs originales.",
    )
    p_ocr.add_argument(
        "--salida", "-s", required=True,
        help="Directorio donde se guardarán los PDFs con OCR.",
    )
    p_ocr.add_argument(
        "--idioma", "-l", default="spa+eng",
        help="Idioma(s) de Tesseract (default: spa+eng).",
    )
    p_ocr.add_argument(
        "--forzar", "-f", action="store_true",
        help="Forzar OCR aunque el PDF ya tenga texto.",
    )
    p_ocr.add_argument(
        "--reporte", "-r", default=None,
        help="Ruta del reporte JSON (default: <salida>/reporte_ocr.json).",
    )
    p_ocr.set_defaults(func=_cli_ocr)

    # ── Subcomando: buscar ───────────────────────────────────────────────
    p_bus = subparsers.add_parser("buscar", help="Busca una cadena en un PDF.")
    p_bus.add_argument(
        "--archivo", "-a", required=True,
        help="Ruta al archivo PDF donde buscar.",
    )
    p_bus.add_argument(
        "--cadena", "-c", required=True,
        help="Cadena de texto a buscar.",
    )
    p_bus.add_argument(
        "--celdas", "-p", nargs="+", metavar="N",
        help="Número(s) de página donde buscar (base 1). Omitir = todas.",
    )
    p_bus.add_argument(
        "--exacto", action="store_true",
        help="Búsqueda exacta (distingue mayúsculas/minúsculas).",
    )
    p_bus.add_argument(
        "--json", "-j", default=None, metavar="ARCHIVO",
        help="Guardar resultado de la búsqueda en un archivo JSON.",
    )
    p_bus.set_defaults(func=_cli_buscar)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
