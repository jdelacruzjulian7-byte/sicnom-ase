import { useEffect, useState } from "react";

const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000"; // cadena vacía = mismo origen

const CLAVE_TOKEN = "sicnom_token";
let alExpirar = () => {};
export const sesion = {
  token: () => sessionStorage.getItem(CLAVE_TOKEN),
  guardar: (t) => sessionStorage.setItem(CLAVE_TOKEN, t),
  borrar: () => sessionStorage.removeItem(CLAVE_TOKEN),
  alExpirar: (fn) => { alExpirar = fn; },
};

const SIN_CONEXION = `No se pudo conectar con el servidor${BASE ? ` (${BASE})` : ""}. Verifica que el backend esté corriendo.`;

async function req(path, opts = {}, { publico = false } = {}) {
  let res;
  const headers = { ...(opts.headers || {}) };
  const token = sesion.token();
  if (token && !publico) headers.Authorization = `Bearer ${token}`;
  try {
    res = await fetch(BASE + path, { ...opts, headers });
  } catch {
    throw new Error(SIN_CONEXION);
  }
  if (res.status === 401 && !publico) {
    sesion.borrar();
    alExpirar();
    throw new Error("Tu sesión expiró. Inicia sesión de nuevo.");
  }
  if (!res.ok) {
    let msg = `Error ${res.status}`;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch { /* sin cuerpo JSON */ }
    throw new Error(msg);
  }
  if (res.status === 204) return null;
  return res.json();
}

async function descargar(path, nombre) {
  const token = sesion.token();
  let res;
  try {
    res = await fetch(BASE + path, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  } catch {
    throw new Error(SIN_CONEXION);
  }
  if (res.status === 401) {
    sesion.borrar();
    alExpirar();
    throw new Error("Tu sesión expiró. Inicia sesión de nuevo.");
  }
  if (!res.ok) {
    let msg = `Error ${res.status}`;
    try { msg = (await res.json()).detail || msg; } catch { /* sin cuerpo JSON */ }
    throw new Error(msg);
  }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = nombre;
  a.click();
  URL.revokeObjectURL(url);
}

const json = (method, body) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

// Arma ?a=1&b=2 omitiendo vacíos
const qs = (params = {}) => {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null));
  const s = q.toString();
  return s ? `?${s}` : "";
};

export const api = {
  // Sesión y usuarios (RF-32, RF-33)
  login: (email, password) => req("/api/auth/login", json("POST", { email, password }), { publico: true }),
  logout: () => req("/api/auth/logout", { method: "POST" }).catch(() => null),
  yo: () => req("/api/auth/me"),
  cambiarPassword: (actual, nueva) => req("/api/auth/cambiar-password", json("POST", { actual, nueva })),
  usuarios: () => req("/api/usuarios"),
  crearUsuario: (d) => req("/api/usuarios", json("POST", d)),
  actualizarUsuario: (id, d) => req(`/api/usuarios/${id}`, json("PATCH", d)),
  roles: () => req("/api/roles"),
  permisos: () => req("/api/permisos"),
  crearRol: (d) => req("/api/roles", json("POST", d)),
  actualizarRol: (id, d) => req(`/api/roles/${id}`, json("PATCH", d)),
  eliminarRol: (id) => req(`/api/roles/${id}`, { method: "DELETE" }),

  // Municipios (RF-01 a RF-03)
  municipios: (p) => req(`/api/municipios${qs(p)}`),
  crearMunicipio: (d) => req("/api/municipios", json("POST", d)),
  actualizarMunicipio: (id, d) => req(`/api/municipios/${id}`, json("PUT", d)),

  // Carga y validación (RF-04 a RF-12)
  crearCarga: (form) => req("/api/cargas", { method: "POST", body: form }),
  finalizarCarga: (id) => req(`/api/cargas/${id}/finalizar`, { method: "POST" }),
  cargas: (p) => req(`/api/cargas${qs(p)}`),
  revalidar: (id, directo = false) => req(`/api/cargas/${id}/revalidar${qs({ directo: directo || "" })}`, { method: "POST" }),
  rechazados: (p) => req(`/api/rechazados${qs(p)}`),
  rechazado: (id) => req(`/api/rechazados/${id}`),
  cfdis: (p) => req(`/api/cfdis${qs(p)}`),
  cfdi: (id) => req(`/api/cfdis/${id}`),
  descargarXml: (id, uuid) => descargar(`/api/cfdis/${id}/xml`, `${uuid}.xml`),

  // Padrones (RF-13 a RF-16)
  empleados: (p) => req(`/api/padron/empleados${qs(p)}`),
  proveedores: (p) => req(`/api/padron/proveedores${qs(p)}`),

  // Cruces de RFC (RF-17 a RF-20)
  cruces: (p) => req(`/api/cruces${qs(p)}`),
  crucesResumen: () => req("/api/cruces/resumen"),
  ejecutarCruces: () => req("/api/cruces/ejecutar", { method: "POST" }),
  revisarCruce: (id, estatus, nota) => req(`/api/cruces/${id}`, json("PATCH", { estatus, nota })),

  // Riesgo con IA (RF-21 a RF-24)
  riesgoResumen: () => req("/api/riesgo/resumen"),
  riesgoAnalizar: () => req("/api/riesgo/analizar", { method: "POST" }),
  riesgoCfdis: (p) => req(`/api/riesgo/cfdis${qs(p)}`),
  cargarLista69b: (form) => req("/api/riesgo/lista-69b", { method: "POST", body: form }),

  // Alertas (RF-25 a RF-27)
  alertas: (p) => req(`/api/alertas${qs(p)}`),
  alertasResumen: () => req("/api/alertas/resumen"),
  atenderAlerta: (id, estatus, nota) => req(`/api/alertas/${id}`, json("PATCH", { estatus, nota })),

  // Reportes (RF-28 a RF-31)
  crearReporte: (d) => req("/api/reportes", json("POST", d)),
  reportes: (p) => req(`/api/reportes${qs(p)}`),
  descargarReporte: (id, nombre) => descargar(`/api/reportes/${id}/descargar`, nombre),

  // Bitácora (RF-34 a RF-36)
  bitacora: (p) => req(`/api/bitacora${qs(p)}`),
  bitacoraModulos: () => req("/api/bitacora/modulos"),
  bitacoraResumen: () => req("/api/bitacora/resumen"),

  // Paneles de inicio (uno por perfil: admin, auditor, director)
  dashboard: (cual) => req(`/api/dashboard/${cual}`),

  // Resumen general y proceso completo
  resumen: () => req("/api/resumen"),
  actualizarTodo: () => req("/api/procesos/actualizar", { method: "POST" }),
};

export function useAsync(fn, deps = []) {
  const [estado, setEstado] = useState({ data: null, error: null, cargando: true });
  const [n, setN] = useState(0);
  useEffect(() => {
    let vivo = true;
    setEstado((s) => ({ ...s, cargando: true, error: null }));
    fn()
      .then((data) => vivo && setEstado({ data, error: null, cargando: false }))
      .catch((e) => vivo && setEstado({ data: null, error: e.message, cargando: false }));
    return () => { vivo = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, n]);
  return { ...estado, recargar: () => setN((x) => x + 1) };
}
