import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, useAsync } from "../api";
import { useAuth } from "../auth.jsx";
import { AccionSeguimiento, Cargando, ErrorMsg, Estatus, Riesgo, TIPO, dinero, fecha, fechaHora } from "../components.jsx";

const Dato = ({ etiqueta, children }) => (
  <div className="dato"><dt>{etiqueta}</dt><dd>{children ?? "—"}</dd></div>
);

export default function Comprobante() {
  const { id } = useParams();
  const { puede, puedeAtender } = useAuth();
  const { data: c, error, cargando, recargar } = useAsync(() => api.cfdi(id), [id]);
  const [fallo, setFallo] = useState(null);

  const bajar = async () => {
    setFallo(null);
    try { await api.descargarXml(c.id, c.uuid); } catch (e) { setFallo(e.message); }
  };

  if (cargando) return <Cargando />;
  if (error) return <ErrorMsg mensaje={error} onReintentar={recargar} />;
  const r = c.riesgo;

  return (
    <>
      <p><Link to="/comprobantes">← Comprobantes</Link></p>
      <h1>Comprobante {c.uuid.slice(0, 8)}…</h1>
      <p className="suave mono">{c.uuid}</p>
      <div className="acciones">
        <Estatus valor={c.estatus_sat} />
        {r && <Riesgo nivel={r.nivel} score={r.score} />}
        {puede("comprobantes_ver") && <button className="btn btn-sec" onClick={bajar}>Descargar XML</button>}
        <button className="btn btn-sec" onClick={() => window.print()}>Imprimir de nuevo</button>
      </div>
      {fallo && <ErrorMsg mensaje={fallo} />}

      <section>
        <h2>Datos del comprobante</h2>
        <dl className="datos">
          <Dato etiqueta="Municipio">{c.municipio}</Dato>
          <Dato etiqueta="Tipo">{TIPO[c.tipo]}</Dato>
          <Dato etiqueta="Fecha de emisión">{fecha(c.fecha)}</Dato>
          <Dato etiqueta="Serie y folio">{[c.serie, c.folio].filter(Boolean).join(" ") || null}</Dato>
          <Dato etiqueta="Emisor">{c.rfc_emisor} · {c.nombre_emisor}</Dato>
          <Dato etiqueta="Receptor">{c.rfc_receptor} · {c.nombre_receptor}</Dato>
          <Dato etiqueta="Subtotal">{dinero(c.subtotal)}</Dato>
          <Dato etiqueta="Total">{dinero(c.total)} {c.moneda}</Dato>
          <Dato etiqueta="Concepto">{c.concepto}</Dato>
          {c.tipo === "nomina" && (
            <>
              <Dato etiqueta="CURP">{c.curp_receptor}</Dato>
              <Dato etiqueta="Número de empleado">{c.num_empleado}</Dato>
              <Dato etiqueta="Periodo de pago">{c.periodo} ({fecha(c.fecha_inicial_pago)} a {fecha(c.fecha_final_pago)})</Dato>
              <Dato etiqueta="Percepciones">{dinero(c.total_percepciones)}</Dato>
              <Dato etiqueta="Deducciones">{dinero(c.total_deducciones)}</Dato>
            </>
          )}
        </dl>
      </section>

      <section>
        <h2>Validaciones ante el SAT</h2>
        {c.validaciones.length === 0 ? <p className="aviso">Aún no se ha consultado este comprobante en el SAT.</p> : (
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Fecha de consulta</th><th>Estatus</th><th>Código de respuesta</th><th>Detalle</th></tr></thead>
              <tbody>
                {c.validaciones.map((v) => (
                  <tr key={v.id}><td>{fechaHora(v.fecha_consulta)}</td><td><Estatus valor={v.estatus} /></td>
                    <td>{v.codigo_respuesta || "—"}</td><td>{v.detalle || "—"}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section>
        <h2>Análisis de riesgo</h2>
        {!r ? <p className="aviso">Este comprobante aún no se ha analizado.</p> : (
          <>
            <p className="suave">Variables que originaron el puntaje. Son indicios para priorizar la revisión; no demuestran por sí solas que el comprobante sea apócrifo.</p>
            {r.motivos.length === 0 ? <p>Sin indicios.</p> : (
              <ul className="motivos">{r.motivos.map((m) => <li key={m.codigo}>{m.texto} <span className="suave">(+{m.puntos})</span></li>)}</ul>
            )}
            {r.alerta_id && puedeAtender && (
              <div className="acciones">
                <span>Alerta: <strong>{r.alerta_estatus === "atendida" ? "atendida" : "pendiente"}</strong></span>
                <AccionSeguimiento pendiente={r.alerta_estatus !== "atendida"} textoPositivo="Marcar alerta como atendida"
                                   onGuardar={async (estatus, nota) => { await api.atenderAlerta(r.alerta_id, estatus, nota); recargar(); }} />
              </div>
            )}
          </>
        )}
      </section>
    </>
  );
}
