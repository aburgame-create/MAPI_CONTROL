// Mapi Control: comportamiento pequeño y común a todas las pantallas.
(function () {
  // Modo claro u oscuro (RNF-21)
  function claveTema() { return "mapi:tema:" + (document.body.dataset.usuario || ""); }
  function textoTema() {
    var b = document.querySelector("[data-cambiar-tema]");
    if (b) { b.textContent = document.documentElement.getAttribute("data-theme") === "dark" ? "Modo claro" : "Modo oscuro"; }
  }
  document.addEventListener("DOMContentLoaded", textoTema);
  document.addEventListener("click", function (e) {
    if (!e.target.closest("[data-cambiar-tema]")) { return; }
    var nuevo = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", nuevo);
    try { localStorage.setItem(claveTema(), nuevo); } catch (err) {}
    textoTema();
  });

  // Botón de menú en pantallas angostas
  document.addEventListener("click", function (e) {
    var boton = e.target.closest("[data-abrir-menu]");
    if (boton) { document.querySelector(".menu").classList.toggle("abierto"); }
  });

  // Confirmación antes de acciones delicadas: <button data-confirmar="¿Seguro?">
  document.addEventListener("submit", function (e) {
    var boton = e.submitter || e.target.querySelector("[data-confirmar]");
    var texto = (boton && boton.dataset.confirmar) || e.target.dataset.confirmar;
    if (texto && !window.confirm(texto)) { e.preventDefault(); return; }
    // Evita enviar dos veces el mismo formulario (doble clic); solo en los que guardan datos
    if ((e.target.method || "").toLowerCase() !== "post") { return; }
    if (e.target.dataset.enviado) { e.preventDefault(); return; }
    e.target.dataset.enviado = "1";
    if (boton) { boton.setAttribute("aria-busy", "true"); }
  });

  // Ocultar o mostrar columnas de tablas anchas; se recuerda por usuario (RNF-22).
  // <div class="tabla-ancha" data-tabla="auditoria"> con <table> dentro.
  function prepararTabla(cont) {
    var clave = "mapi:columnas:" + (document.body.dataset.usuario || "") + ":" + cont.dataset.tabla;
    var tabla = cont.querySelector("table");
    var ths = tabla.querySelectorAll("thead th");
    var ocultas = {};
    try { ocultas = JSON.parse(localStorage.getItem(clave) || "{}"); } catch (err) { ocultas = {}; }

    var selector = document.createElement("details");
    selector.className = "columnas-selector";
    selector.innerHTML = "<summary>Columnas</summary>";
    var caja = document.createElement("div");
    selector.appendChild(caja);

    function aplicar(i, visible) {
      tabla.querySelectorAll("tr").forEach(function (tr) {
        var celda = tr.children[i];
        if (celda) { celda.hidden = !visible; }
      });
    }

    ths.forEach(function (th, i) {
      if (i === 0) { return; } // la primera columna siempre se ve
      var nombre = th.textContent.trim();
      var etiqueta = document.createElement("label");
      var check = document.createElement("input");
      check.type = "checkbox";
      check.checked = !ocultas[nombre];
      check.addEventListener("change", function () {
        if (check.checked) { delete ocultas[nombre]; } else { ocultas[nombre] = true; }
        try { localStorage.setItem(clave, JSON.stringify(ocultas)); } catch (err) { /* sin memoria del navegador */ }
        aplicar(i, check.checked);
      });
      etiqueta.appendChild(check);
      etiqueta.appendChild(document.createTextNode(nombre));
      caja.appendChild(etiqueta);
      if (ocultas[nombre]) { aplicar(i, false); }
    });
    cont.parentNode.insertBefore(selector, cont);
  }
  document.querySelectorAll(".tabla-ancha[data-tabla]").forEach(prepararTabla);
})();
