// Carga de carpetas: leer los XML de una selección o de una carpeta soltada, y dividirlos en lotes pequeños.

export const LOTE_ARCHIVOS = 200;               // archivos por envío (el servidor acepta hasta 1000)
export const LOTE_BYTES = 20 * 1024 * 1024;     // y como máximo ~20 MB por envío

const esXml = (f) => f.name.toLowerCase().endsWith(".xml");

// Separa los XML del resto de archivos (que se ignoran) y detecta el nombre de la carpeta de origen.
export function clasificar(archivos) {
  const lista = Array.from(archivos);
  const xml = lista.filter(esXml);
  const ruta = lista.find((f) => f.webkitRelativePath)?.webkitRelativePath;
  return {
    xml,
    ignorados: lista.length - xml.length,
    bytes: xml.reduce((suma, f) => suma + f.size, 0),
    carpeta: ruta ? ruta.split("/")[0] : null,
  };
}

export function dividirEnLotes(archivos, maxArchivos = LOTE_ARCHIVOS, maxBytes = LOTE_BYTES) {
  const lotes = [];
  let actual = [];
  let bytes = 0;
  for (const f of archivos) {
    if (actual.length > 0 && (actual.length >= maxArchivos || bytes + f.size > maxBytes)) {
      lotes.push(actual);
      actual = [];
      bytes = 0;
    }
    actual.push(f);
    bytes += f.size;
  }
  if (actual.length > 0) lotes.push(actual);
  return lotes;
}

// Recorre una carpeta arrastrada (con sus subcarpetas). Las entradas deben obtenerse en el evento `drop`, antes de cualquier espera.
export function entradasDeArrastre(dataTransfer) {
  return Array.from(dataTransfer.items || [])
    .map((i) => (i.webkitGetAsEntry ? i.webkitGetAsEntry() : null))
    .filter(Boolean);
}

async function recorrer(entrada, acumulado, ruta = "") {
  if (entrada.isFile) {
    const archivo = await new Promise((ok, fallo) => entrada.file(ok, fallo));
    Object.defineProperty(archivo, "webkitRelativePath", { value: `${ruta}${entrada.name}`, configurable: true });
    acumulado.push(archivo);
  } else if (entrada.isDirectory) {
    const lector = entrada.createReader();
    let tanda;
    do {   // readEntries devuelve de 100 en 100: se repite hasta que no quede nada
      tanda = await new Promise((ok, fallo) => lector.readEntries(ok, fallo));
      for (const hija of tanda) await recorrer(hija, acumulado, `${ruta}${entrada.name}/`);
    } while (tanda.length > 0);
  }
}

export async function leerEntradas(entradas) {
  const acumulado = [];
  for (const e of entradas) await recorrer(e, acumulado);
  return acumulado;
}
