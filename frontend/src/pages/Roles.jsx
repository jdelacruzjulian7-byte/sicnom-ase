import { useState } from "react";
import { api, useAsync } from "../api";
import { Aviso, Cargando, ErrorMsg, Vacio } from "../components.jsx";

const VACIO = { clave: "", nombre: "", descripcion: "", permisos: [] };

const porModulo = (permisos) => {
  const grupos = {};
  permisos.forEach((p) => { (grupos[p.modulo] ||= []).push(p); });
  return grupos;
};

export default function Roles() {
  const roles = useAsync(() => api.roles());
  const permisos = useAsync(() => api.permisos());
  const [form, setForm] = useState(VACIO);
  const [editando, setEditando] = useState(null); // { id, nombre, descripcion, permisos }
  const [error, setError] = useState(null);
  const [aviso, setAviso] = useState(null);

  const grupos = porModulo(permisos.data || []);

  const alternar = (lista, clave) => lista.includes(clave) ? lista.filter((c) => c !== clave) : [...lista, clave];

  const crear = async (e) => {
    e.preventDefault();
    setError(null); setAviso(null);
    try {
      await api.crearRol(form);
      setAviso(`Rol «${form.nombre}» creado.`);
      setForm(VACIO);
      roles.recargar();
    } catch (err) { setError(err.message); }
  };

  const guardar = async (e) => {
    e.preventDefault();
    setError(null); setAviso(null);
    try {
      await api.actualizarRol(editando.id, { nombre: editando.nombre, descripcion: editando.descripcion, permisos: editando.permisos });
      setAviso("Permisos actualizados.");
      setEditando(null);
      roles.recargar();
    } catch (err) { setError(err.message); }
  };

  const eliminar = async (r) => {
    if (!window.confirm(`¿Eliminar el rol «${r.nombre}»?`)) return;
    setError(null); setAviso(null);
    try {
      await api.eliminarRol(r.id);
      setAviso("Rol eliminado.");
      roles.recargar();
    } catch (err) { setError(err.message); }
  };

  const SelectorPermisos = ({ valor, onCambiar }) => (
    <div className="permisos-grid">
      {Object.entries(grupos).map(([modulo, lista]) => (
        <fieldset key={modulo} className="permisos-grupo">
          <legend>{modulo}</legend>
          {lista.map((p) => (
            <label key={p.clave} className="opcion" title={p.descripcion || ""}>
              <input type="checkbox" checked={valor.includes(p.clave)} onChange={() => onCambiar(alternar(valor, p.clave))} />
              {p.nombre}
            </label>
          ))}
        </fieldset>
      ))}
    </div>
  );

  return (
    <>
      <h1>Roles y permisos</h1>
      <p className="suave">El administrador conserva acceso total. Aquí puedes crear perfiles adicionales y definir exactamente qué puede hacer cada uno.</p>

      {error && <ErrorMsg mensaje={error} />}
      <Aviso>{aviso}</Aviso>

      {!editando && (
        <section>
          <h2>Crear un rol</h2>
          <form onSubmit={crear} className="formulario en-linea">
            <label>Clave<input value={form.clave} onChange={(e) => setForm({ ...form, clave: e.target.value.toLowerCase() })} placeholder="ej. enlace_municipal" required /></label>
            <label>Nombre<input value={form.nombre} onChange={(e) => setForm({ ...form, nombre: e.target.value })} required /></label>
            <label>Descripción<input value={form.descripcion} onChange={(e) => setForm({ ...form, descripcion: e.target.value })} maxLength={300} /></label>
            <button className="btn">Crear rol</button>
          </form>
          <SelectorPermisos valor={form.permisos} onCambiar={(p) => setForm({ ...form, permisos: p })} />
        </section>
      )}

      {editando && (
        <section>
          <h2>Editar rol: {editando.nombre}</h2>
          <form onSubmit={guardar} className="formulario">
            <label>Nombre<input value={editando.nombre} onChange={(e) => setEditando({ ...editando, nombre: e.target.value })} required /></label>
            <label>Descripción<input value={editando.descripcion || ""} onChange={(e) => setEditando({ ...editando, descripcion: e.target.value })} maxLength={300} /></label>
            <SelectorPermisos valor={editando.permisos} onCambiar={(p) => setEditando({ ...editando, permisos: p })} />
            <div className="acciones">
              <button className="btn">Guardar permisos</button>
              <button type="button" className="btn btn-sec" onClick={() => setEditando(null)}>Cancelar</button>
            </div>
          </form>
        </section>
      )}

      <section>
        <h2>Roles del sistema</h2>
        {roles.cargando && <Cargando />}
        {roles.error && <ErrorMsg mensaje={roles.error} onReintentar={roles.recargar} />}
        {roles.data && roles.data.length === 0 && <Vacio>No hay roles.</Vacio>}
        {roles.data && roles.data.length > 0 && (
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Rol</th><th>Clave</th><th>Permisos</th><th className="num">Usuarios</th><th>Acciones</th></tr></thead>
              <tbody>
                {roles.data.map((r) => (
                  <tr key={r.id}>
                    <td><strong>{r.nombre}</strong>{r.es_sistema && <span className="chip chip-neutro">Sistema</span>}<br /><span className="suave">{r.descripcion}</span></td>
                    <td className="mono">{r.clave}</td>
                    <td className="celda-larga">{r.protegido ? "Acceso total" : r.permisos.length ? r.permisos.join(", ") : "Sin permisos"}</td>
                    <td className="num">{r.usuarios}</td>
                    <td className="acciones">
                      {!r.protegido && <button className="btn btn-sec" onClick={() => setEditando({ ...r, permisos: [...r.permisos] })}>Editar permisos</button>}
                      {!r.es_sistema && <button className="btn btn-sec" onClick={() => eliminar(r)}>Eliminar</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
