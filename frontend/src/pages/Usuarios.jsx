import { useMemo, useState } from "react";
import { api, useAsync } from "../api";
import { useAuth } from "../auth.jsx";
import { Aviso, Cargando, ErrorMsg, Vacio } from "../components.jsx";

const VACIO = { nombre: "", email: "", rol: "auditor", password: "", municipios_ids: [] };

function SelectorMunicipios({ municipios, valor, onCambiar }) {
  const [busqueda, setBusqueda] = useState("");
  const [region, setRegion] = useState("");
  const regiones = useMemo(() => [...new Set(municipios.map((m) => m.region).filter(Boolean))].sort(), [municipios]);
  const lista = municipios.filter((m) =>
    m.nombre.toLowerCase().includes(busqueda.toLowerCase()) && (!region || m.region === region));

  const alternar = (id) => onCambiar(valor.includes(id) ? valor.filter((x) => x !== id) : [...valor, id]);
  return (
    <div className="selector-municipios">
      <div className="selector-controles">
        <input placeholder="Buscar municipio…" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
        <select value={region} onChange={(e) => setRegion(e.target.value)}>
          <option value="">Todas las regiones</option>
          {regiones.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
        <button type="button" className="btn btn-sec" onClick={() => onCambiar([...new Set([...valor, ...lista.map((m) => m.id)])])}>Seleccionar visibles</button>
        <button type="button" className="btn btn-sec" onClick={() => onCambiar([])}>Limpiar</button>
      </div>
      <p className="suave">{valor.length} municipio{valor.length === 1 ? "" : "s"} asignado{valor.length === 1 ? "" : "s"}.</p>
      <div className="municipios-grid">
        {lista.map((m) => (
          <label key={m.id} className="opcion">
            <input type="checkbox" checked={valor.includes(m.id)} onChange={() => alternar(m.id)} />
            <span>{m.nombre}<small>{m.region || "Sin región"}</small></span>
          </label>
        ))}
        {lista.length === 0 && <p className="suave">No hay municipios que coincidan.</p>}
      </div>
    </div>
  );
}

function nombreMunicipios(u, municipios) {
  const nombres = new Map(municipios.map((m) => [m.id, m.nombre]));
  return (u.municipios_ids || []).map((id) => nombres.get(id) || id).join(", ");
}

export default function Usuarios() {
  const { usuario: yo } = useAuth();
  const { data, error, cargando, recargar } = useAsync(() => api.usuarios());
  const roles = useAsync(() => api.roles());
  const municipios = useAsync(() => api.municipios());
  const [form, setForm] = useState(VACIO);
  const [editar, setEditar] = useState(null); // { ...usuario, password: "" }
  const [reset, setReset] = useState(null);
  const [fallo, setFallo] = useState(null);
  const [aviso, setAviso] = useState(null);

  const campo = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const listaRoles = roles.data || [];
  const listaMunicipios = municipios.data || [];
  const requiereMunicipios = (clave) => clave !== "admin" && clave !== "auditor";

  const crear = async (e) => {
    e.preventDefault();
    setFallo(null); setAviso(null);
    try {
      await api.crearUsuario(form);
      setAviso(`Usuario ${form.email} creado.`);
      setForm(VACIO);
      recargar();
    } catch (err) { setFallo(err.message); }
  };

  const guardarEdicion = async (e) => {
    e.preventDefault();
    setFallo(null); setAviso(null);
    try {
      await api.actualizarUsuario(editar.id, {
        nombre: editar.nombre, rol: editar.rol, activo: editar.activo, municipios_ids: editar.municipios_ids,
      });
      setAviso("Usuario actualizado.");
      setEditar(null);
      recargar();
    } catch (err) { setFallo(err.message); }
  };

  const cambiar = async (id, cambios, mensaje) => {
    setFallo(null); setAviso(null);
    try {
      await api.actualizarUsuario(id, cambios);
      if (mensaje) setAviso(mensaje);
      recargar();
    } catch (err) { setFallo(err.message); }
  };

  const guardarPassword = async (e) => {
    e.preventDefault();
    await cambiar(reset.id, { password: reset.password }, "Contraseña actualizada.");
    setReset(null);
  };

  if (roles.cargando || municipios.cargando) return <Cargando />;
  if (roles.error || municipios.error) {
    return <ErrorMsg mensaje={roles.error || municipios.error} onReintentar={() => { roles.recargar(); municipios.recargar(); }} />;
  }

  return (
    <>
      <h1>Usuarios</h1>
      <p className="suave">Administra los perfiles del personal. A los Directores de Auditoría asígnales uno o varios municipios: solo verán la información de esos municipios.</p>

      <form onSubmit={crear} className="formulario en-linea">
        <label>Nombre<input value={form.nombre} onChange={campo("nombre")} required /></label>
        <label>Correo<input type="email" value={form.email} onChange={campo("email")} required /></label>
        <label>Rol
          <select value={form.rol} onChange={campo("rol")}>
            {listaRoles.map((r) => <option key={r.clave} value={r.clave}>{r.nombre}</option>)}
          </select>
        </label>
        <label>Contraseña inicial
          <input type="password" value={form.password} onChange={campo("password")} minLength={8} autoComplete="new-password" required />
        </label>
        <button className="btn">Crear usuario</button>
      </form>

      {requiereMunicipios(form.rol) && (
        <section>
          <h2>Municipios a cargo de este perfil</h2>
          <SelectorMunicipios municipios={listaMunicipios} valor={form.municipios_ids}
                              onCambiar={(ids) => setForm({ ...form, municipios_ids: ids })} />
        </section>
      )}

      {fallo && <ErrorMsg mensaje={fallo} />}
      <Aviso>{aviso}</Aviso>

      {editar && (
        <section className="resultado">
          <h2>Editar usuario: {editar.nombre}</h2>
          <form onSubmit={guardarEdicion} className="formulario">
            <label>Nombre<input value={editar.nombre} onChange={(e) => setEditar({ ...editar, nombre: e.target.value })} required /></label>
            <label>Rol
              <select value={editar.rol} onChange={(e) => setEditar({ ...editar, rol: e.target.value })}>
                {listaRoles.map((r) => <option key={r.clave} value={r.clave}>{r.nombre}</option>)}
              </select>
            </label>
            <label className="opcion">
              <input type="checkbox" checked={editar.activo} onChange={(e) => setEditar({ ...editar, activo: e.target.checked })} />
              Usuario activo
            </label>
            {requiereMunicipios(editar.rol) && (
              <>
                <h3>Municipios asignados</h3>
                <SelectorMunicipios municipios={listaMunicipios} valor={editar.municipios_ids || []}
                                    onCambiar={(ids) => setEditar({ ...editar, municipios_ids: ids })} />
              </>
            )}
            <div className="acciones">
              <button className="btn">Guardar cambios</button>
              <button type="button" className="btn btn-sec" onClick={() => setEditar(null)}>Cancelar</button>
            </div>
          </form>
        </section>
      )}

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
            <thead><tr><th>Nombre</th><th>Correo</th><th>Rol</th><th>Municipios</th><th>Estado</th><th>Acciones</th></tr></thead>
            <tbody>
              {data.map((u) => (
                <tr key={u.id}>
                  <td>{u.nombre}</td>
                  <td>{u.email}</td>
                  <td>{u.rol_nombre}</td>
                  <td className="celda-larga">
                    {u.rol === "admin" || u.rol === "auditor" ? "Todos" : (u.municipios_ids?.length ? nombreMunicipios(u, listaMunicipios) : "Sin asignar")}
                  </td>
                  <td>{u.activo ? "Activo" : "Desactivado"}</td>
                  <td className="acciones">
                    <button className="btn btn-sec" onClick={() => setReset({ id: u.id, password: "" })}>Cambiar contraseña</button>
                    {u.id !== yo.id && (
                      <>
                        <button className="btn btn-sec"
                                onClick={() => setEditar({ ...u, activo: u.activo, municipios_ids: [...(u.municipios_ids || [])] })}>
                          Editar
                        </button>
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
