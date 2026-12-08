import { Link } from "react-router-dom";
import { nombreRol, useAuth } from "../../auth.jsx";
import PanelAdmin from "./PanelAdmin.jsx";
import PanelAuditor from "./PanelAuditor.jsx";
import PanelDirector from "./PanelDirector.jsx";

const ACCESOS = [
  ["/cargar", "Cargar comprobantes", "cargar"],
  ["/cargas", "Cargas y XML rechazados", "comprobantes_ver"],
  ["/comprobantes", "Comprobantes", "comprobantes_ver"],
  ["/padrones", "Empleados y proveedores", "padrones_ver"],
  ["/cruces", "Cruces de RFC", "cruces"],
  ["/alertas", "Alertas", "alertas_ver"],
  ["/riesgo", "Análisis de riesgo", "riesgo_ver"],
  ["/reportes", "Reportes", "reportes"],
  ["/municipios", "Municipios", "municipios_ver"],
  ["/bitacora", "Bitácora", "bitacora_ver"],
  ["/usuarios", "Usuarios", "usuarios_admin"],
  ["/roles", "Roles y permisos", "roles_admin"],
];

function PanelPersonalizado() {
  const { usuario, puede } = useAuth();
  const accesos = ACCESOS.filter(([, , permiso]) => puede(permiso));
  return (
    <>
      <h1>Bienvenido, {usuario.nombre}</h1>
      <p className="suave">Perfil: {nombreRol(usuario)}. Estos son los módulos habilitados para tu rol.</p>
      <div className="tarjetas">
        {accesos.map(([ruta, texto]) => (
          <Link key={ruta} to={ruta} className="tarjeta tarjeta-enlace">
            <span className="tarjeta-etiqueta">Módulo</span>
            <strong className="tarjeta-valor">{texto}</strong>
          </Link>
        ))}
      </div>
    </>
  );
}

// Cada perfil tiene su propio panel de inicio: ninguno ve los datos o acciones de otro.
export default function Inicio() {
  const { usuario, puede } = useAuth();
  if (usuario.rol === "admin") return <PanelAdmin />;
  if (usuario.rol === "auditor") return <PanelAuditor />;
  if (usuario.rol === "consulta" || puede("reportes") || puede("alertas_atender")) return <PanelDirector />;
  return <PanelPersonalizado />;
}
