/* AJ System — herramientas WebMCP de las páginas públicas.
 * Solo lectura y navegación: ninguna toca el formulario de acceso ni datos de los informes.
 * Sin soporte del navegador no hace nada.
 */
(function () {
  "use strict";

  var context = navigator.modelContext || document.modelContext;
  if (!context || typeof context.registerTool !== "function") return;

  var PATHS = { inicio: "/", acerca: "/acerca", contacto: "/contacto", terminos: "/terminos", privacidad: "/privacidad" };
  var inputSchema = {
    type: "object",
    properties: { pagina: { type: "string", enum: Object.keys(PATHS), description: "Página pública del sitio." } },
    required: ["pagina"],
    additionalProperties: false
  };

  function reply(text, isError) {
    return { content: [{ type: "text", text: text }], isError: Boolean(isError) };
  }
  function pathOf(input) {
    var key = input && input.pagina;
    return Object.prototype.hasOwnProperty.call(PATHS, key) ? PATHS[key] : null;
  }

  context.registerTool({
    name: "leer_pagina",
    description: "Lee en Markdown una página pública de AJ System: inicio, acerca, contacto, términos o privacidad.",
    inputSchema: inputSchema,
    annotations: { readOnlyHint: true },
    execute: async function (input) {
      var path = pathOf(input);
      if (!path) return reply("Página no válida.", true);
      var response = await fetch(path, { headers: { Accept: "text/markdown" }, credentials: "omit" });
      return response.ok ? reply(await response.text()) : reply("No se pudo leer la página.", true);
    }
  });

  context.registerTool({
    name: "abrir_pagina",
    description: "Abre en esta pestaña una página pública de AJ System.",
    inputSchema: inputSchema,
    execute: async function (input) {
      var path = pathOf(input);
      if (!path) return reply("Página no válida.", true);
      window.setTimeout(function () { window.location.assign(path); }, 0);
      return reply("Abriendo " + path);
    }
  });
})();
