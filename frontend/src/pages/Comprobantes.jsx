import { useState } from "react";
import { Link } from "react-router-dom";
import { api, useAsync } from "../api";
import { Cargando, ErrorMsg, Estatus, Paginacion, Vacio, TIPO, dinero, fecha } from "../components.jsx";

const POR_PAGINA = 25;

export default function Comprobantes() {
  const [filtros, setFiltros] = useState({ municipio_id: "", tipo: "", estatus_sat: "" });
  const [texto, setTexto] = useState("");
  const [q, setQ] = useState("");
  const [pagina, setPagina] = useState(0);
  const municipios = useAsync(() => api.municipios());
  const lista = useAsync(() => api.cfdis({ ...filtros, q, skip: pagina * POR_PAGINA, limit: POR_PAGINA }), [filtros, q, pagina]);

  const nombres = Object.fromEntries((municipios.data || []).map((m) => [m.id, m.nombre]));
  const cambiar = (campo) => (e) => { setFiltros({ ...filtros, [campo]: e.target.value }); setPagina(0); };
  const buscar = (e) => { e.preventDefault(); setQ(texto.trim()); setPagina(0); };

  return (
    <>
      <h1>Comprobantes</h1>
      <div className="filtros">
        <form onSubmit={buscar} className="en-linea filtros-busqueda">
          <label>UUID o RFC
            <input value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="Coincidencia exacta" />
          </label>
          <button className="btn btn-sec">Buscar</button>
        </form>
        <label>Municipio
          <select value={filtros.municipio_id} onChange={cambiar("municipio_id")}>
            <option value="">Todos</option>
            {(municipios.data || []).map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
          </select>
        </label>
        <label>Tipo
          <select value={filtros.tipo} onChange={cambiar("tipo")}>
            <option value="">Todos</option><option value="nomina">Nómina</option><option value="proveedor">Proveedores</option>
          </select>
        </label>
        <label>Estatus en el SAT
          <select value={filtros.estatus_sat} onChange={cambiar("estatus_sat")}>
            <option value="">Todos</option><option value="Vigente">Vigente</option><option value="Cancelado">Cancelado</option>
            <option value="No Encontrado">No localizado</option><option value="pendiente">Pendiente</option>
            <option value="error_consulta">Sin respuesta del SAT</option>
          </select>
        </label>
      </div>

      {lista.cargando && <Cargando />}
      {lista.error && <ErrorMsg mensaje={lista.error} onReintentar={lista.recargar} />}
      {lista.data && lista.data.length === 0 && <Vacio>{pagina > 0 ? "No hay más resultados." : "No hay comprobantes con esos filtros."}</Vacio>}
      {lista.data && lista.data.length > 0 && (
        <>
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Fecha</th><th>Municipio</th><th>Tipo</th><th>UUID</th><th>RFC emisor</th><th>RFC receptor</th>
                <th className="num">Total</th><th>Estatus en el SAT</th></tr></thead>
              <tbody>
                {lista.data.map((c) => (
                  <tr key={c.id}>
                    <td>{fecha(c.fecha)}</td><td>{nombres[c.municipio_id] || c.municipio_id}</td><td>{TIPO[c.tipo]}</td>
                    <td className="mono"><Link to={`/comprobantes/${c.id}`} title={c.uuid}>{c.uuid.slice(0, 8)}…</Link></td>
                    <td className="mono">{c.rfc_emisor}</td><td className="mono">{c.rfc_receptor}</td>
                    <td className="num">{dinero(c.total)}</td><td><Estatus valor={c.estatus_sat} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="paginacion">
            <button className="btn btn-sec" disabled={pagina === 0} onClick={() => setPagina(pagina - 1)}>Anterior</button>
            <span>Página {pagina + 1}</span>
            <button className="btn btn-sec" disabled={lista.data.length < POR_PAGINA} onClick={() => setPagina(pagina + 1)}>Siguiente</button>
          </div>
        </>
      )}
    </>
  );
}
