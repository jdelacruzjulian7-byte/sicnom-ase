import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { api } from "./api";
import { ROL_TEXTO, useAuth } from "./auth.jsx";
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
import Cuenta from "./pages/Cuenta.jsx";
import Login from "./pages/Login.jsx";

// [ruta, texto, perfiles con acceso (omitido = todos), insignia]
const NAV = [
  ["/", "Inicio"],
  ["/cargar", "Cargar comprobantes", ["admin", "auditor"]],
  ["/cargas", "Cargas y XML rechazados"],
  ["/comprobantes", "Comprobantes"],
  ["/padrones", "Empleados y proveedores"],
  ["/cruces", "Cruces de RFC"],
  ["/alertas", "Alertas", null, "alertas"],
  ["/riesgo", "Análisis de riesgo"],
  ["/reportes", "Reportes"],
  ["/municipios", "Municipios"],
  ["/bitacora", "Bitácora", ["admin", "consulta"], "accesos"],
  ["/usuarios", "Usuarios", ["admin"]],
];

function useInsignias(rol) {
  const [n, setN] = useState({ alertas: 0, accesos: 0 });
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let vivo = true;
    const cargar = () => {
      api.alertasResumen().then((r) => vivo && setN((x) => ({ ...x, alertas: r.pendientes }))).catch(() => {});
      if (rol === "admin") api.bitacoraResumen().then((r) => vivo && setN((x) => ({ ...x, accesos: r.denegados_24h }))).catch(() => {});
    };
    cargar();
    const t = setInterval(cargar, 60000);
    return () => { vivo = false; clearInterval(t); };
  }, [rol, version]);
  return [n, () => setVersion((v) => v + 1)];
}

export default function App() {
  const { usuario, verificando, salir } = useAuth();
  const [insignias, refrescarInsignias] = useInsignias(usuario?.rol);

  if (verificando) return <Cargando />;
  if (!usuario) return <Login />;

  return (
    <div className="shell">
      <aside className="lateral">
        <div className="marca">
          <strong>SICNOM-ASE</strong>
          <span>Validación de nóminas municipales</span>
        </div>
        <nav aria-label="Principal">
          {NAV.filter(([, , perfiles]) => !perfiles || perfiles.includes(usuario.rol)).map(([ruta, texto, , insignia]) => (
            <NavLink key={ruta} to={ruta} end={ruta === "/"}>
              {texto}
              {insignia && insignias[insignia] > 0 && (
                <span className="insignia" aria-label={`${insignias[insignia]} pendientes`}>{insignias[insignia]}</span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="sesion">
          <p>{usuario.nombre}<br /><span>{ROL_TEXTO[usuario.rol]}</span></p>
          <NavLink to="/cuenta">Mi cuenta</NavLink>
          <button onClick={salir}>Cerrar sesión</button>
        </div>
      </aside>
      <main className="contenido">
        <Routes>
          <Route path="/" element={<Inicio />} />
          {["admin", "auditor"].includes(usuario.rol) && <Route path="/cargar" element={<Cargar />} />}
          <Route path="/cargas" element={<Cargas />} />
          <Route path="/comprobantes" element={<Comprobantes />} />
          <Route path="/comprobantes/:id" element={<Comprobante />} />
          <Route path="/padrones" element={<Padrones />} />
          <Route path="/cruces" element={<Cruces />} />
          <Route path="/alertas" element={<Alertas alAtender={refrescarInsignias} />} />
          <Route path="/riesgo" element={<RiesgoPage />} />
          <Route path="/reportes" element={<Reportes />} />
          <Route path="/municipios" element={<Municipios />} />
          {["admin", "consulta"].includes(usuario.rol) && <Route path="/bitacora" element={<Bitacora />} />}
          {usuario.rol === "admin" && <Route path="/usuarios" element={<Usuarios />} />}
          <Route path="/cuenta" element={<Cuenta />} />
          <Route path="*" element={<p className="aviso">Esa página no existe o tu perfil no tiene acceso a ella.</p>} />
        </Routes>
      </main>
    </div>
  );
}
