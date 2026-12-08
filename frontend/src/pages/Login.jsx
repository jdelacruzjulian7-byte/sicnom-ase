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
      <div className="acceso-panel">
        <div className="acceso-logos">
          <img src="/logoASE.png" alt="Auditoría Superior del Estado de Guerrero" />
          <img src="/logoLegislatura.png" alt="LXIV Legislatura del H. Congreso del Estado de Guerrero" />
          <img src="/logoCalidad.png" alt="Certificación IMNC ISO 9001:2015" />
        </div>
        <div className="acceso-presentacion">
          <span className="eyebrow">Gobierno del Estado de Guerrero</span>
          <h1>Auditoría Superior<br />del Estado</h1>
          <p>Sistema de Validación y Cruce de Nóminas Municipales</p>
          <div className="sello">SICNOM-ASE</div>
        </div>
      </div>
      <form onSubmit={enviar} className="formulario acceso-caja">
        <div className="marca marca-oscura">
          <strong>Iniciar sesión</strong>
          <span>Acceso institucional · SICNOM-ASE</span>
        </div>
        <label>Correo institucional
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required autoFocus />
        </label>
        <label>Contraseña
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </label>
        {error && <p className="aviso aviso-error" role="alert">{error}</p>}
        <button className="btn" disabled={enviando}>{enviando ? "Entrando…" : "Iniciar sesión"}</button>
        <p className="acceso-pie">Avenida Lázaro Cárdenas #45, Col. Loma Bonita, Chilpancingo, Guerrero.</p>
      </form>
    </div>
  );
}
