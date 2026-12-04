import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["TIENDA_DB"] = f"sqlite:///{_tmp}/test.db"
os.environ["TIENDA_MEDIA"] = f"{_tmp}/media"
os.environ["TIENDA_SECRET"] = "clave-de-pruebas"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from database import SessionLocal  # noqa: E402
from main import app  # noqa: E402
from models import Usuario  # noqa: E402
from security import hashear_password  # noqa: E402

client = TestClient(app)


def cabecera(token):
    return {"Authorization": f"Bearer {token}"}


def login(email, password="clave12345"):
    r = client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return cabecera(r.json()["token"])


@pytest.fixture(scope="module")
def sesiones():
    with SessionLocal() as db:
        db.add(Usuario(nombre="Dueño", email="dueno@t.mx", rol="dueno", password_hash=hashear_password("clave12345")))
        db.add(Usuario(nombre="Empleado", email="emp@t.mx", rol="empleado", password_hash=hashear_password("clave12345")))
        db.commit()
    r = client.post("/auth/registro", json={"nombre": "Ana", "email": "ana@t.mx", "password": "clave12345"})
    assert r.status_code == 201
    dueno = login("dueno@t.mx")
    juego = client.post("/juegos", json={"nombre": "Juego base"}, headers=dueno).json()
    return {"dueno": dueno, "emp": login("emp@t.mx"), "cliente": login("ana@t.mx"), "juego_id": juego["id"]}


def test_registro_duplicado_y_login_malo(sesiones):
    r = client.post("/auth/registro", json={"nombre": "Ana", "email": "ANA@t.mx", "password": "clave12345"})
    assert r.status_code == 409
    r = client.post("/auth/login", json={"email": "ana@t.mx", "password": "incorrecta1"})
    assert r.status_code == 401


def test_registro_no_permite_elegir_rol(sesiones):
    r = client.post("/auth/registro", json={"nombre": "Eve", "email": "eve@t.mx", "password": "clave12345", "rol": "dueno"})
    assert r.json()["usuario"]["rol"] == "cliente"


def test_permisos_por_rol(sesiones):
    datos = {"nombre": "Pokémon"}
    assert client.post("/juegos", json=datos).status_code == 401
    assert client.post("/juegos", json=datos, headers=sesiones["cliente"]).status_code == 403
    assert client.post("/juegos", json=datos, headers=sesiones["emp"]).status_code == 403
    assert client.post("/juegos", json=datos, headers=sesiones["dueno"]).status_code == 201


def test_flujo_cartas_sueltas_por_pasos(sesiones):
    d = sesiones["dueno"]
    juego = client.get("/juegos").json()[0]
    exp = client.post("/expansiones", json={"juego_id": juego["id"], "nombre": "Paldean Fates"}, headers=d).json()
    carta = client.post("/cartas", json={"expansion_id": exp["id"], "nombre": "Charizard ex", "numero": "054"}, headers=d).json()
    vacia = client.post("/cartas", json={"expansion_id": exp["id"], "nombre": "Sin stock"}, headers=d).json()
    ver = client.post("/versiones", json={"carta_id": carta["id"], "arte": "Arte alterno"}, headers=d).json()
    ver2 = client.post("/versiones", json={"carta_id": vacia["id"], "arte": "Normal"}, headers=d).json()
    for cond, precio, cant in (("played", 100, 1), ("mint", 900, 2)):
        r = client.post("/existencias", json={"version_id": ver["id"], "condicion": cond, "precio": precio, "cantidad": cant}, headers=d)
        assert r.status_code == 201
    client.post("/existencias", json={"version_id": ver2["id"], "condicion": "mint", "precio": 50, "cantidad": 0}, headers=d)

    # condición duplicada para la misma versión
    r = client.post("/existencias", json={"version_id": ver["id"], "condicion": "mint", "precio": 1, "cantidad": 1}, headers=d)
    assert r.status_code == 409
    # condición inválida
    r = client.post("/existencias", json={"version_id": ver["id"], "condicion": "roto", "precio": 1}, headers=d)
    assert r.status_code == 422

    cartas = client.get(f"/expansiones/{exp['id']}/cartas").json()
    assert [c["nombre"] for c in cartas] == ["Charizard ex"]  # la carta sin stock no se muestra
    assert len(client.get(f"/expansiones/{exp['id']}/cartas?solo_disponibles=false").json()) == 2

    detalle = client.get(f"/cartas/{carta['id']}").json()
    assert detalle["versiones"][0]["arte"] == "Arte alterno"
    assert [e["condicion"] for e in detalle["versiones"][0]["existencias"]] == ["mint", "played"]

    # empleado ajusta cantidad pero no puede cambiar precio
    ex_id = detalle["versiones"][0]["existencias"][0]["id"]
    assert client.patch(f"/existencias/{ex_id}/cantidad", json={"cantidad": 0}, headers=sesiones["emp"]).status_code == 200
    assert client.patch(f"/existencias/{ex_id}", json={"precio": 1}, headers=sesiones["emp"]).status_code == 403
    assert client.patch(f"/existencias/{ex_id}", json={"precio": 950}, headers=d).json()["precio"] == 950
    detalle = client.get(f"/cartas/{carta['id']}").json()
    assert [e["condicion"] for e in detalle["versiones"][0]["existencias"]] == ["played"]  # mint agotada


def test_reverso_de_la_carta_y_fondo_del_juego(sesiones):
    d = sesiones["dueno"]
    juego = client.post("/juegos", json={"nombre": "Juego con fondo", "fondo_url": "/media/fondo.jpg"}, headers=d).json()
    assert juego["fondo_url"] == "/media/fondo.jpg"
    assert any(j["fondo_url"] == "/media/fondo.jpg" for j in client.get("/juegos").json())  # la página lo recibe
    assert client.patch(f"/juegos/{juego['id']}", json={"fondo_url": "/media/otro.jpg"}, headers=d).json()["fondo_url"] == "/media/otro.jpg"

    exp = client.post("/expansiones", json={"juego_id": juego["id"], "nombre": "Set con reverso"}, headers=d).json()
    carta = client.post("/cartas", json={"expansion_id": exp["id"], "nombre": "Carta con reverso"}, headers=d).json()
    ver = client.post("/versiones", json={"carta_id": carta["id"], "arte": "Normal", "imagen_url": "/media/frente.png",
                                          "imagen_trasera_url": "/media/reverso.png"}, headers=d).json()
    assert ver["imagen_trasera_url"] == "/media/reverso.png"
    sin = client.post("/versiones", json={"carta_id": carta["id"], "arte": "Sin reverso"}, headers=d).json()
    for v in (ver, sin):
        client.post("/existencias", json={"version_id": v["id"], "condicion": "mint", "precio": 10, "cantidad": 1}, headers=d)
    artes = {v["arte"]: v for v in client.get(f"/cartas/{carta['id']}").json()["versiones"]}
    assert artes["Normal"]["imagen_trasera_url"] == "/media/reverso.png"
    assert artes["Sin reverso"]["imagen_trasera_url"] is None


def test_apartados_stock_y_limite(sesiones):
    d, emp, cli = sesiones["dueno"], sesiones["emp"], sesiones["cliente"]
    prod = client.post("/productos", json={
        "nombre": "Booster Box preventa", "tipo": "booster_box", "juego_id": sesiones["juego_id"], "en_venta_libre": False,
        "en_preventa": True, "precio_preventa": 2800, "stock_preventa": 3, "limite_por_cliente": 2,
    }, headers=d).json()

    assert client.post("/apartados", json={"producto_id": prod["id"]}).status_code == 401
    r = client.post("/apartados", json={"producto_id": prod["id"], "cantidad": 2}, headers=cli)
    assert r.status_code == 201
    apartado = r.json()
    assert apartado["producto_precio"] == 2800
    assert client.get(f"/productos/{prod['id']}").json()["stock_preventa"] == 1

    # límite por cliente (ya apartó 2)
    assert client.post("/apartados", json={"producto_id": prod["id"]}, headers=cli).status_code == 409

    # cancelar devuelve las piezas al cupo de preventa
    assert client.post(f"/apartados/{apartado['id']}/cancelar", headers=cli).status_code == 200
    assert client.get(f"/productos/{prod['id']}").json()["stock_preventa"] == 3
    assert client.post(f"/apartados/{apartado['id']}/cancelar", headers=cli).status_code == 409

    # sin stock suficiente
    assert client.post("/apartados", json={"producto_id": prod["id"], "cantidad": 2}, headers=cli).status_code == 201
    otro = client.post("/auth/registro", json={"nombre": "Beto", "email": "beto@t.mx", "password": "clave12345"}).json()
    r = client.post("/apartados", json={"producto_id": prod["id"], "cantidad": 2}, headers=cabecera(otro["token"]))
    assert r.status_code == 409

    # un cliente no ve apartados ajenos ni la lista del personal
    assert client.get("/apartados", headers=cli).status_code == 403
    pendientes = client.get("/apartados?estado=pendiente", headers=emp).json()
    assert any(a["cliente_email"] == "ana@t.mx" for a in pendientes)

    # empleado entrega: se registra venta y alimenta "lo más vendido"
    ap = [a for a in pendientes if a["producto_id"] == prod["id"]][0]
    assert client.patch(f"/apartados/{ap['id']}/estado", json={"estado": "entregado"}, headers=emp).status_code == 200
    assert client.patch(f"/apartados/{ap['id']}/estado", json={"estado": "cancelado"}, headers=emp).status_code == 409
    top = client.get("/destacados/mas-vendidos").json()
    assert top[0]["producto"]["id"] == prod["id"] and top[0]["vendidos"] == 2


def test_venta_mostrador_y_stock_producto(sesiones):
    d, emp = sesiones["dueno"], sesiones["emp"]
    prod = client.post("/productos", json={"nombre": "Sobre", "precio": 95, "stock": 5}, headers=d).json()
    assert client.patch(f"/productos/{prod['id']}/stock", json={"stock": 4}, headers=emp).json()["stock"] == 4
    assert client.post("/ventas", json={"producto_id": prod["id"], "cantidad": 5}, headers=emp).status_code == 409
    assert client.post("/ventas", json={"producto_id": prod["id"], "cantidad": 4}, headers=emp).status_code == 201
    assert client.get(f"/productos/{prod['id']}").json()["stock"] == 0
    assert client.post("/ventas", json={"cantidad": 1}, headers=emp).status_code == 422


def test_novedades_y_preventas(sesiones):
    assert len(client.get("/destacados/novedades?limite=2").json()) == 2
    assert all(p["en_preventa"] for p in client.get("/preventas").json())


def test_precios_y_piezas_separados_venta_libre_y_preventa(sesiones):
    d, emp = sesiones["dueno"], sesiones["emp"]
    base = {"nombre": "Caja mixta", "tipo": "etb", "juego_id": sesiones["juego_id"]}

    # Reglas: al menos un modo, y precio en cada modo que se active
    assert client.post("/productos", json=dict(base, en_venta_libre=False), headers=d).status_code == 422
    assert client.post("/productos", json=dict(base, precio=0), headers=d).status_code == 422
    assert client.post("/productos", json=dict(base, en_venta_libre=False, en_preventa=True), headers=d).status_code == 422

    solo_libre = client.post("/productos", json=dict(base, nombre="Solo libre", precio=100, stock=2), headers=d).json()
    solo_pre = client.post("/productos", json=dict(
        base, nombre="Solo preventa", en_venta_libre=False, en_preventa=True, precio_preventa=90, stock_preventa=5), headers=d).json()
    ambas = client.post("/productos", json=dict(
        base, nombre="En las dos", precio=150, stock=1, en_preventa=True, precio_preventa=120, stock_preventa=4), headers=d).json()

    # Cada catálogo muestra lo suyo; el que está en las dos aparece en ambos con su precio
    libre_ids = {p["id"] for p in client.get("/productos").json()}
    pre_ids = {p["id"] for p in client.get("/preventas").json()}
    assert {solo_libre["id"], ambas["id"]} <= libre_ids and solo_pre["id"] not in libre_ids
    assert {solo_pre["id"], ambas["id"]} <= pre_ids and solo_libre["id"] not in pre_ids
    assert (ambas["precio"], ambas["precio_preventa"]) == (150, 120)

    # Las preventas no se venden en mostrador y lo que no es preventa no se aparta
    cli = sesiones["cliente"]
    assert client.post("/ventas", json={"producto_id": solo_pre["id"]}, headers=emp).status_code == 409
    assert client.post("/apartados", json={"producto_id": solo_libre["id"]}, headers=cli).status_code == 409

    # Cada modo tiene sus propias piezas
    client.post("/apartados", json={"producto_id": ambas["id"]}, headers=cli)
    client.post("/ventas", json={"producto_id": ambas["id"]}, headers=emp)
    actual = client.get(f"/productos/{ambas['id']}").json()
    assert (actual["stock"], actual["stock_preventa"]) == (0, 3)
    assert client.patch(f"/productos/{ambas['id']}/stock-preventa", json={"stock": 9}, headers=emp).json()["stock_preventa"] == 9

    # El apartado conserva el precio prometido aunque después cambie
    client.patch(f"/productos/{ambas['id']}", json={"precio_preventa": 999}, headers=d)
    mio = [a for a in client.get("/apartados/mios", headers=cli).json() if a["producto_id"] == ambas["id"]][0]
    assert mio["producto_precio"] == 120

    # No se puede dejar un producto sin ningún modo al editarlo
    r = client.patch(f"/productos/{solo_libre['id']}", json={"en_venta_libre": False}, headers=d)
    assert r.status_code == 422


def test_juego_en_destacados_y_preventas(sesiones):
    d = sesiones["dueno"]
    j1 = client.post("/juegos", json={"nombre": "Juego Uno"}, headers=d).json()
    j2 = client.post("/juegos", json={"nombre": "Juego Dos"}, headers=d).json()
    p1 = client.post("/productos", json={"nombre": "Producto J1", "juego_id": j1["id"], "precio": 10, "stock": 1,
                                         "en_preventa": True, "precio_preventa": 9, "stock_preventa": 1}, headers=d).json()
    client.post("/productos", json={"nombre": "Producto J2", "juego_id": j2["id"], "precio": 10, "stock": 1}, headers=d)
    assert [p["id"] for p in client.get(f"/destacados/novedades?juego_id={j1['id']}").json()] == [p1["id"]]
    assert [p["id"] for p in client.get(f"/preventas?juego_id={j1['id']}").json()] == [p1["id"]]
    assert client.get(f"/preventas?juego_id={j2['id']}").json() == []
    assert client.get(f"/destacados/mas-vendidos?juego_id={j2['id']}").json() == []


def test_carta_ya_no_lleva_rareza(sesiones):
    d = sesiones["dueno"]
    juego = client.post("/juegos", json={"nombre": "Juego Rareza"}, headers=d).json()
    exp = client.post("/expansiones", json={"juego_id": juego["id"], "nombre": "Set"}, headers=d).json()
    carta = client.post("/cartas", json={"expansion_id": exp["id"], "nombre": "Carta", "rareza": "Rara"}, headers=d).json()
    assert "rareza" not in carta and "rareza" not in client.get(f"/cartas/{carta['id']}").json()


def test_dueno_oculta_producto_y_crea_empleado(sesiones):
    d = sesiones["dueno"]
    prod = client.post("/productos", json={"nombre": "Oculto", "precio": 10, "stock": 1}, headers=d).json()
    client.patch(f"/productos/{prod['id']}", json={"activo": False}, headers=d)
    assert client.get(f"/productos/{prod['id']}").status_code == 404
    assert all(p["id"] != prod["id"] for p in client.get("/productos").json())
    r = client.post("/usuarios", json={"nombre": "Nuevo", "email": "nuevo@t.mx", "password": "clave12345"}, headers=d)
    assert r.status_code == 201 and r.json()["rol"] == "empleado"


def test_subida_de_imagenes(sesiones):
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 50
    r = client.post("/imagenes", files={"archivo": ("a.png", png, "image/png")}, headers=sesiones["dueno"])
    assert r.status_code == 200
    assert client.get(r.json()["url"]).content == png
    r = client.post("/imagenes", files={"archivo": ("a.png", b"no soy imagen", "image/png")}, headers=sesiones["dueno"])
    assert r.status_code == 400
    r = client.post("/imagenes", files={"archivo": ("a.exe", png, "image/png")}, headers=sesiones["dueno"])
    assert r.status_code == 400
    r = client.post("/imagenes", files={"archivo": ("a.png", png, "image/png")}, headers=sesiones["emp"])
    assert r.status_code == 403


def test_inventario_cartas_para_empleado(sesiones):
    filas = client.get("/admin/inventario-cartas", headers=sesiones["emp"]).json()
    assert filas and {"carta", "condicion", "cantidad", "precio"} <= set(filas[0])
    assert client.get("/admin/inventario-cartas", headers=sesiones["cliente"]).status_code == 403


def test_producto_general_sin_juego_sale_en_todos_los_juegos(sesiones):
    d = sesiones["dueno"]
    taza = client.post("/productos", json={"nombre": "Taza de prueba", "tipo": "merch", "precio": 150, "stock": 5}, headers=d)
    assert taza.status_code == 201 and taza.json()["juego_id"] is None
    # sin importar el juego que se mire, la taza aparece
    for juego in client.get("/juegos").json():
        nombres = [p["nombre"] for p in client.get("/productos", params={"juego_id": juego["id"]}).json()]
        assert "Taza de prueba" in nombres
    solo = [p["nombre"] for p in client.get("/productos", params={"solo_generales": True}).json()]
    assert "Taza de prueba" in solo and "Booster Box preventa" not in solo
    # no puede ser preventa
    r = client.post("/productos", json={"nombre": "Playera", "tipo": "merch", "en_venta_libre": False,
                                        "en_preventa": True, "precio_preventa": 300, "stock_preventa": 3}, headers=d)
    assert r.status_code == 422


def test_eventos_por_juego(sesiones):
    d, cli = sesiones["dueno"], sesiones["cliente"]
    j1 = sesiones["juego_id"]
    j2 = client.post("/juegos", json={"nombre": "Juego con otro evento"}, headers=d).json()["id"]
    r = client.post("/eventos", json={"juego_id": j1, "tipo": "draft", "inicia": "2099-01-01T18:30:00",
                                      "nombre": "Draft de prueba"}, headers=d)
    assert r.status_code == 201 and r.json()["imagen_url"] is None
    flyer = client.patch(f"/eventos/{r.json()['id']}", json={"imagen_url": "/media/flyer.png"}, headers=d)
    assert flyer.json()["imagen_url"] == "/media/flyer.png"
    assert client.patch(f"/eventos/{r.json()['id']}", json={"precio": 80}, headers=d).json()["precio"] == 80
    assert client.patch(f"/eventos/{r.json()['id']}", json={"precio": -5}, headers=d).status_code == 422
    assert any(e["nombre"] == "Draft de prueba" for e in client.get("/eventos", params={"juego_id": j1}).json())
    assert all(e["nombre"] != "Draft de prueba" for e in client.get("/eventos", params={"juego_id": j2}).json())
    # los eventos pasados no salen al público, pero el dueño sí los ve
    client.post("/eventos", json={"juego_id": j1, "inicia": "2020-01-01T18:00:00", "nombre": "Viejo"}, headers=d)
    assert all(e["nombre"] != "Viejo" for e in client.get("/eventos").json())
    assert any(e["nombre"] == "Viejo" for e in client.get("/admin/eventos", headers=d).json())
    # solo se aceptan los tipos de evento conocidos y solo el dueño puede crear
    assert client.post("/eventos", json={"juego_id": j1, "tipo": "inventado", "inicia": "2099-01-01T18:00:00"}, headers=d).status_code == 422
    assert client.post("/eventos", json={"juego_id": j1, "inicia": "2099-01-01T18:00:00"}, headers=cli).status_code == 403


def test_reporte_semanal_ganancia_real(sesiones):
    """Gastas 1000 y vendes 1300 -> ganancia real 300. Gastas 1000 y vendes 500 -> -500."""
    from datetime import datetime as dt

    from models import Producto, Venta

    d = sesiones["dueno"]
    prod = client.post("/productos", json={"nombre": "Producto de reporte", "tipo": "otro", "precio": 100, "stock": 0,
                                           "juego_id": sesiones["juego_id"]}, headers=d).json()
    with SessionLocal() as db:
        db.add(Venta(producto_id=prod["id"], cantidad=10, precio_unitario=100, fecha=dt(2020, 1, 8, 12)))   # miércoles
        db.add(Venta(producto_id=prod["id"], cantidad=3, precio_unitario=100, fecha=dt(2020, 1, 12, 12)))   # domingo
        db.add(Venta(producto_id=prod["id"], cantidad=99, precio_unitario=100, fecha=dt(2020, 1, 13, 12)))  # lunes: otra semana
        db.add(Venta(producto_id=prod["id"], cantidad=5, precio_unitario=100, fecha=dt(2020, 1, 14, 12)))   # semana siguiente
        db.commit()
    for fecha in ("2020-01-07T10:00:00", "2020-01-14T10:00:00"):
        r = client.post("/compras", json={"concepto": "Cajas", "cantidad": 10, "costo_unitario": 100, "fecha": fecha}, headers=d)
        assert r.status_code == 201 and r.json()["total"] == 1000

    # semana 1: 13 piezas x $100 = $1,300; gastó $1,000 -> +300
    r1 = client.post("/reportes/semanales/cerrar", params={"fecha": "2020-01-10"}, headers=d).json()
    assert (r1["inicio"], r1["fin"]) == ("2020-01-06", "2020-01-12")
    assert (r1["dinero_vendido"], r1["piezas_vendidas"], r1["gasto_compras"], r1["ganancia_real"]) == (1300, 13, 1000, 300)
    assert r1["detalle"] == [{"nombre": "Producto de reporte", "piezas": 13, "dinero": 1300}]
    # semana 2: vendió 99 + 5 piezas (la del lunes entra aquí)
    r2 = client.post("/reportes/semanales/cerrar", params={"fecha": "2020-01-15"}, headers=d).json()
    assert r2["dinero_vendido"] == 10400 and r2["ganancia_real"] == 9400
    # vender poco da pérdida: quitamos las ventas grandes y recalculamos la misma semana
    with SessionLocal() as db:
        for v in db.query(Venta).filter(Venta.cantidad == 99):
            db.delete(v)
        db.commit()
    r2 = client.post("/reportes/semanales/cerrar", params={"fecha": "2020-01-15"}, headers=d).json()
    assert (r2["dinero_vendido"], r2["ganancia_real"]) == (500, -500)
    todos = client.get("/reportes/semanales", headers=d).json()
    assert len([x for x in todos if x["inicio"] in ("2020-01-06", "2020-01-13")]) == 2  # recalcular no duplica


def test_compra_suma_inventario_y_solo_dueno(sesiones):
    d, emp = sesiones["dueno"], sesiones["emp"]
    prod = client.post("/productos", json={"nombre": "Para comprar", "tipo": "otro", "precio": 50, "stock": 2,
                                           "juego_id": sesiones["juego_id"]}, headers=d).json()
    r = client.post("/compras", json={"producto_id": prod["id"], "cantidad": 5, "costo_unitario": 30,
                                      "sumar_al_inventario": True}, headers=d)
    assert r.status_code == 201 and r.json()["concepto"] == "Para comprar"
    assert client.get(f"/productos/{prod['id']}").json()["stock"] == 7
    assert client.post("/compras", json={"cantidad": 1, "costo_unitario": 10}, headers=d).status_code == 422  # sin concepto
    assert client.post("/compras", json={"concepto": "X", "costo_unitario": 10}, headers=emp).status_code == 403
    assert client.post("/reportes/semanales/cerrar", headers=emp).status_code == 403


# ---------- importación desde TCGdex (con datos de ejemplo, sin internet) ----------
WEBP = b"RIFF\x1a\x00\x00\x00WEBPVP8 " + b"\x00" * 10


@pytest.fixture
def tcgdex_falso(monkeypatch):
    import tcgdex
    cartas = [{"id": f"demo1-{n}", "localId": n, "name": nom, "image": f"https://assets.tcgdex.net/es/demo/demo1/{n}"}
              for n, nom in (("001", "Bulbasaur"), ("002", "Ivysaur"))]
    cartas.append({"id": "demo1-003", "localId": "003", "name": "Sin arte"})
    monkeypatch.setattr(tcgdex, "listar_sets", lambda: [{"id": "demo1", "name": "Demo Uno", "cardCount": {"total": 3}}])
    monkeypatch.setattr(tcgdex, "detalle_set", lambda s: {"id": "demo1", "name": "Demo Uno", "releaseDate": "2020-08-14", "cards": cartas})
    monkeypatch.setattr(tcgdex, "descargar_imagen", lambda base: WEBP)


def test_tcgdex_solo_dueno_y_listados(sesiones, tcgdex_falso):
    assert client.get("/admin/tcgdex/sets", headers=sesiones["emp"]).status_code == 403
    sets = client.get("/admin/tcgdex/sets", headers=sesiones["dueno"]).json()
    assert sets == [{"id": "demo1", "nombre": "Demo Uno", "total": 3}]
    cartas = client.get("/admin/tcgdex/sets/demo1", headers=sesiones["dueno"]).json()["cartas"]
    assert [c["numero"] for c in cartas] == ["001", "002", "003"] and not cartas[2]["con_imagen"]


def test_tcgdex_importa_sin_duplicar(sesiones, tcgdex_falso):
    h = sesiones["dueno"]
    cuerpo = {"juego_id": sesiones["juego_id"], "set_id": "demo1", "cartas": ["001", "003"], "imagen_trasera_url": "/media/reverso.png"}
    r = client.post("/admin/tcgdex/importar", json=cuerpo, headers=h).json()
    assert (r["creadas"], r["existentes"], r["sin_imagen"]) == (2, 0, 1)
    r2 = client.post("/admin/tcgdex/importar", json=dict(cuerpo, cartas=None), headers=h).json()
    assert (r2["creadas"], r2["existentes"]) == (1, 2) and r2["expansion_id"] == r["expansion_id"]
    exp = client.get(f"/admin/juegos/{sesiones['juego_id']}/expansiones", headers=h).json()
    assert [e["nombre"] for e in exp].count("Demo Uno") == 1 and exp[0]["fecha_lanzamiento"] == "2020-08-14"
    carta = client.get(f"/expansiones/{r['expansion_id']}/cartas", params={"solo_disponibles": False}).json()
    c1 = next(c for c in carta if c["numero"] == "001")
    assert c1["imagen_url"] == "/media/tcgdex-demo1-001.webp"
    det = client.get(f"/cartas/{c1['id']}", params={"incluir_agotadas": True}).json()
    assert det["versiones"][0]["imagen_trasera_url"] == "/media/reverso.png"
    assert client.get(c1["imagen_url"]).status_code == 200


def test_tcgdex_rechaza_hosts_ajenos():
    import tcgdex
    with pytest.raises(tcgdex.TcgdexError):
        tcgdex.descargar_imagen("https://malo.example.com/x")


def test_tcgdex_error_de_conexion(sesiones, monkeypatch):
    import tcgdex
    def falla(): raise tcgdex.TcgdexError("sin internet")
    monkeypatch.setattr(tcgdex, "listar_sets", falla)
    r = client.get("/admin/tcgdex/sets", headers=sesiones["dueno"])
    assert r.status_code == 502 and "sin internet" in r.json()["detail"]


def test_tcgdex_buscar_y_traer_imagen_de_un_arte(sesiones, monkeypatch):
    import tcgdex
    monkeypatch.setattr(tcgdex, "buscar_cartas", lambda n: [{"id": "base1-4", "localId": "4", "name": "Charizard", "image": "https://assets.tcgdex.net/es/base/base1/4"}])
    monkeypatch.setattr(tcgdex, "detalle_carta", lambda i: {"id": i, "localId": "4", "name": "Charizard", "image": "https://assets.tcgdex.net/es/base/base1/4", "set": {"name": "Set Base"}, "rarity": "Rara Holo"})
    monkeypatch.setattr(tcgdex, "descargar_imagen", lambda base: WEBP)
    h = sesiones["dueno"]
    assert client.get("/admin/tcgdex/buscar", params={"q": "Chari"}, headers=sesiones["emp"]).status_code == 403
    r = client.get("/admin/tcgdex/buscar", params={"q": "Chari"}, headers=h).json()
    assert r[0]["set_id"] == "base1" and r[0]["numero"] == "4"
    img = client.post("/admin/tcgdex/imagen", json={"card_id": "base1-4"}, headers=h).json()
    assert img["url"] == "/media/tcgdex-base1-4.webp" and img["arte"] == "Set Base 4"
    assert client.get(img["url"]).status_code == 200
    assert client.post("/admin/tcgdex/imagen", json={"card_id": "../x"}, headers=h).status_code == 422
