import { useState } from "react";
import { api } from "../api";
import { ROL_TEXTO, useAuth } from "../auth.jsx";
import { ErrorMsg } from "../components.jsx";

export default function Cuenta() {
  const { usuario } = useAuth();
  const [actual, setActual] = useState("");
  const [nueva, setNueva] = useState("");
  const [error, setError] = useState(null);
  const [listo, setListo] = useState(false);

  const enviar = async (e) => {
    e.preventDefault();
    setError(null);
    setListo(false);
    try {
      await api.cambiarPassword(actual, nueva);
      setActual("");
      setNueva("");
      setListo(true);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <>
      <h1>Mi cuenta</h1>
      <p className="suave">{usuario.nombre} · {usuario.email} · {ROL_TEXTO[usuario.rol]}</p>
      <form onSubmit={enviar} className="formulario">
        <label>Contraseña actual
          <input type="password" value={actual} onChange={(e) => setActual(e.target.value)} autoComplete="current-password" required />
        </label>
        <label>Nueva contraseña (mínimo 8 caracteres)
          <input type="password" value={nueva} onChange={(e) => setNueva(e.target.value)} minLength={8} autoComplete="new-password" required />
        </label>
        {error && <ErrorMsg mensaje={error} />}
        {listo && <p role="status">Contraseña actualizada.</p>}
        <button className="btn">Cambiar contraseña</button>
      </form>
    </>
  );
}
