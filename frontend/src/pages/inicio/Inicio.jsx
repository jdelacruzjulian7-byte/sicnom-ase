import { useAuth } from "../../auth.jsx";
import PanelAdmin from "./PanelAdmin.jsx";
import PanelAuditor from "./PanelAuditor.jsx";
import PanelDirector from "./PanelDirector.jsx";

// Cada perfil tiene su propio panel de inicio: ninguno ve los datos o acciones de otro.
export default function Inicio() {
  const { usuario } = useAuth();
  if (usuario.rol === "admin") return <PanelAdmin />;
  if (usuario.rol === "auditor") return <PanelAuditor />;
  return <PanelDirector />;
}
