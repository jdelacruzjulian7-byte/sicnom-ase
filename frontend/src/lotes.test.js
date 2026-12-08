import { describe, expect, it } from "vitest";
import { clasificar, dividirEnLotes, leerEntradas } from "./lotes.js";

const archivo = (nombre, tam = 10, ruta = "") => Object.assign(new File(["x".repeat(tam)], nombre), ruta ? { webkitRelativePath: ruta } : {});

describe("dividirEnLotes", () => {
  it("1,000 archivos en lotes de 200 dan 5 lotes", () => {
    const lotes = dividirEnLotes(Array.from({ length: 1000 }, (_, i) => archivo(`${i}.xml`)), 200);
    expect(lotes).toHaveLength(5);
    expect(lotes.every((l) => l.length === 200)).toBe(true);
  });
  it("no pierde ni repite archivos y el último lote lleva el resto", () => {
    const todos = Array.from({ length: 1234 }, (_, i) => archivo(`${i}.xml`));
    const lotes = dividirEnLotes(todos, 200);
    expect(lotes.map((l) => l.length)).toEqual([200, 200, 200, 200, 200, 200, 34]);
    expect(lotes.flat()).toEqual(todos);
  });
  it("también corta por peso", () => {
    const lotes = dividirEnLotes([archivo("a.xml", 600), archivo("b.xml", 600), archivo("c.xml", 600)], 200, 1000);
    expect(lotes.map((l) => l.length)).toEqual([1, 1, 1]);
  });
  it("un archivo más grande que el límite viaja solo, y una lista vacía no genera lotes", () => {
    expect(dividirEnLotes([archivo("gigante.xml", 5000)], 200, 1000)).toHaveLength(1);
    expect(dividirEnLotes([])).toEqual([]);
  });
});

describe("clasificar", () => {
  it("se queda con los XML (sin importar mayúsculas), cuenta los ignorados y detecta la carpeta", () => {
    const r = clasificar([archivo("a.xml", 5, "Nomina_Taxco/a.xml"), archivo("B.XML", 7, "Nomina_Taxco/sub/B.XML"),
                          archivo("leeme.txt", 3, "Nomina_Taxco/leeme.txt"), archivo("foto.jpg", 3, "Nomina_Taxco/foto.jpg")]);
    expect(r.xml.map((f) => f.name)).toEqual(["a.xml", "B.XML"]);
    expect(r.ignorados).toBe(2);
    expect(r.bytes).toBe(12);
    expect(r.carpeta).toBe("Nomina_Taxco");
  });
  it("sin carpeta (archivos sueltos) no inventa un nombre", () => {
    expect(clasificar([archivo("a.xml")]).carpeta).toBeNull();
  });
});

describe("leerEntradas (carpeta arrastrada con subcarpetas y más de 100 archivos)", () => {
  const nodoArchivo = (nombre) => ({ isFile: true, isDirectory: false, name: nombre, file: (ok) => ok(new File(["<x/>"], nombre)) });
  const nodoCarpeta = (nombre, hijos) => {
    let pos = 0;
    return { isFile: false, isDirectory: true, name: nombre, createReader: () => ({
      readEntries: (ok) => { const tanda = hijos.slice(pos, pos + 100); pos += 100; ok(tanda); } }) };
  };
  it("recorre todo, de 100 en 100, y conserva la ruta relativa", async () => {
    const muchos = Array.from({ length: 250 }, (_, i) => nodoArchivo(`${i}.xml`));
    const raiz = nodoCarpeta("lote", [...muchos, nodoCarpeta("subcarpeta", [nodoArchivo("extra.xml")])]);
    const archivos = await leerEntradas([raiz]);
    expect(archivos).toHaveLength(251);
    expect(archivos.find((f) => f.name === "extra.xml").webkitRelativePath).toBe("lote/subcarpeta/extra.xml");
    expect(archivos[0].webkitRelativePath).toBe("lote/0.xml");
  });
});
