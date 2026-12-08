import { createContext, useContext, useEffect, useState } from "react";
import { api, sesion } from "./api";

const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);

// Perfiles de sistema. Los roles adicionales se administran desde «Roles y permisos».
export const ROL_TEXTO = { admin: "Administrador", auditor: "Auditor", consulta: "Director de Auditoría" };
export const nombreRol = (u) => u?.rol_nombre || ROL_TEXTO[u?.rol] || u?.rol || "";

export function AuthProvider({ children }) {
  const [usuario, setUsuario] = useState(null);
  const [verificando, setVerificando] = useState(Boolean(sesion.token()));

  useEffect(() => {
    sesion.alExpirar(() => setUsuario(null));
    if (sesion.token()) {
      api.yo().then(setUsuario).catch(() => sesion.borrar()).finally(() => setVerificando(false));
    }
  }, []);

  const entrar = async (email, password) => {
    const r = await api.login(email, password);
    sesion.guardar(r.token);
    setUsuario(r.usuario);
  };
  const salir = async () => {
    await api.logout();
    sesion.borrar();
    setUsuario(null);
  };

  const rol = usuario?.rol;
  const permisos = usuario?.permisos || [];
  const puede = (clave) => rol === "admin" || permisos.includes(clave);
  return (
    <Ctx.Provider value={{ usuario, verificando, entrar, salir, permisos, puede,
                           esAdmin: rol === "admin", esConsulta: rol === "consulta",
                           puedeEscribir: puede("cargar"), puedeAtender: puede("alertas_atender"),
                           puedeReportes: puede("reportes"), puedeProcesos: puede("procesos") }}>
      {children}
    </Ctx.Provider>
  );
}
