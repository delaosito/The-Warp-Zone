"""Pruebas del panel de escritorio contra la API real (sin abrir ventanas en pantalla).

Arrancan un servidor temporal con datos de demostración y manejan las pantallas como lo haría
una persona: eligen filas, pulsan botones y llenan formularios.

Ejecutar POR SEPARADO de las pruebas de la API:   python -m pytest test_panel.py -q
"""
import os
import sys
import tempfile
import threading
import time

import pytest

if "main" in sys.modules:
    pytest.skip("Ejecuta este archivo solo:  python -m pytest test_panel.py", allow_module_level=True)

_tmp = tempfile.mkdtemp()
os.environ["TIENDA_DB"] = f"sqlite:///{_tmp}/panel.db"
os.environ["TIENDA_MEDIA"] = f"{_tmp}/media"
os.environ["TIENDA_SECRET"] = "clave-de-pruebas-del-panel-0123456789"
os.environ["QT_QPA_PLATFORM"] = "offscreen"

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import seed  # noqa: E402,F401  (carga los datos de demostración)
from main import app as api_app  # noqa: E402
from panel import dialogos  # noqa: E402
from panel.api_client import Api, ApiError  # noqa: E402
from panel.ventana_login import VentanaLogin  # noqa: E402
from panel.pantallas.reportes import PantallaReportes
from panel.ventana_principal import VentanaPrincipal  # noqa: E402

PUERTO = 8765
URL = f"http://127.0.0.1:{PUERTO}"
qt = QApplication.instance() or QApplication([])
MENSAJES: list[str] = []


@pytest.fixture(scope="module", autouse=True)
def servidor():
    servidor = uvicorn.Server(uvicorn.Config(api_app, host="127.0.0.1", port=PUERTO, log_level="error"))
    hilo = threading.Thread(target=servidor.run, daemon=True)
    hilo.start()
    for _ in range(100):
        if servidor.started:
            break
        time.sleep(0.05)
    yield
    servidor.should_exit = True
    hilo.join(timeout=5)


@pytest.fixture(autouse=True)
def cajas_de_mensaje(monkeypatch):
    """Los cuadros de mensaje no se muestran: se guardan y se responde «sí» al primer botón."""
    MENSAJES.clear()

    def exec_falso(self):
        MENSAJES.append(self.text())
        return 0

    monkeypatch.setattr(QMessageBox, "exec", exec_falso)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: self.buttons()[0])


def api_como(correo: str) -> Api:
    api = Api(URL)
    api.iniciar_sesion(correo, "demo12345")
    return api


def seleccionar(tabla, texto: str):
    for r in range(tabla.rowCount()):
        if any(tabla.item(r, c) and texto in tabla.item(r, c).text() for c in range(tabla.columnCount())):
            tabla.setCurrentCell(r, 0)
            return
    raise AssertionError(f"No hay fila con «{texto}»")


def filas(tabla) -> list[str]:
    return [" | ".join(tabla.item(r, c).text() for c in range(tabla.columnCount())) for r in range(tabla.rowCount())]


# ------------------------------------------------------------------ login
def test_login_rechaza_contrasena_mala_y_clientes():
    v = VentanaLogin()
    v.url.setText(URL)
    recibidas = []
    v.sesion_iniciada.connect(recibidas.append)

    v.correo.setText("dueno@demo.mx")
    v.contrasena.setText("incorrecta")
    v._entrar()
    assert "incorrectos" in v.error.text() and not recibidas

    v.correo.setText("cliente@demo.mx")
    v.contrasena.setText("demo12345")
    v._entrar()
    assert "solo para el personal" in v.error.text() and not recibidas

    v.correo.setText("empleado@demo.mx")
    v.contrasena.setText("demo12345")
    v._entrar()
    assert len(recibidas) == 1 and recibidas[0].usuario["rol"] == "empleado"


def test_error_claro_si_el_servidor_esta_apagado():
    with pytest.raises(ApiError) as e:
        Api("http://127.0.0.1:9").iniciar_sesion("a@b.mx", "x")
    assert "No se pudo conectar" in e.value.mensaje


# ------------------------------------------------------------------ menú por rol
def test_menu_segun_el_rol():
    empleado = VentanaPrincipal(api_como("empleado@demo.mx"))
    dueno = VentanaPrincipal(api_como("dueno@demo.mx"))
    assert [b.text() for b in empleado.grupo.buttons()] == ["Apartados", "Inventario", "Venta en mostrador"]
    assert len(dueno.grupo.buttons()) == 6


# ------------------------------------------------------------------ apartados
def test_apartados_entregar_y_cancelar():
    cliente = api_como("cliente@demo.mx")
    caja = next(p for p in cliente.get("/preventas") if p["nombre"] == "Mega Evolution Booster Box")
    stock_inicial = caja["stock_preventa"]
    a1 = cliente.post("/apartados", {"producto_id": caja["id"], "cantidad": 1})
    a2 = cliente.post("/apartados", {"producto_id": caja["id"], "cantidad": 1})

    ventana = VentanaPrincipal(api_como("empleado@demo.mx"))
    pantalla = ventana.pantallas[0]
    pantalla.actualizar()
    assert len(filas(pantalla.tabla)) == 2
    assert not pantalla.btn_entregar.isEnabled()  # nada seleccionado

    pantalla.tabla.setCurrentCell(0, 0)
    assert pantalla.btn_entregar.isEnabled()
    texto = filas(pantalla.tabla)[0]
    assert "Cliente Demo" in texto and "$2,800.00" in texto  # el total a cobrar se calcula

    elegido = pantalla._seleccionado()["id"]
    pantalla._entregar()
    otro = a1["id"] if elegido == a2["id"] else a2["id"]
    pantalla.tabla.setCurrentCell(0, 0)
    assert pantalla._seleccionado()["id"] == otro
    pantalla._cancelar()

    assert pantalla.tabla.rowCount() == 0  # ya no hay pendientes
    pantalla.filtro.setCurrentIndex(1)     # Entregados
    assert pantalla.tabla.rowCount() == 1
    # El cancelado devolvió su pieza: el cupo bajó solo en 1 (la entregada)
    assert cliente.get(f"/productos/{caja['id']}")["stock_preventa"] == stock_inicial - 1


# ------------------------------------------------------------------ inventario
def test_inventario_ajusta_stock_y_cartas(monkeypatch):
    ventana = VentanaPrincipal(api_como("empleado@demo.mx"))
    pantalla = ventana.pantallas[1]
    pantalla.actualizar()

    productos = pantalla.libre
    seleccionar(productos.tabla, "Sobre Pokémon")
    antes = productos._seleccionado()["stock"]
    productos._sumar(1)
    assert productos._seleccionado()["stock"] == antes + 1
    productos._sumar(-1)
    assert productos._seleccionado()["stock"] == antes

    monkeypatch.setattr(dialogos.DialogoCantidad, "exec", lambda self: (self.cantidad.setValue(7), 1)[1])
    productos._cambiar()
    assert productos._seleccionado()["stock"] == 7

    # Preventas: el cupo se ajusta aparte de las piezas en tienda
    pantalla.pestanas.setCurrentWidget(pantalla.preventas)
    pre = pantalla.preventas
    seleccionar(pre.tabla, "Mega Evolution Booster Box")
    antes_pre = pre._seleccionado()["stock_preventa"]
    pre._sumar(1)
    assert pre._seleccionado()["stock_preventa"] == antes_pre + 1
    pre._sumar(-1)
    pantalla.pestanas.setCurrentWidget(productos)

    cartas = pantalla.cartas
    cartas.actualizar()
    seleccionar(cartas.tabla, "Pikachu")
    cartas._sumar(-1)
    assert cartas._seleccionado()["cantidad"] == 9


# ------------------------------------------------------------------ venta en mostrador
def test_venta_en_mostrador():
    api = api_como("empleado@demo.mx")
    ventana = VentanaPrincipal(api)
    pantalla = ventana.pantallas[2]
    pantalla.actualizar()

    seleccionar(pantalla.tabla, "Pikachu")
    pantalla.cantidad.setValue(2)
    pantalla._agregar()
    seleccionar(pantalla.tabla, "Paldean Fates Elite")
    pantalla._agregar()
    assert pantalla.total.text() == "Total: $1,250.00"  # 2 × $25 + $1,200

    pantalla.cantidad.setValue(500)
    seleccionar(pantalla.tabla, "Pikachu")
    pantalla._agregar()  # pide más de lo que hay: debe avisar y no agregar
    assert "Solo hay" in MENSAJES[-1] and pantalla.total.text() == "Total: $1,250.00"

    pantalla._cobrar()
    assert not pantalla.carrito and pantalla.total.text() == "Total: $0.00"
    ventas_pikachu = [f for f in api.get("/admin/inventario-cartas") if f["carta"] == "Pikachu"][0]
    assert ventas_pikachu["cantidad"] == 7  # 9 tras la prueba anterior − 2


# ------------------------------------------------------------------ catálogo (dueño)
def test_catalogo_productos_crear_ocultar_eliminar(monkeypatch):
    api = api_como("dueno@demo.mx")
    ventana = VentanaPrincipal(api)
    catalogo = ventana.pantallas[3]
    pestana = catalogo.productos
    pestana.actualizar()

    # Se simula al usuario llenando el formulario y pulsando «Guardar»
    monkeypatch.setattr(
        dialogos.DialogoProducto, "exec",
        lambda self: (self.nombre.setText("Playmat de prueba"), self.juego.setCurrentIndex(1),
                      self.precio.setValue(350), self.stock.setValue(4), self.en_preventa.setChecked(True),
                      self.precio_preventa.setValue(300), self.stock_preventa.setValue(5), self.limite.setValue(2), 1)[-1],
    )
    pestana._nuevo()
    assert any("Playmat de prueba" in f and "$300.00 · cupo 5" in f and "$350.00 · 4 pzas" in f
               for f in filas(pestana.tabla))
    nuevo = next(p for p in api.get("/admin/productos") if p["nombre"] == "Playmat de prueba")
    assert nuevo["limite_por_cliente"] == 2 and nuevo["fecha_lanzamiento"]

    seleccionar(pestana.tabla, "Playmat de prueba")
    pestana._alternar()
    assert next(p for p in api.get("/admin/productos") if p["id"] == nuevo["id"])["activo"] is False
    assert all(p["id"] != nuevo["id"] for p in api.get("/productos"))  # el público ya no lo ve
    assert any("Playmat de prueba" in f and "Oculto" in f for f in filas(pestana.tabla))

    pestana._borrar()
    assert not any("Playmat de prueba" in f for f in filas(pestana.tabla))


def test_catalogo_no_deja_eliminar_lo_que_tiene_ventas():
    api = api_como("dueno@demo.mx")
    ventana = VentanaPrincipal(api)
    pestana = ventana.pantallas[3].productos
    pestana.actualizar()
    seleccionar(pestana.tabla, "Sobre Pokémon")  # tiene ventas del demo
    pestana._borrar()
    assert any("ventas registradas" in m for m in MENSAJES)
    assert any("Sobre Pokémon" in f for f in filas(pestana.tabla))


def test_catalogo_cartas_artes_y_condiciones(monkeypatch):
    api = api_como("dueno@demo.mx")
    ventana = VentanaPrincipal(api)
    cartas = ventana.pantallas[3].cartas
    cartas.actualizar()
    cartas.combo_juego.setCurrentIndex(cartas.combo_juego.findText("Pokémon"))
    cartas.combo_set.setCurrentIndex(cartas.combo_set.findText("Paldean Fates"))
    seleccionar(cartas.tabla, "Charizard ex")
    assert len(filas(cartas.tabla_detalle)) == 3  # Normal NM, Normal Played, Arte alterno Mint

    monkeypatch.setattr(dialogos.DialogoArte, "exec", lambda self: (self.arte.setCurrentText("Full Art"), 1)[1])
    cartas._nuevo_arte()
    assert any("Full Art" in f and "sin condiciones" in f for f in filas(cartas.tabla_detalle))

    seleccionar(cartas.tabla_detalle, "Full Art")
    monkeypatch.setattr(dialogos.DialogoExistencia, "exec",
                        lambda self: (self.precio.setValue(700), self.cantidad.setValue(2), 1)[-1])
    cartas._nueva_condicion()
    assert any("Full Art" in f and "$700.00" in f for f in filas(cartas.tabla_detalle))

    seleccionar(cartas.tabla_detalle, "$700.00")
    monkeypatch.setattr(dialogos.DialogoExistencia, "exec",
                        lambda self: (self.precio.setValue(750), 1)[-1])
    cartas._editar_condicion()
    assert any("$750.00" in f for f in filas(cartas.tabla_detalle))

    # El arte con condición no se puede quitar sin vaciarlo antes
    seleccionar(cartas.tabla_detalle, "$750.00")
    cartas._quitar_arte()
    assert any("todavía tiene condiciones" in m for m in MENSAJES)
    cartas._quitar_condicion()
    seleccionar(cartas.tabla_detalle, "Full Art")
    cartas._quitar_arte()
    assert not any("Full Art" in f for f in filas(cartas.tabla_detalle))


def test_catalogo_juegos_y_sets(monkeypatch):
    api = api_como("dueno@demo.mx")
    ventana = VentanaPrincipal(api)
    pestana = ventana.pantallas[3].juegos
    pestana.actualizar()

    monkeypatch.setattr(dialogos.DialogoJuego, "exec", lambda self: (self.nombre.setText("Digimon"), 1)[1])
    pestana._nuevo_juego()
    seleccionar(pestana.tabla_juegos, "Digimon")
    monkeypatch.setattr(dialogos.DialogoSet, "exec", lambda self: (self.nombre.setText("Booster Set 1"), 1)[1])
    pestana._nuevo_set()
    assert any("Booster Set 1" in f for f in filas(pestana.tabla_sets))

    pestana._alternar_juego()  # oculto: sigue visible para el dueño, pero no para el público
    assert any("Digimon" in f and "Oculto" in f for f in filas(pestana.tabla_juegos))
    assert all(j["nombre"] != "Digimon" for j in httpx.get(URL + "/juegos").json())


def test_dialogos_de_arte_y_juego_traen_reverso_y_fondo(qapp=None):
    api = api_como("dueno@demo.mx")
    arte = dialogos.DialogoArte(None, api, {"arte": "Holo", "imagen_url": "/media/a.png", "imagen_trasera_url": "/media/b.png"})
    assert arte.datos()["imagen_trasera_url"] == "/media/b.png"
    assert dialogos.DialogoArte(None, api).datos()["imagen_trasera_url"] is None
    juego = dialogos.DialogoJuego(None, api, {"nombre": "X", "fondo_url": "/media/f.jpg"})
    assert juego.datos()["fondo_url"] == "/media/f.jpg"


# ------------------------------------------------------------------ empleados
def test_empleados_alta_y_desactivar(monkeypatch):
    api = api_como("dueno@demo.mx")
    ventana = VentanaPrincipal(api)
    pantalla = ventana.pantallas[5]
    pantalla.actualizar()
    assert any("Empleado Demo" in f for f in filas(pantalla.tabla))
    assert not any("Cliente Demo" in f for f in filas(pantalla.tabla))  # los clientes están en otro filtro

    monkeypatch.setattr(
        dialogos.DialogoEmpleado, "exec",
        lambda self: (self.nombre.setText("Laura Pérez"), self.correo.setText("laura@tienda.mx"),
                      self.contrasena.setText("clave-segura-1"), 1)[-1],
    )
    pantalla._nuevo()
    assert any("laura@tienda.mx" in f and "Empleado" in f for f in filas(pantalla.tabla))
    nueva = Api(URL)  # la nueva empleada ya puede entrar
    assert nueva.iniciar_sesion("laura@tienda.mx", "clave-segura-1")["rol"] == "empleado"

    seleccionar(pantalla.tabla, "laura@tienda.mx")
    pantalla._alternar()
    assert any("laura@tienda.mx" in f and "Desactivado" in f for f in filas(pantalla.tabla))
    with pytest.raises(ApiError):
        Api(URL).iniciar_sesion("laura@tienda.mx", "clave-segura-1")

    seleccionar(pantalla.tabla, "dueno@demo.mx")  # nadie puede quitarse el acceso a sí mismo
    pantalla._alternar()
    assert any("tu propio acceso" in m for m in MENSAJES)


def test_producto_lista_los_sets_del_juego_elegido():
    api = api_como("dueno@demo.mx")
    d = dialogos.DialogoProducto(None, api, api.get("/admin/juegos"))
    assert d.expansion.count() == 1                      # sin juego: solo «(Ninguno)»
    d.juego.setCurrentIndex(d.juego.findText("Pokémon"))
    nombres = [d.expansion.itemText(i) for i in range(d.expansion.count())]
    assert "Paldean Fates" in nombres and "Mega Evolution" in nombres


def test_producto_para_todos_los_juegos_solo_venta_libre(monkeypatch):
    api = api_como("dueno@demo.mx")
    d = dialogos.DialogoProducto(None, api, api.get("/admin/juegos"))
    assert d.juego.currentData() is None and not d.en_preventa.isEnabled()  # sin juego: no hay preventa
    d.nombre.setText("Playera de prueba")
    d.precio.setValue(250)
    d.stock.setValue(3)
    assert d.validar() is None
    datos = d.datos()
    assert datos["juego_id"] is None and datos["en_preventa"] is False and datos["en_venta_libre"] is True
    # al elegir un juego se vuelve a poder usar la preventa
    d.juego.setCurrentIndex(1)
    assert d.en_preventa.isEnabled()

    ventana = VentanaPrincipal(api)
    pestana = ventana.pantallas[3].productos
    monkeypatch.setattr(dialogos.DialogoProducto, "exec",
                        lambda self: (self.nombre.setText("Playera de prueba"), self.precio.setValue(250), 1)[-1])
    pestana._nuevo()
    assert any("Playera de prueba" in f and "Todos" in f for f in filas(pestana.tabla))
    # el público la ve en cualquier juego
    pokemon = next(j for j in api.get("/juegos") if j["nombre"] == "Pokémon")
    assert "Playera de prueba" in [p["nombre"] for p in api.get("/productos", juego_id=pokemon["id"])]


def test_catalogo_eventos_crear_ocultar_eliminar(monkeypatch):
    api = api_como("dueno@demo.mx")
    ventana = VentanaPrincipal(api)
    pestana = ventana.pantallas[3].eventos
    pestana.actualizar()
    pokemon = next(j for j in api.get("/juegos") if j["nombre"] == "Pokémon")

    monkeypatch.setattr(dialogos.DialogoEvento, "exec", lambda self: (
        self.juego.setCurrentIndex(self.juego.findText("Pokémon")), self.tipo.setCurrentIndex(self.tipo.findData("draft")),
        self.nombre.setText("Draft de panel"), self.dia.setDate(dialogos.QDate(2099, 3, 14)),
        self.hora.setTime(dialogos.QTime(19, 30)), self.con_precio.setChecked(True), self.precio.setValue(80), 1)[-1])
    pestana._nuevo()
    assert any("Draft de panel" in f and "14/03/2099  19:30" in f and "$80.00" in f and "Pokémon" in f for f in filas(pestana.tabla))
    assert any(e["nombre"] == "Draft de panel" for e in api.get("/eventos", juego_id=pokemon["id"]))

    seleccionar(pestana.tabla, "Draft de panel")
    pestana._alternar()
    assert all(e["nombre"] != "Draft de panel" for e in api.get("/eventos"))  # oculto: el público ya no lo ve
    pestana._borrar()
    assert not any("Draft de panel" in f for f in filas(pestana.tabla))

    # sin juego no deja guardar
    d = dialogos.DialogoEvento(None, api, api.get("/admin/juegos"))
    assert d.validar() == "Elige el juego del evento."


def test_reportes_compra_y_cierre_de_semana(monkeypatch):
    api = api_como("dueno@demo.mx")
    ventana = VentanaPrincipal(api)
    reportes = next(p for p in ventana.pantallas if isinstance(p, PantallaReportes))
    # registrar una compra con el formulario (suma piezas al inventario de la caja)
    antes = next(p for p in api.get("/productos") if p["nombre"] == "Sobre Pokémon (genérico)")["stock"]
    monkeypatch.setattr(dialogos.DialogoCompra, "exec", lambda self: (
        self.producto.setCurrentIndex(self.producto.findText("Sobre Pokémon (genérico)")),
        self.cantidad.setValue(10), self.costo.setValue(60), 1)[-1])
    reportes.compras.actualizar()
    reportes.compras._nueva()
    assert any("Sobre Pokémon" in f and "$600.00" in f for f in filas(reportes.compras.tabla))
    assert next(p for p in api.get("/productos") if p["nombre"] == "Sobre Pokémon (genérico)")["stock"] == antes + 10
    # el formulario valida
    d = dialogos.DialogoCompra(None, api.get("/admin/productos"))
    assert d.validar() is not None
    # botón «Simular fin de semana»
    monkeypatch.setattr("panel.pantallas.reportes.confirmar", lambda *a, **k: True)
    avisos = []
    monkeypatch.setattr("panel.pantallas.reportes.avisar", lambda parent, titulo, texto: avisos.append(texto))
    reportes.semanas.actualizar()
    reportes.semanas._cerrar()
    assert len(reportes.semanas.tabla.selectedItems()) > 0
    assert "Gastado en compras: $3,900.00" in avisos[0] and "Ganancia real:" in avisos[0]
    assert reportes.semanas.d_gasto.valor.text() == "$3,900.00"


def test_catalogo_importa_cartas_de_tcgdex(monkeypatch):
    import tcgdex
    del_set = [{"id": f"pan1-{n}", "localId": n, "name": nom, "image": f"https://assets.tcgdex.net/es/p/pan1/{n}"}
              for n, nom in (("001", "Pikachu"), ("002", "Raichu"))]
    monkeypatch.setattr(tcgdex, "listar_sets", lambda: [{"id": "pan1", "name": "Panel Uno", "cardCount": {"total": 2}}])
    monkeypatch.setattr(tcgdex, "detalle_set", lambda s: {"id": "pan1", "name": "Panel Uno", "releaseDate": "2021-01-01", "cards": del_set})
    monkeypatch.setattr(tcgdex, "descargar_imagen", lambda base: b"RIFF\x1a\x00\x00\x00WEBPVP8 " + b"\x00" * 10)

    def llenar(self):
        self.combo.setCurrentIndex(0)
        assert self.lista.count() == 2, (self.combo.count(), MENSAJES)
        self._marcar(True)
        self._guardar()
        return 1
    monkeypatch.setattr(dialogos.DialogoTcgdex, "exec", llenar)
    api = api_como("dueno@demo.mx")
    ventana = VentanaPrincipal(api)
    cartas = ventana.pantallas[3].cartas
    cartas.actualizar()
    cartas.combo_juego.setCurrentIndex(cartas.combo_juego.findText("Pokémon"))
    cartas._importar_tcgdex()
    assert any("Cartas nuevas: 2" in m for m in MENSAJES)
    assert cartas.combo_set.findText("Panel Uno") >= 0
    cartas.combo_set.setCurrentIndex(cartas.combo_set.findText("Panel Uno"))
    seleccionar(cartas.tabla, "Pikachu")
    assert cartas.carta["versiones"][0]["imagen_url"] == "/media/tcgdex-pan1-001.webp"


def test_arte_se_puede_traer_de_tcgdex(monkeypatch):
    import tcgdex
    monkeypatch.setattr(tcgdex, "buscar_cartas", lambda n: [{"id": "zz1-7", "localId": "7", "name": n, "image": "https://assets.tcgdex.net/es/z/zz1/7"}])
    monkeypatch.setattr(tcgdex, "detalle_carta", lambda i: {"id": i, "localId": "7", "name": "X", "image": "https://assets.tcgdex.net/es/z/zz1/7", "set": {"name": "Zeta"}})
    monkeypatch.setattr(tcgdex, "descargar_imagen", lambda base: b"RIFF\x1a\x00\x00\x00WEBPVP8 " + b"\x00" * 10)
    api = api_como("dueno@demo.mx")
    d = dialogos.DialogoArte(None, api, nombre_carta="Charizard")

    def elegir(self):
        assert self.lista.count() == 1
        self.lista.setCurrentRow(0)
        self._guardar()
        return 1
    monkeypatch.setattr(dialogos.DialogoBuscarTcgdex, "exec", elegir)
    d._buscar_tcgdex()
    assert d.imagen.url == "/media/tcgdex-zz1-7.webp" and d.arte.currentText() == "Zeta 7"
