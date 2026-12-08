// Pruebas de extremo a extremo: la interfaz real contra el backend real (con un SAT simulado y datos sembrados).
// Requieren el servidor en http://127.0.0.1:8000 (ver README, sección "Pruebas").
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import App from "../App.jsx";
import { AuthProvider } from "../auth.jsx";
import { sesion } from "../api";

const CLAVE = "ClaveSegura123";
const heading = (nombre) => screen.findByRole("heading", { level: 1, name: nombre });
const enlace = (re) => screen.getByRole("link", { name: re });

async function abrir(ruta = "/") {
  const user = userEvent.setup();
  render(<MemoryRouter initialEntries={[ruta]}><AuthProvider><App /></AuthProvider></MemoryRouter>);
  return user;
}

async function entrar(email, ruta = "/") {
  const user = await abrir(ruta);
  await user.type(await screen.findByLabelText("Correo"), email);
  await user.type(screen.getByLabelText("Contraseña"), CLAVE);
  await user.click(screen.getByRole("button", { name: "Iniciar sesión" }));
  await screen.findByRole("navigation", { name: "Principal" });
  return user;
}

const sinErrores = () => expect(screen.queryByRole("alert")).not.toBeInTheDocument();

async function ir(user, enlaceRe, titulo) {
  await user.click(enlace(enlaceRe));
  await heading(titulo);
  await waitFor(() => expect(screen.queryByText("Cargando…")).not.toBeInTheDocument());
  sinErrores();
}

describe("acceso", () => {
  it("rechaza una contraseña incorrecta y no deja entrar sin sesión", async () => {
    const user = await abrir();
    await user.type(await screen.findByLabelText("Correo"), "admin@e2e.mx");
    await user.type(screen.getByLabelText("Contraseña"), "incorrecta");
    await user.click(screen.getByRole("button", { name: "Iniciar sesión" }));
    expect(await screen.findByText("Correo o contraseña incorrectos.")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Principal" })).not.toBeInTheDocument();
  });
});

describe("administrador", () => {
  it("recorre todas las pantallas con datos reales y sin errores", async () => {
    const user = await entrar("admin@e2e.mx");
    await heading("Panel de administración");
    expect(await screen.findByText("Accesos denegados (24 h)")).toBeInTheDocument();
    sinErrores();
    for (const nombre of ["Cargar comprobantes", "Cargas y XML rechazados", "Comprobantes", "Empleados y proveedores", "Cruces de RFC",
                          "Alertas", "Análisis de riesgo", "Reportes", "Municipios", "Bitácora", "Usuarios"]) {
      const re = new RegExp(`^${nombre}`);
      await ir(user, re, nombre === "Cargas y XML rechazados" ? nombre : nombre);
    }
  });

  it("alertas: muestra los cinco tipos generados por el sistema", async () => {
    const user = await entrar("admin@e2e.mx");
    await ir(user, /^Alertas/, "Alertas");
    await user.selectOptions(screen.getByLabelText("Estatus"), "Todas");      // incluye las ya atendidas en otras pruebas
    const tabla = await screen.findByRole("table");
    for (const tipo of ["CFDI cancelado", "RFC en varios municipios", "Empleado y proveedor", "XML rechazado", "Riesgo alto (IA)"]) {
      expect(within(tabla).getAllByText(tipo).length).toBeGreaterThan(0);
    }
  });

  it("cruces, padrones y detalle del comprobante", async () => {
    const user = await entrar("admin@e2e.mx");
    await ir(user, /^Cruces de RFC/, "Cruces de RFC");
    expect(await screen.findByText("ZZZZ800101AB1")).toBeInTheDocument();
    expect(screen.getByText("EEEE800101AB1")).toBeInTheDocument();

    await ir(user, /^Empleados y proveedores/, "Empleados y proveedores");
    expect(await screen.findByText("AAAA800101AB1")).toBeInTheDocument();
    expect(screen.queryByText("BBBB800101AB1")).not.toBeInTheDocument(); // su CFDI está cancelado: no entra al padrón
    await user.click(screen.getByRole("tab", { name: "Proveedores" }));
    expect(await screen.findByText("Servicios de consultoría")).toBeInTheDocument();

    await ir(user, /^Comprobantes$/, "Comprobantes");
    const filas = await screen.findAllByRole("link", { name: /…$/ });
    await user.click(filas[0]);
    expect(await screen.findByRole("heading", { name: "Validaciones ante el SAT" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Análisis de riesgo" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Descargar XML" })).toBeInTheDocument();
    sinErrores();
  });

  it("verifica un XML rechazado, ve la bitácora y el catálogo de municipios", async () => {
    const user = await entrar("admin@e2e.mx");
    await ir(user, /^Cargas y XML rechazados/, "Cargas y XML rechazados");
    await user.click(screen.getByRole("tab", { name: "XML rechazados" }));
    await user.click((await screen.findAllByRole("button", { name: "Ver XML" }))[0]);
    await waitFor(() => expect(document.querySelector("pre.xml")?.textContent).toMatch(/<\w+\/>/));

    await ir(user, /^Bitácora/, "Bitácora");
    await user.selectOptions(await screen.findByLabelText("Módulo"), "carga y validación");
    expect((await screen.findAllByText("Carga de XML")).length).toBeGreaterThan(0);

    await ir(user, /^Municipios/, "Municipios");
    expect(await screen.findByText("12029")).toBeInTheDocument();              // clave INEGI de Chilpancingo
    await user.type(screen.getByLabelText("Buscar municipio"), "Taxco");
    expect(screen.getByText("Taxco de Alarcón")).toBeInTheDocument();
    expect(screen.queryByText("Acapulco de Juárez")).not.toBeInTheDocument();
  });
});

describe("auditor", () => {
  it("ve lo que le corresponde y nada de administración", async () => {
    const user = await entrar("aud@e2e.mx");
    expect(enlace(/^Cargar comprobantes/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Usuarios/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Bitácora/ })).not.toBeInTheDocument();
    await ir(user, /^Cruces de RFC/, "Cruces de RFC");
    expect(screen.getByRole("button", { name: "Ejecutar cruce de RFC" })).toBeInTheDocument();
  });

  it("no puede abrir pantallas de administración escribiendo la dirección", async () => {
    await entrar("aud@e2e.mx", "/usuarios");
    expect(await screen.findByText(/no existe o tu perfil no tiene acceso/)).toBeInTheDocument();
  });

  it("atiende una alerta con una nota y el contador baja", async () => {
    const user = await entrar("aud@e2e.mx");
    await ir(user, /^Alertas/, "Alertas");
    const antes = await (await fetch("http://127.0.0.1:8000/api/alertas/resumen", { headers: { Authorization: `Bearer ${sesion.token()}` } })).json();
    await user.click((await screen.findAllByRole("button", { name: "Marcar como atendida" }))[0]);
    await user.type(screen.getByLabelText(/Nota de seguimiento/), "Revisado con el municipio");
    await user.click(screen.getByRole("button", { name: "Confirmar" }));
    await waitFor(async () => {
      const ahora = await (await fetch("http://127.0.0.1:8000/api/alertas/resumen", { headers: { Authorization: `Bearer ${sesion.token()}` } })).json();
      expect(ahora.pendientes).toBe(antes.pendientes - 1);
    });
  });

  it("carga un XML desde la pantalla de carga", async () => {
    const user = await entrar("aud@e2e.mx");
    await ir(user, /^Cargar comprobantes/, "Cargar comprobantes");
    await user.selectOptions(await screen.findByLabelText("Municipio"), "Zitlala");
    const xml = `<?xml version="1.0"?><cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" xmlns:tfd="http://www.sat.gob.mx/TimbreFiscalDigital" Version="4.0" Fecha="2026-08-15T10:30:00" SubTotal="100.00" Total="100.00" Moneda="MXN" TipoDeComprobante="I"><cfdi:Emisor Rfc="PRU850101AB1" Nombre="PROVEEDOR UI"/><cfdi:Receptor Rfc="MZI850101AB1" Nombre="MUNICIPIO"/><cfdi:Conceptos><cfdi:Concepto Descripcion="Papelería"/></cfdi:Conceptos><cfdi:Complemento><tfd:TimbreFiscalDigital Version="1.1" UUID="F${Date.now().toString().slice(-7)}-0000-4000-8000-000000000000"/></cfdi:Complemento></cfdi:Comprobante>`;
    await user.click(screen.getByLabelText("Proveedores"));
    await user.upload(screen.getByLabelText("Seleccionar archivos"), new File([xml], "ui.xml", { type: "text/xml" }));
    await user.click(screen.getByRole("button", { name: "Cargar 1 comprobante" }));
    expect(await screen.findByText(/Carga #\d+ recibida/)).toBeInTheDocument();
    expect(screen.getByText(/se guardaron/)).toBeInTheDocument();
  });
});

describe("consulta (Director de Auditoría)", () => {
  it("solo lee: no carga, no revisa, no ejecuta; sí ve la bitácora y genera reportes", async () => {
    const user = await entrar("dir@e2e.mx");
    expect(screen.queryByRole("link", { name: /^Cargar comprobantes/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Usuarios/ })).not.toBeInTheDocument();
    expect(enlace(/^Bitácora/)).toBeInTheDocument();

    await ir(user, /^Cruces de RFC/, "Cruces de RFC");
    expect(await screen.findByText("ZZZZ800101AB1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ejecutar cruce de RFC" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Marcar como revisada" })).not.toBeInTheDocument();

    await ir(user, /^Alertas/, "Alertas");
    await screen.findByRole("table");
    expect(screen.queryByRole("button", { name: "Marcar como atendida" })).not.toBeInTheDocument();

    await ir(user, /^Análisis de riesgo/, "Análisis de riesgo");
    expect(screen.queryByRole("button", { name: "Analizar comprobantes" })).not.toBeInTheDocument();

    await ir(user, /^Bitácora/, "Bitácora");
    expect(await screen.findByRole("table")).toBeInTheDocument();
    expect(screen.queryByLabelText("Usuario")).not.toBeInTheDocument();        // el filtro por usuario es solo del administrador
  });

  it("genera un reporte semanal y queda en el historial", async () => {
    const user = await entrar("dir@e2e.mx");
    await ir(user, /^Reportes/, "Reportes");
    const antes = (await screen.findAllByRole("row")).length;
    await user.click(screen.getByRole("button", { name: "Generar y descargar" }));
    expect(await screen.findByText(/Reporte generado/)).toBeInTheDocument();
    expect(window.__descargas.some((n) => n.startsWith("reporte_semanal_"))).toBe(true);
    await waitFor(async () => expect((await screen.findAllByRole("row")).length).toBe(antes + 1));
    sinErrores();
  });
});

describe("paneles de inicio por perfil", () => {
  it("administrador: estado del sistema, seguridad y actividad (nada de bandeja ni de vista ejecutiva)", async () => {
    await entrar("admin@e2e.mx");
    await heading("Panel de administración");
    for (const t of ["Usuarios activos", "Municipios con información", "Sin respuesta del SAT", "XML rechazados (7 días)", "Accesos denegados (24 h)"]) {
      expect(await screen.findByText(t)).toBeInTheDocument();
    }
    for (const t of ["Validación ante el SAT", "Catálogo de municipios", "Seguridad", "Actividad reciente", "Accesos rápidos"]) {
      expect(screen.getByRole("heading", { name: t })).toBeInTheDocument();
    }
    expect(screen.getByText(/Modo demostración/)).toBeInTheDocument();       // el servidor de pruebas usa el SAT simulado de pruebas_e2e
    expect(screen.queryByRole("heading", { name: "Alertas por atender" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Comparativo por región" })).not.toBeInTheDocument();
    sinErrores();
  });

  it("auditor: su bandeja de trabajo, con acciones y sin datos de administración", async () => {
    await entrar("aud@e2e.mx");
    await heading("Mi bandeja de trabajo");
    expect(await screen.findByText(/Hola, Aurora Auditora/)).toBeInTheDocument();
    for (const t of ["Alertas pendientes", "Coincidencias de RFC por revisar", "Riesgo alto por revisar", "Comprobantes sin analizar"]) {
      expect(screen.getAllByText(t).length).toBeGreaterThan(0);
    }
    for (const t of ["Acciones", "Alertas por atender", "Coincidencias de RFC por revisar", "Cargas recientes", "Mi actividad"]) {
      expect(screen.getAllByRole("heading", { name: t }).length).toBeGreaterThan(0);
    }
    expect(screen.getAllByRole("link", { name: "Cargar comprobantes" }).length).toBeGreaterThan(1);   // menú y acción del panel
    expect(screen.getByRole("button", { name: "Ejecutar cruce de RFC" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Analizar comprobantes" })).toBeInTheDocument();
    for (const t of ["Seguridad", "Actividad reciente", "Comparativo por región"]) {
      expect(screen.queryByRole("heading", { name: t })).not.toBeInTheDocument();
    }
    sinErrores();
  });

  it("auditor: atiende una coincidencia desde su bandeja y baja el contador", async () => {
    const user = await entrar("aud@e2e.mx");
    await heading("Mi bandeja de trabajo");
    const pendientes = async () => (await (await fetch("http://127.0.0.1:8000/api/cruces/resumen", { headers: { Authorization: `Bearer ${sesion.token()}` } })).json()).pendientes;
    const antes = await pendientes();
    await user.click((await screen.findAllByRole("button", { name: "Marcar como revisada" }))[0]);
    await user.type(screen.getByLabelText(/Nota de seguimiento/), "Revisada desde la bandeja");
    await user.click(screen.getByRole("button", { name: "Confirmar" }));
    await waitFor(async () => expect(await pendientes()).toBe(antes - 1));
  });

  it("director: vista ejecutiva de solo lectura, con comparativo por región", async () => {
    await entrar("dir@e2e.mx");
    await heading("Panel ejecutivo");
    for (const t of ["Comprobantes", "Cobertura", "No vigentes ante el SAT", "Riesgo alto", "Alertas pendientes", "Coincidencias de RFC por revisar"]) {
      expect((await screen.findAllByText(t)).length).toBeGreaterThan(0);
    }
    const regiones = within((await screen.findAllByRole("columnheader", { name: "Región" }))[0].closest("table"));
    for (const r of ["Acapulco", "Centro", "Costa Chica", "Costa Grande", "Montaña", "Norte", "Tierra Caliente"]) {
      expect(regiones.getByRole("cell", { name: r })).toBeInTheDocument();
    }
    expect(screen.getByRole("img", { name: /Comprobantes recibidos por mes/ })).toBeInTheDocument();
    for (const t of ["Municipios que requieren atención", "Alertas pendientes por tipo", "Reportes recientes"]) {
      expect(screen.getByRole("heading", { name: t })).toBeInTheDocument();
    }
    // solo lectura: sin acciones de escritura ni datos de administración
    for (const nombre of ["Ejecutar cruce de RFC", "Analizar comprobantes", "Marcar como atendida", "Marcar como revisada", "Actualizar todo"]) {
      expect(screen.queryByRole("button", { name: nombre })).not.toBeInTheDocument();
    }
    for (const t of ["Seguridad", "Actividad reciente", "Alertas por atender"]) {
      expect(screen.queryByRole("heading", { name: t })).not.toBeInTheDocument();
    }
    sinErrores();
  });
});

describe("carga de una carpeta completa", () => {
  it("lee los XML de la carpeta, ignora lo demás y la envía por lotes como una sola carga", async () => {
    vi.stubEnv("VITE_LOTE_XML", "3");                                      // lotes de 3 archivos para probar el envío por partes
    const user = await entrar("aud@e2e.mx");
    await ir(user, /^Cargar comprobantes/, "Cargar comprobantes");
    await user.selectOptions(await screen.findByLabelText("Municipio"), "Taxco de Alarcón");
    const base = Date.now().toString().slice(-6);
    const cfdi = (i) => `<?xml version="1.0"?><cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" xmlns:tfd="http://www.sat.gob.mx/TimbreFiscalDigital" Version="4.0" Fecha="2026-09-16T10:00:00" SubTotal="1000.00" Total="1000.00" Moneda="MXN" TipoDeComprobante="I"><cfdi:Emisor Rfc="CAR8${base.slice(0,5)}AB1" Nombre="PROVEEDOR CARPETA ${i}"/><cfdi:Receptor Rfc="MTA850101B34" Nombre="MUNICIPIO"/><cfdi:Conceptos><cfdi:Concepto Descripcion="Carpeta ${i}"/></cfdi:Conceptos><cfdi:Complemento><tfd:TimbreFiscalDigital Version="1.1" UUID="A${base}${i}-0000-4000-8000-0000000000BB"/></cfdi:Complemento></cfdi:Comprobante>`;
    const doc = (nombre, contenido, ruta) => Object.assign(new File([contenido], nombre, { type: "text/xml" }), { webkitRelativePath: ruta });
    const carpeta = [...Array.from({ length: 7 }, (_, i) => doc(`f${i}.xml`, cfdi(i), `Facturas_septiembre/f${i}.xml`)),
                     doc("roto.xml", "<cfdi:Comprobante", "Facturas_septiembre/roto.xml"),
                     doc("leeme.txt", "nota", "Facturas_septiembre/leeme.txt"), doc("foto.jpg", "x", "Facturas_septiembre/sub/foto.jpg")];
    await user.click(screen.getByLabelText("Proveedores"));
    await user.upload(screen.getByLabelText("Seleccionar carpeta"), carpeta);

    expect(await screen.findByText(/archivos XML listos/)).toBeInTheDocument();
    expect(screen.getByText(/de la carpeta «Facturas_septiembre»/)).toBeInTheDocument();
    expect(screen.getByText(/Se ignoran 2 archivos que no son XML/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Cargar 8 comprobantes$/ }));
    expect(await screen.findByText(/Carga #\d+ recibida/)).toBeInTheDocument();
    expect(screen.getByText(/Se enviaron en 3 lotes/)).toBeInTheDocument();
    expect(screen.getByText(/de 8 archivos se guardaron/)).toBeInTheDocument();
    expect(screen.getByText("roto.xml")).toBeInTheDocument();                    // el inválido queda a la vista
    vi.unstubAllEnvs();

    // en el servidor es UNA sola carga con los 8 archivos, y los 7 comprobantes ya están en el padrón de proveedores
    const h = { Authorization: `Bearer ${sesion.token()}` };
    const cargas = await (await fetch("http://127.0.0.1:8000/api/cargas?limit=1", { headers: h })).json();
    expect(cargas.items[0]).toMatchObject({ total_archivos: 8, procesados: 7, con_error: 1 });
    const prov = await (await fetch("http://127.0.0.1:8000/api/padron/proveedores?q=PROVEEDOR CARPETA", { headers: h })).json();
    expect(prov.total).toBeGreaterThan(0);
  });
});
