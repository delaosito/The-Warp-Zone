"use strict";

/* Monito — asistente de la tienda (esquina inferior derecha).
   Contesta con los datos reales de la tienda: lo más vendido, lo más nuevo, preventas y búsqueda
   de productos. No usa IA externa: entiende palabras clave y consulta la misma API que la página.
   Usa las utilidades de app.js (api, esc, money, state, rutaJuego), que se carga antes. */

(function () {
  const AVATAR = "assets/monito.png";
  const sinAcentos = (t) => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

  const root = document.createElement("div");
  root.id = "monito";
  root.innerHTML = `
    <section class="mo-panel" id="mo-panel" role="dialog" aria-label="Monito, asistente de la tienda" hidden>
      <header class="mo-head">
        <img src="${AVATAR}" alt="">
        <div><strong>Monito</strong><span>Asistente de The Warp Zone</span></div>
        <button class="mo-x" type="button" aria-label="Cerrar asistente" data-mo-cerrar>×</button>
      </header>
      <div class="mo-log" id="mo-log" aria-live="polite"></div>
      <div class="mo-chips" id="mo-chips"></div>
      <form class="mo-form" id="mo-form" autocomplete="off">
        <input id="mo-input" type="text" placeholder="Escribe aquí… ej. “Charizard”" aria-label="Escribe tu pregunta" maxlength="80">
        <button class="btn btn-sm" type="submit">Enviar</button>
      </form>
    </section>
    <p class="mo-burbuja" id="mo-burbuja" hidden>¿Buscas algo? ¡Pregúntame!</p>
    <button class="mo-boton" id="mo-boton" type="button" aria-label="Abrir asistente Monito" aria-expanded="false" aria-controls="mo-panel">
      <img src="${AVATAR}" alt="">
    </button>`;
  document.body.append(root);

  const $m = (s) => root.querySelector(s);
  const panel = $m("#mo-panel"), log = $m("#mo-log"), input = $m("#mo-input");
  let saludado = false, ocupado = false;

  const SUGERENCIAS = [
    ["Lo más vendido", "vendido"],
    ["Lo más nuevo", "nuevo"],
    ["Preventas", "preventas"],
    ["Eventos", "eventos"],
    ["¿Cómo aparto?", "apartar"],
  ];
  $m("#mo-chips").innerHTML = SUGERENCIAS.map(([t, q]) => `<button type="button" data-q="${q}">${t}</button>`).join("");

  function burbuja(html, quien = "bot") {
    const d = document.createElement("div");
    d.className = "mo-msg " + quien;
    d.innerHTML = html;
    log.append(d);
    log.scrollTop = log.scrollHeight;
    return d;
  }
  const texto = (t) => `<p>${esc(t)}</p>`;

  function filas(lista, modo = "auto") {
    return `<ul class="mo-lista">${lista.map((p) => {
      const pre = modo === "preventa" || (modo === "auto" && !p.en_venta_libre);
      const precio = pre ? p.precio_preventa : p.precio;
      return `<li><button type="button" data-open-prod="${p.id}">
        <span class="mo-foto">${p.imagen_url ? `<img src="${esc(p.imagen_url)}" alt="" loading="lazy">` : `<img src="assets/logo-icon.png" alt="" class="ph">`}</span>
        <span class="mo-txt"><b>${esc(p.nombre)}</b><small>${pre ? "Preventa · " : ""}${money(precio)}</small></span>
      </button></li>`;
    }).join("")}</ul>`;
  }

  const juego = () => (state.juegoId ? state.juegosPorId[state.juegoId] : null);
  const qsJuego = () => (state.juegoId ? `juego_id=${state.juegoId}` : "");
  const enJuego = () => (juego() ? ` de ${juego().nombre}` : "");

  const respuestas = {
    async vendido() {
      const r = await api(`/destacados/mas-vendidos?limite=4&${qsJuego()}`);
      if (!r.length) return texto("Todavía no tengo ventas suficientes para decirte qué es lo más vendido.");
      return texto(`Esto es lo más vendido${enJuego()} últimamente:`) + filas(r.map((x) => x.producto));
    },
    async nuevo() {
      const r = await api(`/destacados/novedades?limite=4&${qsJuego()}`);
      if (!r.length) return texto("Aún no hay novedades registradas.");
      return texto(`Lo más nuevo${enJuego()}:`) + filas(r);
    },
    async preventas() {
      const r = await api(`/preventas?${qsJuego()}`);
      if (!r.length) return texto(`No hay preventas activas${enJuego()} por ahora. ¡Vuelve pronto!`);
      return texto(`Preventas${enJuego()} que puedes apartar:`) + filas(r.slice(0, 4), "preventa");
    },
    async eventos() {
      const r = await api(`/eventos?limite=4&${qsJuego()}`);
      if (!r.length) return texto(`No hay eventos programados${enJuego()} por ahora. ¡Vuelve pronto!`);
      const lineas = r.map((e) => {
        const f = diaHoraEvento(e.inicia);
        const nombre = e.nombre || TIPOS_EVENTO[e.tipo] || "Evento";
        const j = state.juegosPorId[e.juego_id];
        return `<li><span class="mo-txt"><b>${esc(nombre)}${!juego() && j ? ` · ${esc(j.nombre)}` : ""}</b><small>${esc(f.cuando)}</small></span></li>`;
      }).join("");
      return texto(`Próximos eventos${enJuego()}:`) + `<ul class="mo-lista mo-ev">${lineas}</ul>` +
        `<p><a href="${juego() ? rutaJuego(juego().id, "/eventos") : "#/"}">${juego() ? "Ver todos los eventos" : "Elegir un juego"}</a></p>`;
    },
    apartar() {
      return texto("Es fácil: 1) crea tu cuenta, 2) abre una preventa y toca «Apartar», 3) paga y recoge en la tienda. El precio que viste queda guardado.") +
        `<p><a href="${juego() ? rutaJuego(juego().id, "/preventas") : "#/"}">Ver preventas</a></p>`;
    },
    cartas() {
      return texto("Las cartas sueltas están por juego y set: elige tu juego, luego el set, y al tocar una carta verás sus artes, condiciones y precios.") +
        `<p><a href="${juego() ? rutaJuego(juego().id, "/cartas") : "#/"}">${juego() ? "Ir a cartas sueltas" : "Elegir un juego"}</a></p>`;
    },
    async buscar(q) {
      const r = await api(`/productos?q=${encodeURIComponent(q)}&${qsJuego()}`);
      const p = await api(`/preventas?${qsJuego()}`).catch(() => []);
      const n = sinAcentos(q);
      const pre = p.filter((x) => sinAcentos(x.nombre).includes(n) && !r.some((y) => y.id === x.id));
      const todo = [...r, ...pre].slice(0, 5);
      if (!todo.length) {
        return texto(`No encontré productos con “${q}”${enJuego()}. Si buscas una carta suelta, entra a «Cartas sueltas» del juego y usa el buscador del set.`) +
          `<p><a href="${juego() ? rutaJuego(juego().id, "/cartas") : "#/"}">${juego() ? "Ir a cartas sueltas" : "Elegir un juego"}</a></p>`;
      }
      return texto(`Encontré esto para “${q}”:`) + filas(todo);
    },
  };

  function intencion(t) {
    const n = sinAcentos(t);
    if (/(m[aá]s )?vendid|popular|top|lo mejor|mas se vende|se esta vendiendo/.test(n)) return ["vendido"];
    if (/nuev|novedad|reciente|llego|llegaron|ultimo/.test(n)) return ["nuevo"];
    if (/evento|torneo|liga|draft|prerelease|cuando juegan|jugar/.test(n)) return ["eventos"];
    if (/apart|reserv|como (compro|pago)|pagar/.test(n)) return ["apartar"];
    if (/preventa|pre-venta/.test(n)) return ["preventas"];
    if (/^(hola|buenas|hey|que tal)/.test(n)) return ["hola"];
    if (/^(carta|cartas|cartas sueltas|singles?)$/.test(n)) return ["cartas"];
    if (/gracias/.test(n)) return ["gracias"];
    return ["buscar", t];
  }

  async function preguntar(t) {
    t = t.trim();
    if (!t || ocupado) return;
    burbuja(texto(t), "yo");
    ocupado = true;
    const espera = burbuja(`<p class="mo-esp">Escribiendo…</p>`);
    try {
      const [clave, q] = intencion(t);
      let html;
      if (clave === "hola") html = texto("¡Hola! Pregúntame por lo más vendido, lo más nuevo, las preventas, o escribe el nombre de lo que buscas.");
      else if (clave === "gracias") html = texto("¡Con gusto! Aquí estoy si necesitas algo más.");
      else html = await respuestas[clave](q);
      espera.innerHTML = html;
    } catch (e) {
      espera.innerHTML = texto("Uy, no pude consultar la tienda ahora mismo. Inténtalo en un momento.");
    }
    ocupado = false;
    log.scrollTop = log.scrollHeight;
  }

  function abrir(abierto) {
    panel.hidden = !abierto;
    $m("#mo-boton").setAttribute("aria-expanded", String(abierto));
    $m("#mo-burbuja").hidden = true;
    root.classList.toggle("abierto", abierto);
    if (abierto) {
      if (!saludado) {
        saludado = true;
        burbuja(texto("¡Hola! Soy Monito 👋 Te ayudo a encontrar lo más vendido, lo más nuevo y las preventas de la tienda. ¿Qué te interesa?"));
      }
      input.focus();
    }
  }

  root.addEventListener("click", (e) => {
    if (e.target.closest("#mo-boton")) abrir(panel.hidden);
    else if (e.target.closest("[data-mo-cerrar]")) { abrir(false); $m("#mo-boton").focus(); }
    else if (e.target.closest("[data-q]")) preguntar(e.target.closest("[data-q]").dataset.q);
    else if (e.target.closest("a")) { if (window.matchMedia("(max-width: 640px)").matches) abrir(false); }
  });
  $m("#mo-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const t = input.value;
    input.value = "";
    preguntar(t);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !panel.hidden && !document.querySelector(".overlay")) abrir(false);
  });

  // Un saludo breve a los pocos segundos, una sola vez por visita
  setTimeout(() => { if (panel.hidden) $m("#mo-burbuja").hidden = false; }, 2500);
  setTimeout(() => { $m("#mo-burbuja").hidden = true; }, 9000);
})();
