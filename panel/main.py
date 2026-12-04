"""Punto de entrada del panel de escritorio.

Flujo: ventana de login → (si el correo y la contraseña son correctos) ventana principal →
«Cerrar sesión» regresa al login.

Se inicia con:  python iniciar_panel.py
"""
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from panel import utiles
from panel.estilos import QSS
from panel.ventana_login import RAIZ, VentanaLogin
from panel.ventana_principal import VentanaPrincipal


class Controlador:
    """Decide qué ventana se ve: el login o el panel."""

    def __init__(self):
        self.login: VentanaLogin | None = None
        self.principal: VentanaPrincipal | None = None
        utiles.al_expirar_sesion = self.mostrar_login

    def mostrar_login(self):
        if self.principal:
            self.principal.close()
            self.principal.deleteLater()
            self.principal = None
        if self.login is None:
            self.login = VentanaLogin()
            self.login.sesion_iniciada.connect(self.mostrar_panel)
        self.login.show()
        self.login.raise_()

    def mostrar_panel(self, api):
        self.principal = VentanaPrincipal(api)
        self.principal.cerrar_sesion.connect(self.mostrar_login)
        self.principal.show()
        if self.login:
            self.login.hide()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("The Warp Zone")
    app.setStyleSheet(QSS)
    icono = RAIZ / "web" / "assets" / "favicon.png"
    if icono.exists():
        app.setWindowIcon(QIcon(str(icono)))
    controlador = Controlador()
    controlador.mostrar_login()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
