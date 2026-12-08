import { useState } from "react";
import { api, useAsync } from "../api";
import { useAuth } from "../auth.jsx";
import { Cargando, ErrorMsg, Vacio } from "../components.jsx";

const REGIONES = ["Acapulco", "Centro", "Costa Chica", "Costa Grande", "Montaña", "Norte", "Tierra Caliente"];
const VACIO = { nombre: "", rfc: "", clave_inegi: "", region: "", estatus: "activo" };

function Formulario({ valor, onCambiar, onEnviar, onCancelar, texto }) {
  const campo = (k) => (e) => onCambiar({ ...valor, [k]: k === "rfc" ? e.target.value.toUpperCase() : e.target.value });
  return (
    <form onSubmit={onEnviar} className="formulario en-linea">
      <label>Nombre<input value={valor.nombre} onChange={campo("nombre")} required /></label>
      <label>Clave INEGI<input value={valor.clave_inegi} onChange={campo("clave_inegi")} inputMode="numeric" maxLength={10} /></label>
      <label>Región
        <select value={valor.region} onChange={campo("region")}>
          <option value="">Sin región</option>
          {REGIONES.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
      </label>
      <label>RFC del municipio<input value={valor.rfc} onChange={campo("rfc")} maxLength={13} /></label>
      <label>Estatus
        <select value={valor.estatus} onChange={campo("estatus")}><option value="activo">Activo</option><option value="inactivo">Inactivo</option></select>
      </label>
      <button className="btn">{texto}</button>
      {onCancelar && <button type="button" className="btn btn-sec" onClick={onCancelar}>Cancelar</button>}
    </form>
  );
}

export default function Municipios() {
  const { esAdmin } = useAuth();
  const { data, error, cargando, recargar } = useAsync(() => api.municipios());
  const [nuevo, setNuevo] = useState(VACIO);
  const [editando, setEditando] = useState(null);
  const [fallo, setFallo] = useState(null);
  const [busqueda, setBusqueda] = useState("");
  const [region, setRegion] = useState("");

  const limpio = (m) => ({ nombre: m.nombre.trim(), rfc: m.rfc.trim() || null, clave_inegi: m.clave_inegi.trim() || null,
                           region: m.region || null, estatus: m.estatus });
  const guardar = (accion, despues) => async (e) => {
    e.preventDefault();
    setFallo(null);
    try {
      await accion();
      despues();
      recargar();
    } catch (err) {
      setFallo(err.message);
    }
  };

  const filtrados = (data || []).filter((m) =>
    m.nombre.toLowerCase().includes(busqueda.toLowerCase()) && (!region || m.region === region));
  const sinRfc = (data || []).filter((m) => !m.rfc).length;
  const sinClave = (data || []).filter((m) => !m.clave_inegi).length;

  return (
    <>
      <h1>Municipios</h1>
      {data && (
        <p className="suave">
          {data.length} municipios registrados.
          {esAdmin && sinClave > 0 && ` ${sinClave} sin clave INEGI (captúrala con el dato oficial).`}
          {esAdmin && sinRfc > 0 && ` ${sinRfc} sin RFC: con el RFC se detectan nóminas emitidas por alguien distinto al municipio.`}
        </p>
      )}

      {esAdmin && !editando && (
        <section>
          <h2>Agregar municipio</h2>
          <Formulario valor={nuevo} onCambiar={setNuevo} texto="Agregar municipio"
                      onEnviar={guardar(() => api.crearMunicipio(limpio(nuevo)), () => setNuevo(VACIO))} />
        </section>
      )}
      {editando && (
        <section>
          <h2>Editar municipio</h2>
          <Formulario valor={editando.datos} onCambiar={(d) => setEditando({ ...editando, datos: d })} texto="Guardar cambios"
                      onCancelar={() => setEditando(null)}
                      onEnviar={guardar(() => api.actualizarMunicipio(editando.id, limpio(editando.datos)), () => setEditando(null))} />
        </section>
      )}
      {fallo && <ErrorMsg mensaje={fallo} />}

      <div className="filtros">
        <label>Buscar municipio<input value={busqueda} onChange={(e) => setBusqueda(e.target.value)} /></label>
        <label>Región
          <select value={region} onChange={(e) => setRegion(e.target.value)}>
            <option value="">Todas</option>
            {REGIONES.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
        </label>
      </div>

      {cargando && <Cargando />}
      {error && <ErrorMsg mensaje={error} onReintentar={recargar} />}
      {data && filtrados.length === 0 && <Vacio>No hay municipios que coincidan.</Vacio>}
      {data && filtrados.length > 0 && (
        <div className="tabla-wrap">
          <table>
            <thead><tr><th>Clave INEGI</th><th>Municipio</th><th>Región</th><th>RFC</th><th>Estatus</th>{esAdmin && <th>Acciones</th>}</tr></thead>
            <tbody>
              {filtrados.map((m) => (
                <tr key={m.id}>
                  <td className="mono">{m.clave_inegi || "—"}</td><td>{m.nombre}</td><td>{m.region || "—"}</td>
                  <td className="mono">{m.rfc || "—"}</td><td>{m.estatus === "activo" ? "Activo" : "Inactivo"}</td>
                  {esAdmin && (
                    <td><button className="btn btn-sec" onClick={() => setEditando({ id: m.id, datos: {
                      nombre: m.nombre, rfc: m.rfc || "", clave_inegi: m.clave_inegi || "", region: m.region || "", estatus: m.estatus } })}>Editar</button></td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
