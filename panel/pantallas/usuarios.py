"""Pantalla «Empleados» (solo dueño): dar de alta personal y activar o desactivar accesos."""
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QPushButton

from panel.dialogos import DialogoEmpleado
from panel.pantallas.base import Pantalla
from panel.utiles import (
    COLOR_OK, COLOR_PELIGRO, ROLES, avisar, confirmar, crear_tabla, dato_seleccionado, intentar, llenar_tabla,
)


class PantallaEmpleados(Pantalla):
    titulo = "Empleados"
    subtitulo = "Quién puede entrar a este panel."
    ayuda = (
        "Crea un usuario para cada empleado y entrégale su correo y contraseña. "
        "Si alguien deja de trabajar contigo, pulsa «Desactivar acceso»: ya no podrá entrar."
    )

    def __init__(self, api):
        super().__init__(api)
        self.usuarios: dict[int, dict] = {}

        barra = QHBoxLayout()
        self.filtro = QComboBox()
        self.filtro.addItem("Personal (empleados y dueños)", "personal")
        self.filtro.addItem("Clientes con cuenta", "cliente")
        self.filtro.currentIndexChanged.connect(lambda _: self.actualizar())
        barra.addWidget(self.filtro)
        barra.addStretch()
        nuevo = QPushButton("+ Nuevo empleado")
        nuevo.setObjectName("principal")
        nuevo.clicked.connect(self._nuevo)
        barra.addWidget(nuevo)
        self.raiz.addLayout(barra)

        self.tabla = crear_tabla(["Nombre", "Correo", "Teléfono", "Puesto", "Acceso"], ancho_flexible=1)
        self.tabla.itemSelectionChanged.connect(self._ajustar_botones)
        self.raiz.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        acciones.addStretch()
        self.btn_acceso = QPushButton("Desactivar acceso")
        self.btn_acceso.clicked.connect(self._alternar)
        acciones.addWidget(self.btn_acceso)
        self.raiz.addLayout(acciones)
        self._ajustar_botones()

    def actualizar(self):
        ok, lista = intentar(self, self.api.get, "/usuarios")
        if not ok:
            return
        clientes = self.filtro.currentData() == "cliente"
        lista = [u for u in lista if (u["rol"] == "cliente") == clientes]
        self.usuarios = {u["id"]: u for u in lista}
        filas = [[u["nombre"], u["email"], u.get("telefono") or "", ROLES.get(u["rol"], u["rol"]),
                  ("Activo", COLOR_OK) if u.get("activo", True) else ("Desactivado", COLOR_PELIGRO)]
                 for u in lista]
        llenar_tabla(self.tabla, filas, [u["id"] for u in lista])
        self._ajustar_botones()

    def _seleccionado(self):
        return self.usuarios.get(dato_seleccionado(self.tabla))

    def _ajustar_botones(self):
        u = self._seleccionado()
        self.btn_acceso.setEnabled(u is not None)
        self.btn_acceso.setText("Activar acceso" if u and not u.get("activo", True) else "Desactivar acceso")

    def _nuevo(self):
        dialogo = DialogoEmpleado(self)
        if dialogo.exec():
            ok, _ = intentar(self, self.api.post, "/usuarios", dialogo.datos())
            if ok:
                avisar(self, "Usuario creado", "Listo. Ya puede entrar al panel con su correo y contraseña.")
                self.actualizar()

    def _alternar(self):
        u = self._seleccionado()
        if not u:
            return
        if u["id"] == self.api.usuario["id"]:
            avisar(self, "No se puede", "No puedes desactivar tu propio acceso.")
            return
        activo = u.get("activo", True)
        if activo and not confirmar(self, "Desactivar acceso", f"¿Quitar el acceso a {u['nombre']}?",
                                    si="Sí, desactivar", no="No"):
            return
        ok, _ = intentar(self, self.api.patch, f"/usuarios/{u['id']}/activo", None, activo=str(not activo).lower())
        if ok:
            self.actualizar()
