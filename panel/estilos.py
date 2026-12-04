"""Apariencia de la aplicación (misma identidad que la página: oscuro, blanco y plata).

Para cambiar colores o tamaños de letra solo se edita este archivo.
"""

from pathlib import Path

_RECURSOS = Path(__file__).parent / "recursos"

COLORES = {
    # íconos de apoyo (flechas de los campos numéricos y palomita de las casillas)
    "flecha_arriba": (_RECURSOS / "flecha_arriba.png").as_posix(),
    "flecha_abajo": (_RECURSOS / "flecha_abajo.png").as_posix(),
    "palomita": (_RECURSOS / "palomita.png").as_posix(),
    "fondo": "#0d0d0e",
    "panel": "#151517",
    "panel2": "#1d1d20",
    "borde": "#2b2b30",
    "texto": "#f5f5f6",
    "suave": "#a3a3ab",
    "acento": "#9a8cff",
    "ok": "#5fd38d",
    "aviso": "#f2b84b",
    "peligro": "#ff7a7a",
}

QSS = """
* { font-family: "Segoe UI", "Montserrat", "Helvetica Neue", Arial, sans-serif; font-size: 14px; }
QWidget { background: %(fondo)s; color: %(texto)s; }
QLabel { background: transparent; }
QLabel#titulo { font-size: 26px; font-weight: 700; }
QLabel#subtitulo { color: %(suave)s; font-size: 14px; }
QLabel#ayuda { color: %(suave)s; background: %(panel)s; border: 1px solid %(borde)s;
               border-radius: 10px; padding: 10px 14px; }
QLabel#error { color: %(peligro)s; }
QLabel#marca { font-size: 15px; font-weight: 800; letter-spacing: 2px; }
QLabel#total { font-size: 22px; font-weight: 700; }

/* ---- menú lateral ---- */
QFrame#lateral { background: %(panel)s; border-right: 1px solid %(borde)s; }
QFrame#lateral QLabel { color: %(suave)s; }
QPushButton#menu { text-align: left; padding: 12px 16px; border: none; border-radius: 10px;
                   background: transparent; color: %(suave)s; font-size: 15px; font-weight: 600; }
QPushButton#menu:hover { background: %(panel2)s; color: %(texto)s; }
QPushButton#menu:checked { background: %(panel2)s; color: %(texto)s; border-left: 3px solid %(acento)s; }
QPushButton#salir { text-align: left; padding: 10px 16px; border: 1px solid %(borde)s; border-radius: 10px;
                    background: transparent; color: %(suave)s; }
QPushButton#salir:hover { color: %(texto)s; border-color: %(suave)s; }

/* ---- botones ---- */
QPushButton { padding: 9px 14px; border-radius: 10px; border: 1px solid %(borde)s;
              background: %(panel2)s; color: %(texto)s; font-weight: 600; }
QPushButton:hover { border-color: %(suave)s; }
QPushButton:pressed { background: %(borde)s; }
QPushButton:disabled { color: #5c5c64; border-color: %(borde)s; background: %(panel)s; }
QPushButton#principal { background: %(texto)s; color: %(fondo)s; border-color: %(texto)s; }
QPushButton#principal:hover { background: #dcdce0; }
QPushButton#principal:disabled { background: #3a3a40; color: #77777f; border-color: #3a3a40; }
QPushButton#peligro { color: %(peligro)s; border-color: #5a3434; }
QPushButton#peligro:hover { background: #2a1818; border-color: %(peligro)s; }
QPushButton#peligro:disabled { color: #5c5c64; border-color: %(borde)s; }

/* ---- campos ---- */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QTextEdit {
    background: %(panel)s; border: 1px solid %(borde)s; border-radius: 8px; padding: 8px 10px;
    selection-background-color: %(acento)s; selection-color: #000; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QDateEdit:focus, QTextEdit:focus {
    border-color: %(acento)s; }
QComboBox QAbstractItemView { background: %(panel)s; border: 1px solid %(borde)s;
                              selection-background-color: %(panel2)s; selection-color: %(texto)s; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 18px; height: 18px; border: 1px solid %(suave)s; border-radius: 5px; background: %(panel)s; }
QCheckBox::indicator:checked { background: %(acento)s; border-color: %(acento)s; image: url(%(palomita)s); }
QSpinBox, QDoubleSpinBox { padding-right: 26px; min-width: 100px; }
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right;
    width: 24px; border: none; background: transparent; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right;
    width: 24px; border: none; background: transparent; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url(%(flecha_arriba)s); width: 10px; height: 10px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url(%(flecha_abajo)s); width: 10px; height: 10px; }

/* ---- tablas ---- */
QTableWidget { background: %(panel)s; alternate-background-color: #18181b; border: 1px solid %(borde)s;
               border-radius: 10px; gridline-color: transparent; selection-background-color: #2c2a45;
               selection-color: %(texto)s; }
QTableWidget::item { padding: 6px 10px; border-bottom: 1px solid %(borde)s; }
QHeaderView::section { background: %(panel2)s; color: %(suave)s; padding: 9px 10px; border: none;
                       border-bottom: 1px solid %(borde)s; font-weight: 700; }
QTableCornerButton::section { background: %(panel2)s; border: none; }

/* ---- pestañas ---- */
QTabWidget::pane { border: none; top: 8px; }
QTabBar::tab { background: transparent; color: %(suave)s; padding: 10px 18px; margin-right: 4px;
               border-radius: 10px; font-weight: 700; }
QTabBar::tab:selected { background: %(panel2)s; color: %(texto)s; }
QTabBar::tab:hover { color: %(texto)s; }

QGroupBox { border: 1px solid %(borde)s; border-radius: 12px; margin-top: 14px; padding: 16px 12px 12px; }
QGroupBox::title { subcontrol-origin: margin; left: 14px; padding: 0 6px; color: %(suave)s; font-weight: 700; }
QDialog { background: %(fondo)s; }
QMessageBox { background: %(fondo)s; }
QToolTip { background: %(panel2)s; color: %(texto)s; border: 1px solid %(borde)s; padding: 6px; }
QScrollBar:vertical { background: transparent; width: 12px; }
QScrollBar::handle:vertical { background: %(borde)s; border-radius: 6px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar:horizontal { background: transparent; height: 12px; }
QScrollBar::handle:horizontal { background: %(borde)s; border-radius: 6px; min-width: 30px; }
""" % COLORES
