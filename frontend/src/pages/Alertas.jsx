import { useState } from "react";
import { Link } from "react-router-dom";
import { api, useAsync } from "../api";
import { useAuth } from "../auth.jsx";
import { ALERTA_TIPO, AccionSeguimiento, ChipAlerta, Cargando, ErrorMsg, Paginacion, Vacio, fechaHora } from "../components.jsx";

const POR_PAGINA = 20;

export default function Alertas({ alAtender }) {
  const { puedeAtender } = useAuth();
  const [filtros, setFiltros] = useState({ estatus: "pendiente", tipo: "", municipio_id: "" });
  const [pagina, setPagina] = useState(0);
  const municipios = useAsync(() => api.municipios());
  const resumen = useAsync(() => api.alertasResumen());
  const lista = useAsync(() => api.alertas({ ...filtros, skip: pagina * POR_PAGINA, limit: POR_PAGINA }), [filtros, pagina]);
  const cambiar = (k) => (e) => { setFiltros({ ...filtros, [k]: e.target.value }); setPagina(0); };
  const refrescar = () => { lista.recargar(); resumen.recargar(); alAtender?.(); };
  const r = resumen.data;

  return (
    <>
      <h1>Alertas</h1>
      <p className="suave">El sistema genera una alerta cuando detecta un CFDI cancelado o no localizado, un RFC duplicado, un XML rechazado o un comprobante de riesgo alto. {puedeAtender ? "Como Director de Auditoría puedes atenderlas y documentar el seguimiento." : "Este perfil solo puede consultarlas; la atención corresponde al Director de Auditoría."}</p>
      {r && (
        <ul className="cifras">
          <li><strong>{r.pendientes}</strong> pendientes</li>
          {Object.entries(r.por_tipo).map(([t, n]) => <li key={t}><strong>{n}</strong> {ALERTA_TIPO[t]?.texto || t}</li>)}
        </ul>
      )}
      <div className="filtros">
        <label>Estatus
          <select value={filtros.estatus} onChange={cambiar("estatus")}>
            <option value="pendiente">Pendientes</option><option value="atendida">Atendidas</option><option value="">Todas</option>
          </select>
        </label>
        <label>Tipo
          <select value={filtros.tipo} onChange={cambiar("tipo")}>
            <option value="">Todos</option>
            {Object.entries(ALERTA_TIPO).map(([k, v]) => <option key={k} value={k}>{v.texto}</option>)}
          </select>
        </label>
        <label>Municipio
          <select value={filtros.municipio_id} onChange={cambiar("municipio_id")}>
            <option value="">Todos</option>
            {(municipios.data || []).map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
          </select>
        </label>
      </div>

      {lista.cargando && <Cargando />}
      {lista.error && <ErrorMsg mensaje={lista.error} onReintentar={lista.recargar} />}
      {lista.data && lista.data.items.length === 0 && <Vacio>No hay alertas con esos filtros.</Vacio>}
      {lista.data && lista.data.items.length > 0 && (
        <>
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Fecha</th><th>Tipo</th><th>Municipio</th><th>Descripción</th><th>Estatus</th>{puedeAtender && <th>Seguimiento</th>}</tr></thead>
              <tbody>
                {lista.data.items.map((a) => (
                  <tr key={a.id}>
                    <td>{fechaHora(a.creada_en)}</td><td><ChipAlerta tipo={a.tipo} /></td><td>{a.municipio || "—"}</td>
                    <td className="celda-larga">
                      {a.descripcion}
                      {a.cfdi_id && <> <Link to={`/comprobantes/${a.cfdi_id}`}>Ver comprobante</Link></>}
                      {a.nota && <><br /><em className="suave">Nota: {a.nota}</em></>}
                    </td>
                    <td>{a.estatus === "atendida" ? "Atendida" : "Pendiente"}</td>
                    {puedeAtender && (
                      <td className="celda-larga">
                        <AccionSeguimiento pendiente={a.estatus !== "atendida"} textoPositivo="Marcar como atendida"
                                           onGuardar={async (estatus, nota) => { await api.atenderAlerta(a.id, estatus, nota); refrescar(); }} />
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Paginacion pagina={pagina} total={lista.data.total} porPagina={POR_PAGINA} onCambiar={setPagina} />
        </>
      )}
    </>
  );
}
