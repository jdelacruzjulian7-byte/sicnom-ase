import "@testing-library/jest-dom/vitest";
import { File as NodeFile } from "node:buffer";
import { afterEach } from "vitest";
import { cleanup, configure } from "@testing-library/react";

configure({ asyncUtilTimeout: 10000 });

// jsdom no trae estas funciones; la interfaz las usa para descargar archivos.
URL.createObjectURL = () => "blob:prueba";
URL.revokeObjectURL = () => {};
HTMLAnchorElement.prototype.click = function () { window.__descargas = [...(window.__descargas || []), this.download]; };

afterEach(() => { cleanup(); sessionStorage.clear(); window.__descargas = []; });

// jsdom trae su propio FormData/File, que el fetch de Node no reconoce: se convierten al enviar archivos al backend real.
const FormDataNode = (await new Response("a=1", { headers: { "content-type": "application/x-www-form-urlencoded" } }).formData()).constructor;
const leerBytes = (blob) => new Promise((ok, fallo) => {
  const lector = new FileReader();
  lector.onload = () => ok(Buffer.from(lector.result));
  lector.onerror = fallo;
  lector.readAsArrayBuffer(blob);
});
const fetchNode = globalThis.fetch;
globalThis.fetch = async (url, opts = {}) => {
  if (opts.body instanceof FormData) {
    const convertido = new FormDataNode();
    for (const [clave, valor] of opts.body.entries()) {
      if (typeof valor === "string") convertido.append(clave, valor);
      else convertido.append(clave, new NodeFile([await leerBytes(valor)], valor.name, { type: valor.type }));
    }
    opts = { ...opts, body: convertido };
  }
  return fetchNode(url, opts);
};
