"""
main.py
=======
Punto de entrada para ejecutar la interfaz gráfica de PDF OCR Tools.

Uso:
    python main.py
"""

from pdf_ocr_gui import AplicacionOCR

if __name__ == "__main__":
    app = AplicacionOCR()
    app.mainloop()

