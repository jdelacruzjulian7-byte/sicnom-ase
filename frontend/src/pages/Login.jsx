import { useState } from "react";
import { useAuth } from "../auth.jsx";

export default function Login() {
  const { entrar } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [enviando, setEnviando] = useState(false);

  const enviar = async (e) => {
    e.preventDefault();
    setError(null);
    setEnviando(true);
    try {
      await entrar(email, password);
    } catch (err) {
      setError(err.message);
      setEnviando(false);
    }
  };

  return (
    <div className="acceso">
      <form onSubmit={enviar} className="formulario acceso-caja">
        <div className="marca marca-oscura">
          <strong>SICNOM-ASE</strong>
          <span>Validación y cruce de nóminas municipales</span>
        </div>
        <label>Correo
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required autoFocus />
        </label>
        <label>Contraseña
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </label>
        {error && <p className="aviso aviso-error" role="alert">{error}</p>}
        <button className="btn" disabled={enviando}>{enviando ? "Entrando…" : "Iniciar sesión"}</button>
      </form>
    </div>
  );
}
