"""Abre el panel de escritorio de la tienda.

Antes, el servidor debe estar encendido:   uvicorn main:app --reload
Luego, en otra terminal:                   python iniciar_panel.py
"""
import sys

from panel.main import main

if __name__ == "__main__":
    sys.exit(main())
