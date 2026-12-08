import { useState } from "react";
import { api, useAsync } from "../api";
import { useAuth } from "../auth.jsx";
import { Cargando, ErrorMsg, Vacio } from "../components.jsx";

import { ROL_TEXTO as ROL } from "../auth.jsx";
const VACIO = { nombre: "", email: "", rol: "auditor", password: "" };

export default function Usuarios() {
  const { usuario: yo } = useAuth();
  const { data, error, cargando, recargar } = useAsync(() => api.usuarios());
  const [form, setForm] = useState(VACIO);
  const [fallo, setFallo] = useState(null);
  const [reset, setReset] = useState(null); // { id, password }
  const [aviso, setAviso] = useState(null);

  const campo = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const crear = async (e) => {
    e.preventDefault();
    setFallo(null);
    setAviso(null);
    try {
      await api.crearUsuario(form);
      setAviso(`Usuario ${form.email} creado.`);
      setForm(VACIO);
      recargar();
    } catch (err) {
      setFallo(err.message);
    }
  };

  const cambiar = async (id, cambios, mensaje) => {
    setFallo(null);
    setAviso(null);
    try {
      await api.actualizarUsuario(id, cambios);
      if (mensaje) setAviso(mensaje);
      recargar();
    } catch (err) {
      setFallo(err.message);
    }
  };

  const guardarPassword = async (e) => {
    e.preventDefault();
    await cambiar(reset.id, { password: reset.password }, "Contraseña actualizada.");
    setReset(null);
  };

  return (
    <>
      <h1>Usuarios</h1>
      <form onSubmit={crear} className="formulario en-linea">
        <label>Nombre<input value={form.nombre} onChange={campo("nombre")} required /></label>
        <label>Correo<input type="email" value={form.email} onChange={campo("email")} required /></label>
        <label>Rol
          <select value={form.rol} onChange={campo("rol")}>
            <option value="auditor">Auditor</option>
            <option value="consulta">Consulta (Director de Auditoría)</option>
            <option value="admin">Administrador</option>
          </select>
        </label>
        <label>Contraseña inicial
          <input type="password" value={form.password} onChange={campo("password")} minLength={8} autoComplete="new-password" required />
        </label>
        <button className="btn">Crear usuario</button>
      </form>
      {fallo && <ErrorMsg mensaje={fallo} />}
      {aviso && <p role="status">{aviso}</p>}

      {reset && (
        <form onSubmit={guardarPassword} className="formulario en-linea">
          <label>Nueva contraseña
            <input type="password" value={reset.password} onChange={(e) => setReset({ ...reset, password: e.target.value })}
                   minLength={8} autoComplete="new-password" required autoFocus />
          </label>
          <button className="btn">Guardar contraseña</button>
          <button type="button" className="btn btn-sec" onClick={() => setReset(null)}>Cancelar</button>
        </form>
      )}

      {cargando && <Cargando />}
      {error && <ErrorMsg mensaje={error} onReintentar={recargar} />}
      {data && data.length === 0 && <Vacio>No hay usuarios.</Vacio>}
      {data && data.length > 0 && (
        <div className="tabla-wrap">
          <table>
            <thead><tr><th>Nombre</th><th>Correo</th><th>Rol</th><th>Estado</th><th>Acciones</th></tr></thead>
            <tbody>
              {data.map((u) => (
                <tr key={u.id}>
                  <td>{u.nombre}</td>
                  <td>{u.email}</td>
                  <td>{ROL[u.rol]}</td>
                  <td>{u.activo ? "Activo" : "Desactivado"}</td>
                  <td className="acciones">
                    <button className="btn btn-sec" onClick={() => setReset({ id: u.id, password: "" })}>Cambiar contraseña</button>
                    {u.id !== yo.id && (
                      <>
                        <select aria-label={`Perfil de ${u.nombre}`} value={u.rol}
                                onChange={(e) => cambiar(u.id, { rol: e.target.value }, "Perfil actualizado.")}>
                          <option value="admin">Administrador</option>
                          <option value="auditor">Auditor</option>
                          <option value="consulta">Consulta</option>
                        </select>
                        <button className="btn btn-sec"
                                onClick={() => cambiar(u.id, { activo: !u.activo }, u.activo ? "Usuario desactivado." : "Usuario activado.")}>
                          {u.activo ? "Desactivar" : "Activar"}
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
