"use strict";

/* The Warp Zone — página pública.
   Habla con la API del mismo servidor usando rutas relativas.

   Recorrido del cliente:
     #/                                 elegir juego
     #/juego/ID                         página base del juego (preventas, más vendido, novedades)
     #/juego/ID/productos               productos en venta libre
     #/juego/ID/preventas               preventas (se aparta y se paga en tienda)
     #/juego/ID/cartas                  cartas sueltas, paso 1: elegir set
     #/juego/ID/cartas/SET              cartas sueltas, paso 2: carta base → artes → condición y precio
     #/apartados                        mis apartados
*/

/* ---------- Utilidades ---------- */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const app = $("#app");

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESCAPES[c]);
const money = (n) => new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" }).format(n);

const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* sin almacenamiento */ } },
  del(k) { try { localStorage.removeItem(k); } catch { /* sin almacenamiento */ } },
};

const TIPOS = {
  booster_box: "Caja de sobres",
  booster_pack: "Sobre",
  etb: "Elite Trainer Box",
  deck: "Mazo",
  collection_box: "Caja de colección",
  accesorio: "Accesorio",
  merch: "Mercancía",
  otro: "Otro",
};
const TIPOS_EVENTO = { torneo: "Torneo", liga: "Liga", draft: "Draft", prerelease: "Prerelease", casual: "Juego casual", otro: "Evento" };
const CONDICIONES = {
  mint: "Mint",
  near_mint: "Near Mint",
  played: "Played",
  slightly_damaged: "Slightly Damaged",
  damaged: "Damaged",
};
const ESTADOS = { pendiente: "Pendiente: paga en tienda", entregado: "Entregado", cancelado: "Cancelado" };

function fechaCorta(iso) {
  if (!iso) return "";
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("es-MX", { day: "numeric", month: "long", year: "numeric" });
}
// Los eventos guardan la hora local de la tienda, sin zona horaria
function diaHoraEvento(iso) {
  const d = new Date(iso);
  const semana = d.toLocaleDateString("es-MX", { weekday: "long" });
  return {
    dia: d.getDate(),
    mes: d.toLocaleDateString("es-MX", { month: "short" }).replace(".", ""),
    cuando: `${semana[0].toUpperCase() + semana.slice(1)} ${d.getDate()} ${d.toLocaleDateString("es-MX", { month: "short" }).replace(".", "")} · ${d.toLocaleTimeString("es-MX", { hour: "numeric", minute: "2-digit", hour12: true })}`,
  };
}
function fechaHora(iso) {
  const d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
  return d.toLocaleString("es-MX", { dateStyle: "medium", timeStyle: "short" });
}

/* ---------- Estado y API ---------- */
const state = {
  token: store.get("warp_token"),
  usuario: null,
  juegos: [],
  juegosPorId: {},
  juegoId: null, // juego en el que está navegando el cliente
};

function mensajeError(data, status) {
  const d = data && data.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d.length) {
    const campo = String((d[0].loc || []).slice(-1)[0] || "");
    if (campo === "password") return "La contraseña debe tener al menos 8 caracteres.";
    if (campo === "email") return "Escribe un correo válido.";
    if (campo === "nombre") return "Escribe tu nombre (mínimo 2 letras).";
    return "Revisa los datos que ingresaste.";
  }
  return status >= 500 ? "Algo falló en el servidor. Inténtalo de nuevo en un momento." : "No se pudo completar la acción.";
}

async function api(path, { method = "GET", body } = {}) {
  const headers = {};
  if (body) headers["Content-Type"] = "application/json";
  if (state.token) headers["Authorization"] = "Bearer " + state.token;
  let res;
  try {
    res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new Error("No hay conexión con la tienda. Revisa tu internet e inténtalo de nuevo.");
  }
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch { /* sin cuerpo */ }
  if (!res.ok) {
    if (res.status === 401 && state.token) logout(true);
    throw new Error(mensajeError(data, res.status));
  }
  return data;
}

/* ---------- Sesión ---------- */
function renderCuenta() {
  const cont = $("#cuenta");
  if (state.usuario) {
    const nombre = state.usuario.nombre.split(" ")[0];
    cont.innerHTML = `
      <span class="saludo">Hola, ${esc(nombre)}</span>
      <a class="btn btn-ghost btn-sm" href="#/apartados">Mis apartados</a>
      <button class="btn btn-ghost btn-sm" type="button" data-logout>Salir</button>`;
  } else {
    cont.innerHTML = `
      <button class="btn btn-ghost btn-sm" type="button" data-auth="login">Entrar</button>
      <button class="btn btn-sm btn-hide-sm" type="button" data-auth="registro">Crear cuenta</button>`;
  }
}
async function cargarSesion() {
  if (state.token) {
    try { state.usuario = await api("/auth/yo"); } catch { state.usuario = null; }
  }
  renderCuenta();
}
function guardarSesion({ token, usuario }) {
  state.token = token;
  state.usuario = usuario;
  store.set("warp_token", token);
  renderCuenta();
}
function logout(expirada = false) {
  state.token = null;
  state.usuario = null;
  store.del("warp_token");
  renderCuenta();
  if (expirada) toast("Tu sesión expiró. Inicia sesión de nuevo.", "warn");
  if (location.hash.startsWith("#/apartados")) navegar();
}

/* ---------- Avisos y ventanas modales ---------- */
function toast(msg, tipo = "ok") {
  const el = document.createElement("div");
  el.className = "toast " + tipo;
  el.textContent = msg;
  $("#toasts").append(el);
  setTimeout(() => el.remove(), 4800);
}

let modalActual = null;
const sinAnimacion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// Transformación que deja la ventana del tamaño y lugar del elemento que se tocó (la carta, el botón…)
function desdeOrigen(modal, origen) {
  const m = modal.getBoundingClientRect();
  if (origen && origen.isConnected) {
    const o = origen.getBoundingClientRect();
    if (o.width > 0 && o.height > 0 && m.width > 0) {
      const s = Math.min(1, Math.max(o.width / m.width, o.height / m.height, 0.12));
      const dx = o.left + o.width / 2 - (m.left + m.width / 2);
      const dy = o.top + o.height / 2 - (m.top + m.height / 2);
      return `translate(${dx}px, ${dy}px) scale(${s})`;
    }
  }
  return "translateY(14px) scale(.94)";
}

function abrirModal(html, { size = "", origen = null } = {}) {
  cerrarModal(true);
  const overlay = document.createElement("div");
  overlay.className = "overlay";
  overlay.innerHTML = `
    <div class="modal ${size}" role="dialog" aria-modal="true" aria-labelledby="modal-title" tabindex="-1">
      <button class="close" type="button" aria-label="Cerrar" data-close>×</button>
      <div class="modal-content">${html}</div>
    </div>`;
  $("#modal-root").append(overlay);
  document.body.style.overflow = "hidden";
  const modal = $(".modal", overlay);
  modalActual = { overlay, modal, origen, previo: document.activeElement };
  overlay.addEventListener("mousedown", (e) => { if (e.target === overlay) cerrarModal(); });
  if (!sinAnimacion()) {
    // La ventana "sale" de la carta. Mientras se anima no hay barra de scroll.
    modal.style.overflow = "hidden";
    const anim = modal.animate(
      [{ transform: desdeOrigen(modal, origen), opacity: 0 }, { opacity: 1, offset: 0.4 }, { transform: "none", opacity: 1 }],
      { duration: 320, easing: "cubic-bezier(.2,.8,.2,1)" },
    );
    const fin = () => { modal.style.overflow = ""; };
    anim.onfinish = fin;
    anim.oncancel = fin;
  }
  modal.focus({ preventScroll: true });
  return $(".modal-content", overlay);
}

function cerrarModal(inmediato = false) {
  if (!modalActual) return;
  const { overlay, modal, origen, previo } = modalActual;
  modalActual = null;
  document.body.style.overflow = "";
  if (inmediato === true || sinAnimacion()) {
    overlay.remove();
  } else {
    // Se regresa hacia la carta de donde salió
    overlay.classList.add("saliendo");
    modal.style.overflow = "hidden";
    modal.animate(
      [{ transform: "none", opacity: 1 }, { opacity: 0, offset: 0.7 }, { transform: desdeOrigen(modal, origen), opacity: 0 }],
      { duration: 220, easing: "cubic-bezier(.4,0,.8,.4)", fill: "forwards" },
    );
    setTimeout(() => overlay.remove(), 230);
  }
  if (previo && previo.isConnected) previo.focus({ preventScroll: true });
}
document.addEventListener("keydown", (e) => {
  if (!modalActual) return;
  if (e.key === "Escape") { cerrarModal(); return; }
  if (e.key !== "Tab") return;
  const foco = $$("button, input, select, a[href]", modalActual.overlay).filter((x) => !x.disabled);
  if (!foco.length) return;
  const primero = foco[0], ultimo = foco[foco.length - 1];
  if (e.shiftKey && document.activeElement === primero) { e.preventDefault(); ultimo.focus(); }
  else if (!e.shiftKey && document.activeElement === ultimo) { e.preventDefault(); primero.focus(); }
});

/* ---------- Piezas de interfaz ---------- */
// Con clase "carta" la imagen es una carta: se le redondean las esquinas como a las reales
const media = (url, alt, tall = false, clase = "") =>
  `<div class="media${tall ? " tall" : ""}${clase ? " " + clase : ""}">` +
  (url
    ? `<img class="photo" src="${esc(url)}" alt="${esc(alt)}" loading="lazy">`
    : `<img class="ph" src="assets/logo-icon.png" alt="">`) +
  `</div>`;

// Si una imagen no carga, se muestra el ícono de la marca
document.addEventListener("error", (e) => {
  const img = e.target;
  if (img && img.tagName === "IMG" && img.classList.contains("photo")) {
    const ph = document.createElement("img");
    ph.className = "ph";
    ph.src = "assets/logo-icon.png";
    ph.alt = "";
    img.replaceWith(ph);
  }
}, true);

// Marca el elemento tocado mientras se pide la información; la ventana sale de él cuando está lista
async function conCarga(origen, tarea) {
  if (origen) origen.classList.add("cargando");
  try { return await tarea(); } finally { if (origen) origen.classList.remove("cargando"); }
}

const skeletonGrid = (n = 8, clase = "sq") =>
  `<div class="grid ${clase === "tl" ? "cards" : ""}" aria-hidden="true">${Array.from({ length: n }, () => `<div class="skel ${clase}"></div>`).join("")}</div>`;

const estadoVacio = (titulo, texto = "", extra = "") =>
  `<div class="empty"><strong>${esc(titulo)}</strong>${texto ? `<span>${esc(texto)}</span>` : ""}${extra}</div>`;
const estadoError = (msg) =>
  estadoVacio("No pudimos cargar esto", msg, `<button class="btn btn-ghost" type="button" data-retry>Reintentar</button>`);

/* Textos de disponibilidad: la venta libre cuenta piezas; la preventa cuenta lugares para apartar */
function stockTexto(n, preventa = false) {
  if (n <= 0) return preventa ? "Cupo agotado" : "Agotado";
  if (preventa) return n <= 3 ? `Últimos ${n} lugares` : `${n} lugares`;
  return n <= 3 ? `Últimas ${n}` : `${n} disponibles`;
}

/* Tarjeta de producto. modo: "libre" (precio y piezas de venta libre), "preventa" (precio y lugares
   de la preventa) o "auto" (venta libre si la tiene; si no, preventa). */
function productCard(p, modo = "auto", etiqueta = "") {
  if (modo === "auto") modo = p.en_venta_libre ? "libre" : "preventa";
  const pre = modo === "preventa";
  const precio = pre ? p.precio_preventa : p.precio;
  const stock = pre ? p.stock_preventa : p.stock;
  const badges = [];
  if (etiqueta) badges.push(`<span class="badge hot">${esc(etiqueta)}</span>`);
  if (pre) badges.push(`<span class="badge pre">Preventa</span>`);
  else if (p.en_preventa) badges.push(`<span class="badge pre">También en preventa</span>`);
  if (stock <= 0) badges.push(`<span class="badge out">${pre ? "Cupo agotado" : "Agotado"}</span>`);
  const sale = pre && p.fecha_lanzamiento ? `Sale el ${fechaCorta(p.fecha_lanzamiento)}` : "";
  const meta = [sale, stock > 0 ? stockTexto(stock, pre) : ""].filter(Boolean).map(esc).join(" · ");
  return `<button class="card" type="button" data-open-prod="${p.id}">
    ${media(p.imagen_url, p.nombre)}
    <span class="card-body">
      ${badges.length ? `<span class="badges">${badges.join("")}</span>` : ""}
      <span class="card-title">${esc(p.nombre)}</span>
      <span class="price">${money(precio)}</span>
      ${meta ? `<span class="meta">${meta}</span>` : ""}
    </span>
  </button>`;
}

const tile = (href, titulo, sub, img) =>
  `<a class="tile" href="${href}">${media(img, titulo)}<span class="tile-body"><span class="card-title">${esc(titulo)}</span>${sub ? `<span class="meta">${esc(sub)}</span>` : ""}</span></a>`;

const seccion = (titulo, href, contenido) =>
  `<section class="wrap section"><div class="section-head"><h2>${esc(titulo)}</h2>${href ? `<a class="more" href="${href}">Ver todo →</a>` : ""}</div>${contenido}</section>`;

const gridProductos = (lista, modo = "auto", etiqueta = "") =>
  `<div class="grid">${lista.map((p) => productCard(p, modo, etiqueta)).join("")}</div>`;

const comoFuncionaHTML = () => `
  <section class="wrap section" aria-labelledby="como-t">
    <h2 id="como-t" style="font-size:1.5rem;font-weight:800">Aparta en 3 pasos</h2>
    <ol class="steps">
      <li class="step"><span class="num">1</span><strong>Crea tu cuenta</strong><span>Solo necesitas tu correo.</span></li>
      <li class="step"><span class="num">2</span><strong>Aparta tu preventa</strong><span>Reserva tus piezas antes de que se agoten.</span></li>
      <li class="step"><span class="num">3</span><strong>Paga y recoge en tienda</strong><span>El pago se hace en la tienda al recogerla.</span></li>
    </ol>
  </section>`;

const tituloPagina = (t) => `${t} · The Warp Zone`;
const juegoActual = () => state.juegosPorId[state.juegoId];
const rutaJuego = (id, resto = "") => `#/juego/${id}${resto}`;

const migas = (...partes) =>
  `<nav class="crumbs" aria-label="Ruta">${partes
    .map((p, i) => (i === partes.length - 1
      ? `<span aria-current="page">${esc(p.texto)}</span>`
      : `<a href="${p.href}">${esc(p.texto)}</a><span>›</span>`))
    .join("")}</nav>`;

/* Eventos: tarjetas como el resto de la página, con el flyer arriba */
function eventosHTML(lista) {
  return `<div class="grid">${lista.map((e) => {
    eventosPorId.set(e.id, e);
    const f = diaHoraEvento(e.inicia);
    const tipo = TIPOS_EVENTO[e.tipo] || "Evento";
    const nombre = e.nombre || tipo;
    return `<button class="card" type="button" data-open-evento="${e.id}">
      ${media(e.imagen_url, nombre, true)}
      <span class="card-body">
        <span class="badges"><span class="badge pre">${esc(tipo)}</span></span>
        <span class="card-title">${esc(nombre)}</span>
        <span class="meta">${esc(f.cuando)}</span>
        ${precioEvento(e) ? `<span class="price">${esc(precioEvento(e))}</span>` : ""}
      </span>
    </button>`;
  }).join("")}</div>`;
}

/* ---------- Vistas ---------- */

/* Inicio: primero se elige el juego */
async function vistaJuegos() {
  document.title = "The Warp Zone · Cartas TCG, sellado y preventas";
  app.innerHTML = `
    <section class="wrap hero">
      <div>
        <p class="eyebrow">Cartas TCG · Sellado · Preventas</p>
        <h1>Tu próxima carta está en la Warp Zone.</h1>
        <p class="lead">Elige tu juego para ver sus cartas, productos y preventas. Aparta desde aquí y paga al recoger en tienda.</p>
      </div>
      <div class="hero-art" aria-hidden="true"><img src="assets/logo-icon.png" alt=""></div>
    </section>
    <section class="wrap section" aria-labelledby="juegos-t">
      <div class="section-head"><h2 id="juegos-t">Elige tu juego</h2></div>
      ${state.juegos.length
        ? `<div class="grid">${state.juegos.map((j) => tile(rutaJuego(j.id), j.nombre, "", j.imagen_url)).join("")}</div>`
        : estadoVacio("Estamos preparando el catálogo", "Pronto verás aquí los juegos disponibles.")}
    </section>
    <div id="merch"></div>
    ${comoFuncionaHTML()}`;
  api("/productos?solo_generales=true&solo_disponibles=true").then((m) => {
    if (m.length && location.hash.replace(/^#\/?$/, "") === "") {
      $("#merch").innerHTML = seccion("También en la tienda", "", gridProductos(m.slice(0, 8), "libre"));
    }
  }).catch(() => {});
}

/* Página base de un juego: lo que antes era el inicio, filtrado por ese juego */
async function vistaJuego(ctx, juegoId) {
  const j = juegoActual();
  document.title = tituloPagina(j.nombre);
  const id = Number(juegoId);
  app.innerHTML = `
    <section class="wrap hero">
      <div>
        <p class="eyebrow"><a href="#/">← Todos los juegos</a></p>
        <h1>${esc(j.nombre)}</h1>
        <p class="lead">Cartas sueltas, producto sellado y preventas de ${esc(j.nombre)}. Aparta desde aquí y paga al recoger en tienda.</p>
        <div class="actions">
          <a class="btn btn-ghost" href="${rutaJuego(id, "/cartas")}">Ver cartas sueltas</a>
          <a class="btn btn-ghost" href="${rutaJuego(id, "/preventas")}">Ver preventas</a>
          <a class="btn btn-ghost" href="${rutaJuego(id, "/eventos")}">Ver eventos</a>
        </div>
      </div>
      <div class="hero-art" aria-hidden="true"><img src="${esc(j.imagen_url || "assets/logo-icon.png")}" alt=""></div>
    </section>
    <div id="home"><div class="wrap section">${skeletonGrid(4)}</div></div>
    ${comoFuncionaHTML()}`;

  const [nov, top, pre, evs, merch] = await Promise.allSettled([
    api(`/destacados/novedades?limite=8&juego_id=${id}`),
    api(`/destacados/mas-vendidos?limite=4&juego_id=${id}`),
    api(`/preventas?juego_id=${id}`),
    api(`/eventos?limite=4&juego_id=${id}`),
    api("/productos?solo_generales=true&solo_disponibles=true"),
  ]);
  if (!ctx.vigente()) return;
  const ok = (r) => r.status === "fulfilled" && r.value.length;
  let html = "";
  if (ok(pre)) html += seccion("Preventas", rutaJuego(id, "/preventas"), gridProductos(pre.value.slice(0, 4), "preventa"));
  if (ok(evs)) html += seccion("Próximos eventos", rutaJuego(id, "/eventos"), eventosHTML(evs.value));
  if (ok(top)) html += seccion("Lo más vendido", rutaJuego(id, "/productos"), gridProductos(top.value.map((x) => x.producto), "auto", "Más vendido"));
  if (ok(nov)) html += seccion("Novedades", rutaJuego(id, "/productos"), gridProductos(nov.value.slice(0, 8)));
  if (ok(merch)) html += seccion("Más de la tienda", rutaJuego(id, "/productos"), gridProductos(merch.value.slice(0, 4), "libre"));
  if (!html) {
    const fallo = [nov, top, pre].every((r) => r.status === "rejected");
    html = `<div class="wrap">${fallo ? estadoError(nov.reason.message) : estadoVacio(`Todavía no hay productos de ${j.nombre}`, "Pronto verás aquí novedades y preventas. Mientras, revisa las cartas sueltas.")}</div>`;
  }
  $("#home").innerHTML = html;
}

const filtros = { juego: null, tipo: "", q: "", disp: false };

async function vistaProductos(ctx, juegoId) {
  const j = juegoActual();
  document.title = tituloPagina(`Productos de ${j.nombre}`);
  if (filtros.juego !== juegoId) Object.assign(filtros, { juego: juegoId, tipo: "", q: "", disp: false });
  const opcionesTipo = Object.entries(TIPOS).map(([k, v]) => `<option value="${k}"${k === filtros.tipo ? " selected" : ""}>${esc(v)}</option>`).join("");
  app.innerHTML = `
    <div class="wrap">
      ${migas({ href: "#/", texto: "Juegos" }, { href: rutaJuego(juegoId), texto: j.nombre }, { texto: "Productos" })}
      <h1 class="page-title" style="margin-top:8px">Productos de ${esc(j.nombre)}</h1>
      <p class="lead small">Producto sellado y accesorios disponibles en tienda.</p>
      <form class="filters" id="filtros" role="search" aria-label="Filtrar productos">
        <input type="search" name="q" placeholder="Buscar producto…" aria-label="Buscar producto" value="${esc(filtros.q)}">
        <select name="tipo" aria-label="Tipo de producto"><option value="">Todos los tipos</option>${opcionesTipo}</select>
        <label class="check"><input type="checkbox" name="disp"${filtros.disp ? " checked" : ""}> Solo disponibles</label>
      </form>
      <div id="lista" aria-live="polite"></div>
    </div>`;

  const form = $("#filtros");
  let timer, peticion = 0;
  const cargar = async () => {
    const mia = ++peticion;
    const lista = $("#lista");
    lista.innerHTML = skeletonGrid(8);
    const qs = new URLSearchParams({ juego_id: juegoId });
    if (filtros.q) qs.set("q", filtros.q);
    if (filtros.tipo) qs.set("tipo", filtros.tipo);
    if (filtros.disp) qs.set("solo_disponibles", "true");
    try {
      const datos = await api("/productos?" + qs);
      if (!ctx.vigente() || mia !== peticion) return;
      lista.innerHTML = datos.length
        ? gridProductos(datos, "libre")
        : estadoVacio("No encontramos productos", "Prueba con otra búsqueda o quita algún filtro.");
    } catch (e) {
      if (ctx.vigente() && mia === peticion) lista.innerHTML = estadoError(e.message);
    }
  };
  form.addEventListener("submit", (e) => e.preventDefault());
  form.addEventListener("input", () => {
    const fd = new FormData(form);
    filtros.q = String(fd.get("q") || "").trim();
    filtros.tipo = String(fd.get("tipo") || "");
    filtros.disp = !!fd.get("disp");
    clearTimeout(timer);
    timer = setTimeout(cargar, 250);
  });
  await cargar();
}

async function vistaPreventas(ctx, juegoId) {
  const j = juegoActual();
  document.title = tituloPagina(`Preventas de ${j.nombre}`);
  app.innerHTML = `<div class="wrap">
    ${migas({ href: "#/", texto: "Juegos" }, { href: rutaJuego(juegoId), texto: j.nombre }, { texto: "Preventas" })}
    <h1 class="page-title" style="margin-top:8px">Preventas de ${esc(j.nombre)}</h1>
    <p class="lead small">Aparta tu pieza ahora y págala cuando la recojas en tienda.</p>
    <div id="lista" style="margin-top:24px">${skeletonGrid(4)}</div></div>`;
  try {
    const datos = await api(`/preventas?juego_id=${juegoId}`);
    if (!ctx.vigente()) return;
    $("#lista").innerHTML = datos.length
      ? gridProductos(datos, "preventa")
      : estadoVacio("No hay preventas activas por ahora", "Vuelve pronto: anunciamos los próximos lanzamientos aquí.");
  } catch (e) {
    if (ctx.vigente()) $("#lista").innerHTML = estadoError(e.message);
    return;
  }
  if (ctx.vigente()) app.insertAdjacentHTML("beforeend", comoFuncionaHTML());
}

async function vistaEventos(ctx, juegoId) {
  const j = juegoActual();
  document.title = tituloPagina(`Eventos de ${j.nombre}`);
  app.innerHTML = `<div class="wrap">
    ${migas({ href: "#/", texto: "Juegos" }, { href: rutaJuego(juegoId), texto: j.nombre }, { texto: "Eventos" })}
    <h1 class="page-title" style="margin-top:8px">Eventos de ${esc(j.nombre)}</h1>
    <p class="lead small">Torneos, ligas y más en la tienda. Ven a jugar.</p>
    <div id="lista" style="margin-top:24px">${skeletonGrid(3)}</div></div>`;
  try {
    const datos = await api(`/eventos?juego_id=${juegoId}`);
    if (!ctx.vigente()) return;
    $("#lista").innerHTML = datos.length
      ? eventosHTML(datos)
      : estadoVacio("No hay eventos programados por ahora", "Vuelve pronto: aquí publicamos los próximos torneos y ligas.");
  } catch (e) {
    if (ctx.vigente()) $("#lista").innerHTML = estadoError(e.message);
  }
}

/* Cartas sueltas, paso 1: sets del juego */
async function vistaSets(ctx, juegoId) {
  const j = juegoActual();
  document.title = tituloPagina(`Cartas sueltas de ${j.nombre}`);
  app.innerHTML = `<div class="wrap">
    ${migas({ href: "#/", texto: "Juegos" }, { href: rutaJuego(juegoId), texto: j.nombre }, { texto: "Cartas sueltas" })}
    <h1 class="page-title" style="margin-top:8px">Cartas sueltas de ${esc(j.nombre)}</h1>
    <p class="lead small">Paso 1 de 2 · Elige un set o expansión.</p>
    <div id="lista" style="margin-top:24px">${skeletonGrid(6)}</div></div>`;
  try {
    const sets = await api(`/juegos/${juegoId}/expansiones`);
    if (!ctx.vigente()) return;
    $("#lista").innerHTML = sets.length
      ? `<div class="grid">${sets.map((s) => tile(rutaJuego(juegoId, `/cartas/${s.id}`), s.nombre, [s.codigo, s.fecha_lanzamiento ? fechaCorta(s.fecha_lanzamiento) : ""].filter(Boolean).join(" · "), s.imagen_url)).join("")}</div>`
      : estadoVacio("Aún no hay sets de este juego", "Vuelve pronto.");
  } catch (e) {
    if (ctx.vigente()) $("#lista").innerHTML = estadoError(e.message);
  }
}

/* La tarjeta muestra la carta "base"; sus artes se ven al abrirla */
const cartaCard = (c) => `<button class="card" type="button" data-open-carta="${c.id}">
    ${media(c.imagen_url, c.nombre, true, "carta")}
    <span class="card-body"><span class="card-title">${esc(c.nombre)}</span>${c.numero ? `<span class="meta">#${esc(c.numero)}</span>` : ""}</span>
  </button>`;

/* Cartas sueltas, paso 2: cartas del set */
async function vistaCartas(ctx, juegoId, setId) {
  const j = juegoActual();
  app.innerHTML = `<div class="wrap">
    ${migas({ href: "#/", texto: "Juegos" }, { href: rutaJuego(juegoId), texto: j.nombre }, { href: rutaJuego(juegoId, "/cartas"), texto: "Cartas sueltas" }, { texto: "Set" })}
    <h1 class="page-title" style="margin-top:8px" id="titulo-set">Cartas</h1>
    <p class="lead small">Paso 2 de 2 · Toca una carta para ver sus artes, condiciones y precios.</p>
    <form class="filters" id="filtros" role="search"><input type="search" name="q" placeholder="Buscar carta…" aria-label="Buscar carta"></form>
    <div id="lista" aria-live="polite">${skeletonGrid(10, "tl")}</div></div>`;
  document.title = tituloPagina("Cartas sueltas");

  api(`/juegos/${juegoId}/expansiones`).then((sets) => {
    const s = sets.find((x) => String(x.id) === String(setId));
    if (!s || !ctx.vigente()) return;
    $("[aria-current='page']", app).textContent = s.nombre;
    $("#titulo-set").textContent = s.nombre;
    document.title = tituloPagina(s.nombre);
  }).catch(() => {});

  let timer, peticion = 0;
  const cargar = async (q = "") => {
    const mia = ++peticion;
    try {
      const cartas = await api(`/expansiones/${setId}/cartas?` + new URLSearchParams(q ? { q } : {}));
      if (!ctx.vigente() || mia !== peticion) return;
      $("#lista").innerHTML = cartas.length
        ? `<div class="grid cards">${cartas.map(cartaCard).join("")}</div>`
        : estadoVacio(q ? "No encontramos esa carta" : "Aún no hay cartas disponibles en este set", q ? "Prueba con otro nombre." : "Vuelve pronto.");
    } catch (e) {
      if (ctx.vigente() && mia === peticion) $("#lista").innerHTML = estadoError(e.message);
    }
  };
  const form = $("#filtros");
  form.addEventListener("submit", (e) => e.preventDefault());
  form.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => cargar(String(new FormData(form).get("q") || "").trim()), 250);
  });
  await cargar();
}

async function vistaApartados(ctx) {
  document.title = tituloPagina("Mis apartados");
  const verPreventas = state.juegoId ? rutaJuego(state.juegoId, "/preventas") : "#/";
  if (!state.usuario) {
    app.innerHTML = `<div class="wrap">${estadoVacio("Inicia sesión para ver tus apartados", "Aquí aparecen tus preventas reservadas.", `<button class="btn" type="button" data-auth="login">Entrar</button>`)}</div>`;
    return;
  }
  app.innerHTML = `<div class="wrap"><h1 class="page-title">Mis apartados</h1><p class="lead small">Los apartados pendientes se pagan y recogen en tienda.</p><div id="lista" style="margin-top:20px"><div class="skel" style="height:64px"></div></div></div>`;
  try {
    const lista = await api("/apartados/mios");
    if (!ctx.vigente()) return;
    $("#lista").innerHTML = lista.length
      ? `<ul class="list">${lista.map((a) => `
          <li class="row">
            <div><strong>${esc(a.producto_nombre)}</strong><span class="meta">${a.cantidad} ${a.cantidad === 1 ? "pieza" : "piezas"} × ${money(a.producto_precio)} = ${money(a.cantidad * a.producto_precio)} · ${esc(fechaHora(a.creado_en))}</span></div>
            <span class="badge ${esc(a.estado)}">${esc(ESTADOS[a.estado] || a.estado)}</span>
            ${a.estado === "pendiente" ? `<button class="btn btn-ghost btn-sm" type="button" data-cancelar="${a.id}">Cancelar</button>` : "<span></span>"}
          </li>`).join("")}</ul>`
      : estadoVacio("Todavía no tienes apartados", "Cuando apartes una preventa, la verás aquí.", `<a class="btn" href="${verPreventas}">${state.juegoId ? "Ver preventas" : "Elegir un juego"}</a>`);
  } catch (e) {
    if (ctx.vigente()) $("#lista").innerHTML = estadoError(e.message);
  }
}

function vistaNoEncontrada() {
  document.title = tituloPagina("No encontrado");
  app.innerHTML = `<div class="wrap">${estadoVacio("Esta página no existe", "", `<a class="btn" href="#/">Ir al inicio</a>`)}</div>`;
}

/* ---------- Producto: ventana de detalle y apartado ---------- */
function productoHTML(p) {
  const juego = state.juegosPorId[p.juego_id];
  const maxPre = Math.max(1, Math.min(p.stock_preventa, p.limite_por_cliente || p.stock_preventa));
  const hayPre = p.en_preventa && p.stock_preventa > 0;

  // Venta libre: se compra directo en la tienda
  const libre = p.en_venta_libre ? `
    <section class="modo" aria-label="Venta libre">
      <h3>Venta libre <span class="badge">En tienda</span></h3>
      <p class="price big">${money(p.precio)}</p>
      <p class="meta">${esc(stockTexto(p.stock))}</p>
      ${p.stock > 0 ? `<p class="note" style="margin:0">Pásate a la tienda para llevártelo.</p>` : ""}
    </section>` : "";

  // Preventa: se aparta desde la página y se paga al recoger
  const preventa = p.en_preventa ? `
    <section class="modo" aria-label="Preventa">
      <h3>Preventa <span class="badge pre">Aparta ahora</span></h3>
      <p class="price big">${money(p.precio_preventa)}</p>
      <ul class="facts">
        ${p.fecha_lanzamiento ? `<li>Lanzamiento: <strong>${esc(fechaCorta(p.fecha_lanzamiento))}</strong></li>` : ""}
        <li>Lugares: <strong>${esc(stockTexto(p.stock_preventa, true))}</strong></li>
        ${p.limite_por_cliente ? `<li>Límite por cliente: <strong>${p.limite_por_cliente}</strong></li>` : ""}
      </ul>
      ${hayPre ? `<div class="buy">
          <div class="qty" role="group" aria-label="Cantidad">
            <button type="button" data-qty="-1" aria-label="Una menos" disabled>−</button>
            <output id="qty" aria-live="polite">1</output>
            <button type="button" data-qty="1" aria-label="Una más"${maxPre <= 1 ? " disabled" : ""}>+</button>
          </div>
          <button class="btn" type="button" id="apartar">${state.usuario ? "Apartar" : "Inicia sesión para apartar"}</button>
        </div>
        <p class="note" style="margin:0">Reserva tu pieza y paga en tienda al recogerla.</p>` : ""}
    </section>` : "";

  return `<div class="split">
    ${media(p.imagen_url, p.nombre)}
    <div class="detail">
      <h2 id="modal-title">${esc(p.nombre)}</h2>
      <p class="meta">${[juego && juego.nombre, TIPOS[p.tipo]].filter(Boolean).map(esc).join(" · ")}</p>
      ${p.descripcion ? `<p class="desc">${esc(p.descripcion)}</p>` : ""}
      ${libre}${preventa}
    </div>
  </div>`;
}

async function abrirProducto(id, origen = null) {
  let p;
  try {
    p = await conCarga(origen, () => api(`/productos/${id}`));
  } catch (e) {
    abrirModal(`<div class="pad"><h2 id="modal-title">No pudimos abrir el producto</h2><p class="note">${esc(e.message)}</p></div>`, { origen });
    return;
  }
  const cont = abrirModal(productoHTML(p), { origen });
  const max = Math.max(1, Math.min(p.stock_preventa, p.limite_por_cliente || p.stock_preventa));
  let cantidad = 1;
  const out = $("#qty", cont);
  cont.addEventListener("click", async (e) => {
    const q = e.target.closest("[data-qty]");
    if (q) {
      cantidad = Math.min(max, Math.max(1, cantidad + Number(q.dataset.qty)));
      out.textContent = cantidad;
      $('[data-qty="-1"]', cont).disabled = cantidad <= 1;
      $('[data-qty="1"]', cont).disabled = cantidad >= max;
      return;
    }
    if (!e.target.closest("#apartar")) return;
    if (!state.usuario) { abrirAuth("login", () => abrirProducto(id), e.target.closest("#apartar")); return; }
    const btn = $("#apartar", cont);
    btn.disabled = true;
    try {
      await api("/apartados", { method: "POST", body: { producto_id: id, cantidad } });
      cerrarModal();
      toast(`¡Listo! Apartaste ${cantidad} × ${p.nombre}. Paga y recógelo en tienda.`);
      navegar();
    } catch (err) {
      btn.disabled = false;
      toast(err.message, "error");
    }
  });
}

/* ---------- Carta: carta base → artes → condición y precio ---------- */
const ARTE_SIN_FOTO = "assets/logo-icon.png";

// Paso A: los artes disponibles de la carta
function cartaArtesHTML(c) {
  const tiles = c.versiones.map((v) => {
    const disponibles = v.existencias.reduce((n, e) => n + e.cantidad, 0);
    const desde = Math.min(...v.existencias.map((e) => e.precio));
    return `<button class="card" type="button" data-arte="${v.id}">
      ${media(v.imagen_url || c.imagen_url, `${c.nombre} — ${v.arte}`, true, "carta")}
      <span class="card-body">
        <span class="card-title">${esc(v.arte)}</span>
        <span class="price">Desde ${money(desde)}</span>
        <span class="meta">${disponibles} ${disponibles === 1 ? "disponible" : "disponibles"}</span>
      </span>
    </button>`;
  }).join("");
  return `<div class="pad">
    <h2 id="modal-title" style="padding-right:44px">${esc(c.nombre)}</h2>
    <p class="meta" style="margin:6px 0 18px">${c.numero ? `#${esc(c.numero)} · ` : ""}Elige el arte que te interesa</p>
    <div class="grid cards">${tiles}</div>
  </div>`;
}

// Paso B: condiciones, piezas y precios de un arte
function cartaDetalleHTML(c, v, conVolver) {
  const filas = v.existencias.map((e) => `<tr><td>${esc(CONDICIONES[e.condicion] || e.condicion)}</td><td>${e.cantidad}</td><td class="num-col">${money(e.precio)}</td></tr>`).join("");
  const alt = `${c.nombre} — ${v.arte}`;
  // Visor 3D: la carta se gira arrastrándola con el mouse (o el dedo).
  // Con reverso cargado da vueltas completas; sin reverso solo se inclina un poco.
  const conReverso = !!v.imagen_trasera_url;
  const arte = `<div class="flip">
      <div class="flip-escena" data-flip data-limitado="${conReverso ? "0" : "1"}" role="group" tabindex="0"
           aria-label="Visor 3D de la carta: arrastra para girarla, o usa las flechas del teclado">
        <div class="flip-inner">
          <div class="flip-cara">${media(v.imagen_url || c.imagen_url, alt + " (frente)", true, "carta")}</div>
          ${conReverso ? `<div class="flip-cara trasera">${media(v.imagen_trasera_url, alt + " (reverso)", true, "carta")}</div>` : ""}
        </div>
      </div>
      <p class="meta flip-pista">${conReverso ? "Arrastra la carta para girarla" : "Arrastra la carta para inclinarla"}</p>
      ${conReverso ? `<button class="btn btn-ghost btn-sm" type="button" data-voltear>↻ Ver reverso</button>` : ""}
    </div>`;
  return `<div class="split tall">
    ${arte}
    <div class="detail">
      ${conVolver ? `<div><button class="btn btn-ghost btn-sm" type="button" data-volver>← Ver otros artes</button></div>` : ""}
      <h2 id="modal-title">${esc(c.nombre)}</h2>
      <p class="meta">${c.numero ? `#${esc(c.numero)} · ` : ""}Arte: ${esc(v.arte)}</p>
      <table class="cond">
        <caption class="sr">Condiciones y precios disponibles</caption>
        <thead><tr><th scope="col">Condición</th><th scope="col">Disponibles</th><th scope="col" class="num-col">Precio</th></tr></thead>
        <tbody>${filas}</tbody>
      </table>
      <p class="note">Las cartas sueltas se compran directamente en tienda. Pregunta por ella con su nombre, el arte y la condición que quieres.</p>
    </div>
  </div>`;
}

/* ---------- Visor 3D de la carta ---------- */
function activarVisor(raiz) {
  const escena = $(".flip-escena", raiz);
  if (!escena) return;
  const interior = $(".flip-inner", escena);
  const boton = $("[data-voltear]", raiz);
  const limitado = escena.dataset.limitado === "1"; // sin reverso: solo se inclina
  const LIMITE = 38;
  const sinMovimiento = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let ang = 0, vel = 0, ultimoX = 0, inicioX = 0, arrastrando = false, movio = false, raf = 0;

  const pintar = () => {
    interior.style.setProperty("--giro", `${ang}deg`);
    escena.style.setProperty("--brillo", `${Math.sin((ang * Math.PI) / 180) * 55}%`);
    if (boton) boton.textContent = Math.cos((ang * Math.PI) / 180) < 0 ? "↻ Ver frente" : "↻ Ver reverso";
  };
  const parar = () => cancelAnimationFrame(raf);
  const irA = (meta) => {
    parar();
    if (sinMovimiento) { ang = meta; pintar(); return; }
    const ini = ang, t0 = performance.now(), dur = 650;
    const paso = (t) => {
      const k = Math.min(1, (t - t0) / dur);
      ang = ini + (meta - ini) * (1 - Math.pow(1 - k, 3));
      pintar();
      if (k < 1) raf = requestAnimationFrame(paso);
    };
    raf = requestAnimationFrame(paso);
  };
  const inercia = () => {
    parar();
    const paso = () => {
      vel *= 0.95;
      ang += vel;
      pintar();
      if (Math.abs(vel) > 0.08) raf = requestAnimationFrame(paso);
    };
    raf = requestAnimationFrame(paso);
  };
  const voltear = () => irA(Math.round(ang / 180) * 180 + 180);

  escena.addEventListener("pointerdown", (e) => {
    arrastrando = true; movio = false; vel = 0;
    inicioX = ultimoX = e.clientX;
    parar();
    escena.setPointerCapture(e.pointerId);
    escena.classList.add("arrastrando");
  });
  escena.addEventListener("pointermove", (e) => {
    if (!arrastrando) return;
    const dx = e.clientX - ultimoX;
    ultimoX = e.clientX;
    if (Math.abs(e.clientX - inicioX) > 4) movio = true;
    vel = dx * 0.7;
    ang += vel;
    if (limitado) ang = Math.max(-LIMITE, Math.min(LIMITE, ang));
    pintar();
  });
  const soltar = () => {
    if (!arrastrando) return;
    arrastrando = false;
    escena.classList.remove("arrastrando");
    if (limitado) irA(0);            // sin reverso: vuelve de frente
    else if (!movio) voltear();      // un toque sin arrastrar: la voltea
    else inercia();                  // si no, sigue girando un poco y se detiene
  };
  escena.addEventListener("pointerup", soltar);
  escena.addEventListener("pointercancel", soltar);
  escena.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") { e.preventDefault(); irA(ang - 45); }
    else if (e.key === "ArrowRight") { e.preventDefault(); irA(ang + 45); }
    else if ((e.key === "Enter" || e.key === " ") && !limitado) { e.preventDefault(); voltear(); }
  });
  if (boton) boton.addEventListener("click", voltear);
  pintar();
}

async function abrirCarta(id, origen = null) {
  let c;
  try {
    c = await conCarga(origen, () => api(`/cartas/${id}`));
  } catch (e) {
    abrirModal(`<div class="pad"><h2 id="modal-title">No pudimos abrir la carta</h2><p class="note">${esc(e.message)}</p></div>`, { origen });
    return;
  }
  if (!c.versiones.length) {
    abrirModal(`<div class="pad"><h2 id="modal-title">${esc(c.nombre)}</h2><p class="note">Esta carta se agotó. Vuelve pronto.</p></div>`, { origen });
    return;
  }
  // Un solo arte: directo a condiciones. Varios: primero se elige el arte.
  const cont = abrirModal(c.versiones.length === 1 ? cartaDetalleHTML(c, c.versiones[0], false) : cartaArtesHTML(c), { origen });
  activarVisor(cont);
  const mostrarArtes = () => { cont.innerHTML = cartaArtesHTML(c); const t = $("[data-arte]", cont); if (t) t.focus({ preventScroll: true }); };
  cont.addEventListener("click", (e) => {
    const arte = e.target.closest("[data-arte]");
    if (arte) {
      const v = c.versiones.find((x) => x.id === Number(arte.dataset.arte));
      cont.innerHTML = cartaDetalleHTML(c, v, true);
      activarVisor(cont);
      $("[data-volver]", cont).focus({ preventScroll: true });
    } else if (e.target.closest("[data-volver]")) {
      mostrarArtes();
    }
  });
}

/* ---------- Evento: ficha con el flyer grande ---------- */
const eventosPorId = new Map();
const precioEvento = (e) => (e.precio == null ? "" : e.precio === 0 ? "Entrada gratis" : money(e.precio));

function abrirEvento(id, origen = null) {
  const e = eventosPorId.get(id);
  if (!e) return;
  const f = diaHoraEvento(e.inicia);
  const tipo = TIPOS_EVENTO[e.tipo] || "Evento";
  const nombre = e.nombre || tipo;
  const juego = state.juegosPorId[e.juego_id];
  abrirModal(`<div class="split tall">
    ${media(e.imagen_url, nombre, true)}
    <div class="detail">
      <h2 id="modal-title">${esc(nombre)}</h2>
      <p class="meta">${[juego && juego.nombre, tipo].filter(Boolean).map(esc).join(" · ")}</p>
      <section class="modo" aria-label="Fecha y hora">
        <h3>Cuándo</h3>
        <p class="price big">${esc(f.cuando)}</p>
        ${precioEvento(e) ? `<p class="meta">Costo de entrada: <strong>${esc(precioEvento(e).replace("Entrada ", ""))}</strong></p>` : ""}
      </section>
      ${e.descripcion ? `<p class="desc">${esc(e.descripcion)}</p>` : ""}
      <p class="note">Los eventos se pagan y se juegan en la tienda.</p>
    </div>
  </div>`, { origen });
}

/* ---------- Cuenta: entrar / registrarse ---------- */
function abrirAuth(modo = "login", despues = null, origen = null) {
  const reg = modo === "registro";
  const cont = abrirModal(`
    <div class="pad">
      <h2 id="modal-title" class="sr">${reg ? "Crear cuenta" : "Entrar"}</h2>
      <div class="tabs" role="tablist">
        <button class="tab" type="button" role="tab" data-tab="login" aria-selected="${!reg}">Entrar</button>
        <button class="tab" type="button" role="tab" data-tab="registro" aria-selected="${reg}">Crear cuenta</button>
      </div>
      <form id="auth-form" novalidate>
        ${reg ? `<div class="field"><label for="a-nombre">Nombre</label><input id="a-nombre" name="nombre" type="text" autocomplete="name" required minlength="2"></div>` : ""}
        <div class="field"><label for="a-email">Correo</label><input id="a-email" name="email" type="email" autocomplete="email" required></div>
        ${reg ? `<div class="field"><label for="a-tel">Teléfono <small>(opcional)</small></label><input id="a-tel" name="telefono" type="tel" autocomplete="tel"></div>` : ""}
        <div class="field"><label for="a-pass">Contraseña</label><input id="a-pass" name="password" type="password" autocomplete="${reg ? "new-password" : "current-password"}" required minlength="8">${reg ? `<small>Mínimo 8 caracteres.</small>` : ""}</div>
        <p class="err" id="auth-err" role="alert"></p>
        <button class="btn btn-block" type="submit">${reg ? "Crear cuenta" : "Entrar"}</button>
      </form>
    </div>`, { size: "sm", origen });

  cont.addEventListener("click", (e) => {
    const tab = e.target.closest("[data-tab]");
    if (tab && tab.dataset.tab !== modo) abrirAuth(tab.dataset.tab, despues, origen);
  });
  const form = $("#auth-form", cont);
  $("input", form).focus();
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = $("#auth-err", cont);
    const btn = $("button[type=submit]", form);
    const fd = new FormData(form);
    const email = String(fd.get("email") || "").trim();
    const password = String(fd.get("password") || "");
    if (!email || !password) { err.textContent = "Escribe tu correo y contraseña."; return; }
    err.textContent = "";
    btn.disabled = true;
    try {
      const body = reg
        ? { nombre: String(fd.get("nombre") || "").trim(), email, telefono: String(fd.get("telefono") || "").trim() || null, password }
        : { email, password };
      const res = await api(reg ? "/auth/registro" : "/auth/login", { method: "POST", body });
      guardarSesion(res);
      cerrarModal();
      toast(`¡Bienvenido, ${res.usuario.nombre.split(" ")[0]}!`);
      if (despues) despues();
      else if (location.hash.startsWith("#/apartados")) navegar();
    } catch (ex) {
      err.textContent = ex.message;
      btn.disabled = false;
    }
  });
}

/* ---------- Enrutador ---------- */
// [patrón, vista, clave del menú, ¿la ruta trae el id de un juego?]
const rutas = [
  [/^#\/?$/, vistaJuegos, "juegos", false],
  [/^#\/juego\/(\d+)$/, vistaJuego, "inicio", true],
  [/^#\/juego\/(\d+)\/productos$/, vistaProductos, "productos", true],
  [/^#\/juego\/(\d+)\/preventas$/, vistaPreventas, "preventas", true],
  [/^#\/juego\/(\d+)\/eventos$/, vistaEventos, "eventos", true],
  [/^#\/juego\/(\d+)\/cartas$/, vistaSets, "cartas", true],
  [/^#\/juego\/(\d+)\/cartas\/(\d+)$/, vistaCartas, "cartas", true],
  [/^#\/apartados$/, vistaApartados, "", false],
];
let navId = 0;

// El menú de arriba cambia según el juego elegido
function renderMenu(clave) {
  const j = juegoActual();
  const enlaces = [`<a href="#/" data-nav="juegos">Juegos</a>`];
  if (j) {
    enlaces.push(
      `<a href="${rutaJuego(j.id)}" data-nav="inicio">${esc(j.nombre)}</a>`,
      `<a href="${rutaJuego(j.id, "/productos")}" data-nav="productos">Productos</a>`,
      `<a href="${rutaJuego(j.id, "/cartas")}" data-nav="cartas">Cartas sueltas</a>`,
      `<a href="${rutaJuego(j.id, "/preventas")}" data-nav="preventas">Preventas</a>`,
      `<a href="${rutaJuego(j.id, "/eventos")}" data-nav="eventos">Eventos</a>`,
    );
  }
  aplicarFondo();
  $("#nav").innerHTML = enlaces.join("");
  $$("#nav a").forEach((a) => {
    if (a.dataset.nav === clave) a.setAttribute("aria-current", "page");
  });
}

async function navegar() {
  const id = ++navId;
  const ctx = { vigente: () => id === navId };
  const hash = location.hash || "#/";
  cerrarModal();
  for (const [re, vista, clave, conJuego] of rutas) {
    const m = hash.match(re);
    if (!m) continue;
    if (conJuego) {
      state.juegoId = Number(m[1]);
      if (!juegoActual()) { state.juegoId = null; renderMenu(""); vistaNoEncontrada(); return; }
    } else if (clave === "juegos") {
      state.juegoId = null;
    }
    renderMenu(clave);
    try {
      await vista(ctx, ...m.slice(1));
    } catch (e) {
      if (ctx.vigente()) app.innerHTML = `<div class="wrap">${estadoError(e.message)}</div>`;
    }
    return;
  }
  renderMenu("");
  vistaNoEncontrada();
}

window.addEventListener("hashchange", () => {
  navegar();
  window.scrollTo(0, 0);
  app.focus({ preventScroll: true });
});

/* ---------- Tema nocturno / claro ---------- */
function aplicarTema(tema, guardar = true) {
  const claro = tema === "claro";
  document.documentElement.dataset.theme = claro ? "claro" : "nocturno";
  const btn = $("#tema-btn");
  if (btn) {
    // El botón muestra a qué tema se cambia al pulsarlo
    btn.innerHTML = claro ? `<span aria-hidden="true">☾</span><span class="tema-txt">Nocturno</span>` : `<span aria-hidden="true">☀</span><span class="tema-txt">Claro</span>`;
    btn.setAttribute("aria-label", claro ? "Cambiar a tema nocturno" : "Cambiar a tema claro");
  }
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", claro ? "#f4f3f8" : "#0d0d0e");
  if (guardar) store.set("warp_tema", claro ? "claro" : "nocturno");
}
aplicarTema(document.documentElement.dataset.theme, false);
$("#tema-btn").addEventListener("click", () => {
  aplicarTema(document.documentElement.dataset.theme === "claro" ? "nocturno" : "claro");
});

/* ---------- Fondo de la página (general o del juego elegido) ---------- */
const FONDO_BASE = "assets/fondo.jpg";
function aplicarFondo() {
  const caja = $("#fondo");
  if (!caja) return;
  const j = juegoActual();
  const url = (j && j.fondo_url) || FONDO_BASE;
  if (caja.dataset.url === url) return;
  caja.dataset.url = url;
  // Se precarga la imagen y luego se funde con la anterior para que no haya saltos
  const img = new Image();
  img.onload = () => {
    if (caja.dataset.url !== url) return;
    const capa = document.createElement("div");
    capa.className = "fondo-capa";
    capa.style.backgroundImage = `url("${url.replace(/"/g, "%22")}")`;
    caja.appendChild(capa);
    requestAnimationFrame(() => requestAnimationFrame(() => capa.classList.add("visible")));
    setTimeout(() => { while (caja.children.length > 1) caja.removeChild(caja.firstChild); }, 800);
  };
  img.src = url;
}

/* ---------- Eventos globales ---------- */
document.addEventListener("click", async (e) => {
  const t = e.target.closest("[data-open-prod],[data-open-carta],[data-open-evento],[data-auth],[data-logout],[data-retry],[data-cancelar],[data-close]");
  if (t) {
    if (t.matches("[data-open-prod]")) abrirProducto(Number(t.dataset.openProd), t);
    else if (t.matches("[data-open-carta]")) abrirCarta(Number(t.dataset.openCarta), t);
    else if (t.matches("[data-open-evento]")) abrirEvento(Number(t.dataset.openEvento), t);
    else if (t.matches("[data-auth]")) abrirAuth(t.dataset.auth, null, t);
    else if (t.matches("[data-logout]")) { logout(); toast("Sesión cerrada."); }
    else if (t.matches("[data-retry]")) navegar();
    else if (t.matches("[data-close]")) cerrarModal();
    else if (t.matches("[data-cancelar]")) {
      if (!confirm("¿Cancelar este apartado? La pieza volverá a estar disponible.")) return;
      try {
        await api(`/apartados/${t.dataset.cancelar}/cancelar`, { method: "POST" });
        toast("Apartado cancelado.");
        navegar();
      } catch (err) {
        toast(err.message, "error");
      }
    }
  }
  if (e.target.closest("#nav a")) toggleMenu(false);
});

function toggleMenu(abrir) {
  const nav = $("#nav"), btn = $("#menu-btn");
  const open = typeof abrir === "boolean" ? abrir : !nav.classList.contains("open");
  nav.classList.toggle("open", open);
  btn.setAttribute("aria-expanded", String(open));
}
$("#menu-btn").addEventListener("click", () => toggleMenu());

/* ---------- Arranque ---------- */
async function cargarJuegos() {
  try {
    state.juegos = await api("/juegos");
    state.juegosPorId = Object.fromEntries(state.juegos.map((j) => [j.id, j]));
  } catch {
    state.juegos = [];
  }
}

(async function init() {
  renderCuenta();
  await Promise.all([cargarSesion(), cargarJuegos()]);
  navegar();
})();
