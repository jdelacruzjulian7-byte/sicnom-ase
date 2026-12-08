import { createContext, useContext, useEffect, useState } from "react";
import { api, sesion } from "./api";

const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);

// Perfiles del modelado (PROC-08): administrador, auditor y consulta (Director de Auditoría)
export const ROL_TEXTO = { admin: "Administrador", auditor: "Auditor", consulta: "Consulta (Director de Auditoría)" };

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
  return (
    <Ctx.Provider value={{ usuario, verificando, entrar, salir, esAdmin: rol === "admin",
                           puedeEscribir: rol === "admin" || rol === "auditor", esConsulta: rol === "consulta" }}>
      {children}
    </Ctx.Provider>
  );
}
