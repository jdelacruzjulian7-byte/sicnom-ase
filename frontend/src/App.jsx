import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { api } from "./api";
import { nombreRol, useAuth } from "./auth.jsx";
import { Cargando } from "./components.jsx";
import Inicio from "./pages/inicio/Inicio.jsx";
import Cargar from "./pages/Cargar.jsx";
import Cargas from "./pages/Cargas.jsx";
import Comprobantes from "./pages/Comprobantes.jsx";
import Comprobante from "./pages/Comprobante.jsx";
import Padrones from "./pages/Padrones.jsx";
import Cruces from "./pages/Cruces.jsx";
import Alertas from "./pages/Alertas.jsx";
import RiesgoPage from "./pages/Riesgo.jsx";
import Reportes from "./pages/Reportes.jsx";
import Municipios from "./pages/Municipios.jsx";
import Bitacora from "./pages/Bitacora.jsx";
import Usuarios from "./pages/Usuarios.jsx";
import Roles from "./pages/Roles.jsx";
import Cuenta from "./pages/Cuenta.jsx";
import Login from "./pages/Login.jsx";

// [ruta, texto, permiso requerido (omitido = todos), insignia]
const NAV = [
  ["/", "Inicio"],
  ["/cargar", "Cargar comprobantes", "cargar"],
  ["/cargas", "Cargas y XML rechazados", "comprobantes_ver"],
  ["/comprobantes", "Comprobantes", "comprobantes_ver"],
  ["/padrones", "Empleados y proveedores", "padrones_ver"],
  ["/cruces", "Cruces de RFC", "cruces"],
  ["/alertas", "Alertas", "alertas_ver", "alertas"],
  ["/riesgo", "Análisis de riesgo", "riesgo_ver"],
  ["/reportes", "Reportes", "reportes"],
  ["/municipios", "Municipios", "municipios_ver"],
  ["/bitacora", "Bitácora", "bitacora_ver"],
  ["/usuarios", "Usuarios", "usuarios_admin"],
  ["/roles", "Roles y permisos", "roles_admin"],
];

function useInsignias(rol, puede) {
  const [n, setN] = useState({ alertas: 0, accesos: 0 });
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let vivo = true;
    const cargar = () => {
      if (puede("alertas_ver")) api.alertasResumen().then((r) => vivo && setN((x) => ({ ...x, alertas: r.pendientes }))).catch(() => {});
      if (puede("usuarios_admin")) api.bitacoraResumen().then((r) => vivo && setN((x) => ({ ...x, accesos: r.denegados_24h }))).catch(() => {});
    };
    cargar();
    const t = setInterval(cargar, 60000);
    return () => { vivo = false; clearInterval(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rol, version]);
  return [n, () => setVersion((v) => v + 1)];
}

function Logos({ compacto = false }) {
  return (
    <div className={compacto ? "logos logos-compactos" : "logos"}>
      <img src="/logoASE.png" alt="Auditoría Superior del Estado de Guerrero" className="logo-ase" />
      <img src="/logoLegislatura.png" alt="LXIV Legislatura del H. Congreso del Estado de Guerrero" className="logo-legislatura" />
      <img src="/logoCalidad.png" alt="Certificación IMNC ISO 9001:2015" className="logo-calidad" />
    </div>
  );
}

export default function App() {
  const { usuario, verificando, salir, puede } = useAuth();
  const [insignias, refrescarInsignias] = useInsignias(usuario?.rol, puede);

  if (verificando) return <Cargando />;
  if (!usuario) return <Login />;

  // El auditor solo trabaja en carga, cruces y alertas (solo lectura).
  const OCULTO_AUDITOR = new Set(["/cargas", "/comprobantes", "/padrones", "/riesgo", "/reportes",
                                  "/municipios", "/bitacora", "/usuarios", "/roles"]);
  const nav = NAV.filter(([, , permiso]) => !permiso || puede(permiso))
    .filter(([ruta]) => usuario.rol !== "auditor" || !OCULTO_AUDITOR.has(ruta));

  return (
    <div className="shell">
      <aside className="lateral">
        <div className="marca">
          <Logos />
          <strong>SICNOM-ASE</strong>
          <span>Validación y cruce de nóminas municipales</span>
        </div>
        <nav aria-label="Principal">
          {nav.map(([ruta, texto, , insignia]) => (
            <NavLink key={ruta} to={ruta} end={ruta === "/"}>
              <span>{texto}</span>
              {insignia && insignias[insignia] > 0 && (
                <span className="insignia" aria-label={`${insignias[insignia]} pendientes`}>{insignias[insignia]}</span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="sesion">
          <p>{usuario.nombre}<br /><span>{nombreRol(usuario)}</span></p>
          <NavLink to="/cuenta">Mi cuenta</NavLink>
          <button onClick={salir}>Cerrar sesión</button>
        </div>
      </aside>
      <main className="contenido">
        <header className="encabezado-institucional">
          <div className="encabezado-texto">
            <span className="eyebrow">Auditoría Superior del Estado de Guerrero</span>
            <strong>Sistema de Validación y Cruce de Nóminas Municipales</strong>
          </div>
          <Logos compacto />
          <div className="encabezado-usuario">
            <span>{usuario.nombre}</span>
            <small>{nombreRol(usuario)}</small>
          </div>
        </header>
        <div className="pagina">
          <Routes>
            <Route path="/" element={<Inicio />} />
            {puede("cargar") && <Route path="/cargar" element={<Cargar />} />}
            {puede("comprobantes_ver") && <Route path="/cargas" element={<Cargas />} />}
            <Route path="/comprobantes" element={<Comprobantes />} />
            <Route path="/comprobantes/:id" element={<Comprobante />} />
            <Route path="/padrones" element={<Padrones />} />
            <Route path="/cruces" element={<Cruces />} />
            <Route path="/alertas" element={<Alertas alAtender={refrescarInsignias} />} />
            <Route path="/riesgo" element={<RiesgoPage />} />
            {puede("reportes") && <Route path="/reportes" element={<Reportes />} />}
            <Route path="/municipios" element={<Municipios />} />
            {puede("bitacora_ver") && <Route path="/bitacora" element={<Bitacora />} />}
            {puede("usuarios_admin") && <Route path="/usuarios" element={<Usuarios />} />}
            {puede("roles_admin") && <Route path="/roles" element={<Roles />} />}
            <Route path="/cuenta" element={<Cuenta />} />
            <Route path="*" element={<p className="aviso">Esa página no existe o tu perfil no tiene acceso a ella.</p>} />
          </Routes>
        </div>
      </main>
    </div>
  );
}
