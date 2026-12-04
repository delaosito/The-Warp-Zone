"""Funciones de apoyo que usan todas las pantallas: tablas, mensajes y formatos."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QHeaderView, QMessageBox, QTableWidget, QTableWidgetItem,
)

from panel.api_client import ApiError, SesionExpirada

# Textos que ve el usuario para cada valor que guarda el sistema
TIPOS_PRODUCTO = {
    "booster_box": "Caja de sobres",
    "booster_pack": "Sobre",
    "etb": "Elite Trainer Box",
    "deck": "Mazo",
    "collection_box": "Caja de colección",
    "accesorio": "Accesorio",
    "merch": "Mercancía (taza, playera…)",
    "otro": "Otro",
}
TIPOS_EVENTO = {
    "torneo": "Torneo", "liga": "Liga", "draft": "Draft", "prerelease": "Prerelease",
    "casual": "Juego casual", "otro": "Otro",
}
CONDICIONES = {
    "mint": "Mint",
    "near_mint": "Near Mint",
    "played": "Played",
    "slightly_damaged": "Slightly Damaged",
    "damaged": "Damaged",
}
ESTADOS_APARTADO = {"pendiente": "Pendiente", "entregado": "Entregado", "cancelado": "Cancelado"}
ROLES = {"empleado": "Empleado", "dueno": "Dueño", "cliente": "Cliente"}

COLOR_OK = "#5fd38d"
COLOR_AVISO = "#f2b84b"
COLOR_PELIGRO = "#ff7a7a"
COLOR_SUAVE = "#a3a3ab"

# La ventana principal asigna aquí lo que debe pasar cuando la sesión expira
al_expirar_sesion = None


def dinero(valor) -> str:
    return f"${float(valor):,.2f}"


def fecha_hora(iso: str) -> str:
    """'2026-11-18T09:30:00' (hora UTC del servidor) -> '18/11/2026 03:30' en hora local."""
    from datetime import datetime, timezone

    try:
        dt = datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).astimezone()
        return dt.strftime("%d/%m/%Y %H:%M")
    except (ValueError, TypeError):
        return iso or ""


# ---------- Mensajes ----------
def _caja(parent, icono, titulo, texto):
    caja = QMessageBox(parent)
    caja.setIcon(icono)
    caja.setWindowTitle(titulo)
    caja.setText(texto)
    return caja


def avisar(parent, titulo: str, texto: str):
    caja = _caja(parent, QMessageBox.Information, titulo, texto)
    caja.addButton("Entendido", QMessageBox.AcceptRole)
    caja.exec()


def mostrar_error(parent, texto: str):
    caja = _caja(parent, QMessageBox.Warning, "No se pudo completar", texto)
    caja.addButton("Entendido", QMessageBox.AcceptRole)
    caja.exec()


def confirmar(parent, titulo: str, texto: str, si: str = "Sí", no: str = "No") -> bool:
    caja = _caja(parent, QMessageBox.Question, titulo, texto)
    boton_si = caja.addButton(si, QMessageBox.AcceptRole)
    caja.addButton(no, QMessageBox.RejectRole)
    caja.exec()
    return caja.clickedButton() is boton_si


def intentar(parent, funcion, *args, conflicto: str | None = None, **kwargs):
    """Ejecuta una llamada a la API mostrando cursor de espera y errores entendibles.

    Devuelve (True, resultado) si salió bien o (False, None) si falló (ya avisó al usuario).
    `conflicto` es un mensaje propio para cuando el sistema responde 409 (por ejemplo, al
    borrar algo que ya tiene ventas); si no se da, se muestra el mensaje del servidor.
    """
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        return True, funcion(*args, **kwargs)
    except SesionExpirada as e:
        QApplication.restoreOverrideCursor()
        mostrar_error(parent, e.mensaje)
        if al_expirar_sesion:
            al_expirar_sesion()
        return False, None
    except ApiError as e:
        QApplication.restoreOverrideCursor()
        mostrar_error(parent, conflicto if (conflicto and e.status == 409) else e.mensaje)
        return False, None
    finally:
        while QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()


# ---------- Tablas ----------
def crear_tabla(columnas: list[str], numericas: tuple[int, ...] = (),
                ancho_flexible: int | tuple[int, ...] = 0) -> QTableWidget:
    """Tabla de solo lectura, con filas completas seleccionables y colores alternados.

    `ancho_flexible`: columna(s) que se estiran para ocupar el espacio sobrante; las demás
    se ajustan al tamaño de su contenido.
    """
    tabla = QTableWidget(0, len(columnas))
    tabla.setHorizontalHeaderLabels(columnas)
    tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
    tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
    tabla.setSelectionMode(QAbstractItemView.SingleSelection)
    tabla.setAlternatingRowColors(True)
    tabla.setShowGrid(False)
    tabla.verticalHeader().setVisible(False)
    tabla.verticalHeader().setDefaultSectionSize(40)
    tabla.setWordWrap(False)
    encabezado = tabla.horizontalHeader()
    encabezado.setHighlightSections(False)
    for i in range(len(columnas)):
        encabezado.setSectionResizeMode(i, QHeaderView.ResizeToContents)
    flexibles = (ancho_flexible,) if isinstance(ancho_flexible, int) else ancho_flexible
    for i in flexibles:
        encabezado.setSectionResizeMode(i, QHeaderView.Stretch)
    tabla.setProperty("numericas", numericas)
    return tabla


def llenar_tabla(tabla: QTableWidget, filas: list[list], datos: list | None = None):
    """Rellena la tabla. Cada celda es un texto o una tupla (texto, color).

    `datos[i]` se guarda en la fila i para recuperarlo luego con dato_seleccionado().
    """
    numericas = tabla.property("numericas") or ()
    seleccionado = dato_seleccionado(tabla)
    tabla.setSortingEnabled(False)
    tabla.setRowCount(len(filas))
    for r, fila in enumerate(filas):
        for c, celda in enumerate(fila):
            texto, color = celda if isinstance(celda, tuple) else (celda, None)
            item = QTableWidgetItem(str(texto))
            item.setToolTip(str(texto))  # si la celda queda recortada, al pasar el cursor se ve completa
            if c in numericas:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if color:
                item.setForeground(QColor(color))
            if c == 0 and datos is not None:
                item.setData(Qt.UserRole, datos[r])
            tabla.setItem(r, c, item)
    # Si había una fila seleccionada y sigue existiendo, vuelve a seleccionarla
    if seleccionado is not None and datos is not None:
        for r, d in enumerate(datos):
            if d == seleccionado:
                tabla.selectRow(r)
                break


def dato_seleccionado(tabla: QTableWidget):
    fila = tabla.currentRow()
    if fila < 0 or tabla.isRowHidden(fila):
        return None
    item = tabla.item(fila, 0)
    return item.data(Qt.UserRole) if item else None


def filtrar_tabla(tabla: QTableWidget, texto: str):
    """Oculta las filas que no contienen el texto buscado (sin importar mayúsculas)."""
    buscado = texto.strip().lower()
    for r in range(tabla.rowCount()):
        coincide = not buscado or any(
            buscado in (tabla.item(r, c).text().lower() if tabla.item(r, c) else "")
            for c in range(tabla.columnCount())
        )
        tabla.setRowHidden(r, not coincide)
