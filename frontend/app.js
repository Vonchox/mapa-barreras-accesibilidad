"use strict";

const zonas = {
  entrada: "Entrada principal", biblioteca: "Biblioteca", aulas: "Edificio de aulas",
  patio: "Patio central", laboratorios: "Laboratorios", bienestar: "Bienestar estudiantil",
};
const categorias = {
  ascensor: "Ascensor", rampa: "Rampa", paso: "Paso obstruido",
  senalizacion: "Señalización", otro: "Otra barrera",
};
const estados = { abierto: "Abierto", resuelto: "Resuelto", fusionado: "Fusionado" };
const impactos = { bloqueo: "Bloqueo", dificultad: "Dificultad" };
const acciones = { creado: "Registro", fusionado: "Fusión", resuelto: "Resolución" };
const estado = { reportes: [], zona: "", token: "", perfil: null, actualizacion: 0, cargado: false };
const $ = (id) => document.getElementById(id);
const dialogo = $("dialogo");
const cuerpo = $("dialogo-cuerpo");

function elemento(etiqueta, texto, clase) {
  const nodo = document.createElement(etiqueta);
  if (texto) nodo.textContent = texto;
  if (clase) nodo.className = clase;
  return nodo;
}

function boton(texto, clase, accion) {
  const nodo = elemento("button", texto, clase);
  nodo.type = "button";
  nodo.addEventListener("click", accion);
  return nodo;
}

async function api(ruta, { method = "GET", datos, formulario = false, token = estado.token } = {}) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (datos && !formulario) headers["Content-Type"] = "application/json";
  const body = datos ? (formulario ? new URLSearchParams(datos) : JSON.stringify(datos)) : undefined;
  const respuesta = await fetch(ruta, { method, headers, body });
  const resultado = await respuesta.json();
  if (!respuesta.ok) {
    const mensaje = Array.isArray(resultado.detail)
      ? "Revisa los campos del formulario e inténtalo nuevamente."
      : resultado.detail;
    const error = new Error(mensaje || "No se pudo completar la operación.");
    error.codigo = respuesta.status;
    throw error;
  }
  return resultado;
}

function aviso(mensaje, error = false) {
  $("aviso").textContent = mensaje;
  $("aviso").classList.toggle("error", error);
}

function abrir(titulo, contenido) {
  $("titulo-dialogo").textContent = titulo;
  cuerpo.replaceChildren(contenido);
  if (!dialogo.open) dialogo.showModal();
  const foco = contenido.querySelector("input, select, textarea, button");
  (foco || dialogo.querySelector(".cerrar")).focus();
}

function armarLista() {
  $("zona-seleccionada").textContent = zonas[estado.zona] || "Todas las zonas";
  $("todas").hidden = !estado.zona;
  if (!estado.cargado) return;

  const filtro = $("estado").value;
  const reportes = estado.reportes.filter((reporte) =>
    (!estado.zona || reporte.zona === estado.zona) && (!filtro || reporte.estado === filtro));
  const total = reportes.length;
  const zona = estado.zona ? zonas[estado.zona] : "Todo el campus";
  $("resumen").textContent = `${zona} · ${total} ${total === 1 ? "reporte" : "reportes"}`;
  const tarjetas = reportes.map((reporte) => {
    const tarjeta = boton("", "reporte", () => {
      mostrarDetalle(reporte.id).catch((error) => aviso(error.message, true));
    });
    const etiqueta = reporte.estado === "abierto" ? impactos[reporte.impacto] : estados[reporte.estado];
    const estilo = reporte.estado === "abierto" ? reporte.impacto : reporte.estado;
    tarjeta.append(
      elemento("span", etiqueta, `etiqueta ${estilo}`),
      elemento("strong", reporte.titulo),
      elemento("span", `#${reporte.id} · ${zonas[reporte.zona]} · ${categorias[reporte.categoria]}`, "meta"),
    );
    const flecha = elemento("span", "↗", "flecha-reporte");
    flecha.setAttribute("aria-hidden", "true");
    tarjeta.append(flecha);
    const fila = elemento("li");
    fila.append(tarjeta);
    return fila;
  });
  if (!total) tarjetas.push(elemento("li", "No hay reportes para este filtro.", "vacio"));
  $("lista").replaceChildren(...tarjetas);

  const abiertos = {};
  for (const reporte of estado.reportes) {
    if (reporte.estado === "abierto") abiertos[reporte.zona] = (abiertos[reporte.zona] || 0) + 1;
  }
  for (const zonaBoton of $("plano").querySelectorAll("button")) {
    const clave = zonaBoton.dataset.zona;
    const cantidad = abiertos[clave] || 0;
    const cuenta = zonaBoton.querySelector("[data-cuenta]");
    cuenta.textContent = cantidad;
    cuenta.classList.toggle("activo", cantidad > 0);
    zonaBoton.setAttribute("aria-pressed", String(clave === estado.zona));
    zonaBoton.setAttribute("aria-label", `${zonas[clave]}, ${cantidad} ${cantidad === 1 ? "reporte abierto" : "reportes abiertos"}`);
  }
}

async function cargarReportes() {
  const actualizacion = ++estado.actualizacion;
  $("lista").setAttribute("aria-busy", "true");
  try {
    const reportes = await api(`/api/reportes?criterio=${$("criterio").value}`);
    if (actualizacion !== estado.actualizacion) return;
    estado.reportes = reportes;
    estado.cargado = true;
    armarLista();
  } finally {
    if (actualizacion === estado.actualizacion) $("lista").setAttribute("aria-busy", "false");
  }
}

async function mostrarResultado(mensaje) {
  dialogo.close();
  aviso(mensaje);
  $("reportes").focus();
  try {
    await cargarReportes();
  } catch (error) {
    aviso(`${mensaje} No se actualizó la lista. ${error.message}`, true);
  }
}

function campo(formulario, nombre, etiqueta, tipo, opciones = {}) {
  const label = elemento("label", etiqueta);
  const input = elemento(tipo === "select" || tipo === "textarea" ? tipo : "input");
  if (input.tagName === "INPUT") input.type = tipo;
  input.name = nombre;
  input.required = true;
  for (const [clave, valor] of Object.entries(opciones)) input[clave] = valor;
  label.append(input);
  formulario.append(label);
  return input;
}

function opciones(select, pares, valor = "") {
  for (const [clave, nombre] of Object.entries(pares)) {
    const opcion = elemento("option", nombre);
    opcion.value = clave;
    select.append(opcion);
  }
  if (valor) select.value = valor;
}

function enviar(formulario, texto, operacion) {
  const error = elemento("p", "", "error-form");
  error.setAttribute("role", "alert");
  const submit = elemento("button", texto, "boton primario");
  submit.type = "submit";
  formulario.append(error, submit);
  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    submit.disabled = true;
    error.textContent = "";
    try {
      await operacion(Object.fromEntries(new FormData(formulario)));
    } catch (fallo) {
      if (fallo.codigo === 401 && estado.token) {
        estado.token = "";
        estado.perfil = null;
        actualizarSesion();
      }
      error.textContent = fallo.message;
    } finally {
      submit.disabled = false;
    }
  });
}

function actualizarSesion() {
  $("usuario").hidden = !estado.perfil;
  $("usuario").textContent = estado.perfil?.rol === "mantenimiento" ? "Mantenimiento" : "Estudiante";
  $("sesion").textContent = estado.perfil ? "Cerrar sesión" : "Iniciar sesión";
}

function iniciarSesion(despues) {
  const formulario = elemento("form", "", "formulario");
  campo(formulario, "username", "Usuario", "text", { autocomplete: "username", maxLength: 60 });
  campo(formulario, "password", "Contraseña", "password", { autocomplete: "current-password" });
  enviar(formulario, "Iniciar sesión", async (datos) => {
    const token = await api("/token", { method: "POST", datos, formulario: true });
    estado.perfil = await api("/api/perfil", { token: token.access_token });
    estado.token = token.access_token;
    actualizarSesion();
    dialogo.close();
    aviso("Sesión iniciada.");
    if (despues) despues();
  });
  abrir("Iniciar sesión", formulario);
}

function nuevoReporte() {
  if (!estado.perfil) {
    iniciarSesion(nuevoReporte);
    return;
  }
  const formulario = elemento("form", "", "formulario");
  campo(formulario, "titulo", "Título", "text", { minLength: 5, maxLength: 100 });
  opciones(campo(formulario, "zona", "Zona del campus", "select"), zonas, estado.zona);
  opciones(campo(formulario, "categoria", "Tipo de barrera", "select"), categorias);
  opciones(campo(formulario, "impacto", "Impacto", "select"), impactos, "dificultad");
  campo(formulario, "observacion", "Describe la ubicación y lo que observaste", "textarea", { minLength: 8, maxLength: 500 });
  enviar(formulario, "Registrar reporte", async (datos) => {
    const creado = await api("/api/reportes", { method: "POST", datos });
    estado.zona = creado.zona;
    $("estado").value = "abierto";
    await mostrarResultado(`Se registró el reporte #${creado.id}.`);
  });
  abrir("Reportar una barrera", formulario);
}

function bloqueDetalle(titulo, textos) {
  const seccion = elemento("section");
  seccion.append(elemento("h3", titulo));
  const lista = elemento("ul");
  lista.append(...textos.map((texto) => elemento("li", texto)));
  seccion.append(lista);
  return seccion;
}

async function mostrarDetalle(id) {
  const reporte = await api(`/api/reportes/${id}`);
  const detalle = elemento("div", "", "detalle");
  detalle.append(elemento("p", `#${id} · ${zonas[reporte.zona]} · ${categorias[reporte.categoria]} · ${estados[reporte.estado]}`));
  if (reporte.fusionado_en) {
    detalle.append(boton(`Abrir reporte principal #${reporte.fusionado_en}`, "enlace", () => {
      mostrarDetalle(reporte.fusionado_en).catch((error) => aviso(error.message, true));
    }));
  }
  if (reporte.notas.length) {
    detalle.append(bloqueDetalle("Observaciones", reporte.notas.map((nota) => `#${nota.reporte_original} · ${nota.texto}`)));
  }
  if (reporte.historial.length) {
    detalle.append(bloqueDetalle("Historial", reporte.historial.map((evento) =>
      `${acciones[evento.accion]} #${evento.reporte_id}${evento.destino_id ? ` → #${evento.destino_id}` : ""} · ${evento.nota}`)));
  }
  if (estado.perfil?.rol === "mantenimiento" && reporte.estado === "abierto") {
    const disponibles = estado.reportes.filter((otro) => otro.id !== reporte.id && otro.estado === "abierto"
      && otro.zona === reporte.zona && otro.categoria === reporte.categoria);
    const controles = elemento("div", "", "acciones");
    controles.append(boton("Marcar como resuelto", "boton primario", () => editarReporte(reporte, [])));
    if (disponibles.length) {
      controles.append(boton("Fusionar duplicado", "boton secundario", () => editarReporte(reporte, disponibles)));
    }
    detalle.append(controles);
  }
  abrir(reporte.titulo, detalle);
}

function editarReporte(reporte, destinos) {
  const fusion = destinos.length > 0;
  const formulario = elemento("form", "", "formulario");
  if (fusion) {
    const destino = campo(formulario, "destino_id", "Reporte que quedará como principal", "select");
    for (const candidato of destinos) {
      const opcion = elemento("option", `#${candidato.id} · ${candidato.titulo}`);
      opcion.value = candidato.id;
      destino.append(opcion);
    }
  }
  campo(formulario, fusion ? "motivo" : "nota", fusion ? "Motivo de la fusión" : "¿Cómo se resolvió la barrera?", "textarea", { minLength: 8, maxLength: 500 });
  const accion = fusion ? "fusion" : "resolucion";
  enviar(formulario, fusion ? "Confirmar fusión" : "Confirmar resolución", async (datos) => {
    if (fusion) datos.destino_id = Number(datos.destino_id);
    const actualizado = await api(`/api/reportes/${reporte.id}/${accion}`, { method: "POST", datos });
    estado.zona = actualizado.zona;
    $("estado").value = actualizado.estado;
    await mostrarResultado(fusion ? `Las observaciones se movieron al reporte #${actualizado.id}.` : `Reporte #${actualizado.id} resuelto.`);
  });
  abrir(fusion ? `Fusionar reporte #${reporte.id}` : `Resolver reporte #${reporte.id}`, formulario);
}

$("sesion").addEventListener("click", () => {
  if (!estado.perfil) iniciarSesion();
  else {
    estado.token = "";
    estado.perfil = null;
    actualizarSesion();
    aviso("Sesión cerrada.");
  }
});
$("nuevo").addEventListener("click", nuevoReporte);
$("estado").addEventListener("change", armarLista);
$("criterio").addEventListener("change", () => cargarReportes().catch((error) => aviso(error.message, true)));
$("plano").addEventListener("click", (evento) => {
  const zona = evento.target.closest("[data-zona]");
  if (!zona) return;
  estado.zona = estado.zona === zona.dataset.zona ? "" : zona.dataset.zona;
  armarLista();
});
$("todas").addEventListener("click", () => {
  estado.zona = "";
  armarLista();
});
dialogo.querySelector(".cerrar").addEventListener("click", () => dialogo.close());
cargarReportes().catch((error) => {
  $("resumen").textContent = "No se pudieron cargar los reportes";
  aviso(error.message, true);
});
