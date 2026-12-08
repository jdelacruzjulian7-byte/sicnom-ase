import { Link } from "react-router-dom";
import { api, useAsync } from "../../api";
import { Cargando, ErrorMsg, Vacio, dinero, fecha, fechaHora } from "../../components.jsx";
import { Barras, ColumnasPorMes, Tarjeta, Tarjetas, pct } from "../../graficas.jsx";

const n = (v) => (v || 0).toLocaleString("es-MX");
const millones = (v) => (v >= 1e6 ? `$${(v / 1e6).toLocaleString("es-MX", { maximumFractionDigits: 1 })} M` : dinero(v));

export default function PanelDirector() {
  const { data: d, error, cargando, recargar } = useAsync(() => api.dashboard("director"));
  if (cargando) return <Cargando />;
  if (error) return <ErrorMsg mensaje={error} onReintentar={recargar} />;
  const k = d.kpis;
  const conInformacion = d.por_region.filter((r) => r.comprobantes > 0);

  return (
    <>
      <h1>Panel ejecutivo</h1>
      <p className="suave">Vista del estado de la fiscalización en los municipios a tu cargo. Los indicadores son indicios para priorizar la revisión, no dictámenes.</p>

      <section>
        <h2>Mis municipios asignados</h2>
        {d.municipios_asignados.length === 0 ? (
          <Vacio>Tu perfil aún no tiene municipios asignados. Pide al administrador que los asigne en «Usuarios».</Vacio>
        ) : (
          <ul className="municipios-asignados">
            {d.municipios_asignados.map((m) => <li key={m.id}>{m.nombre}<span>{m.region || "Sin región"}</span></li>)}
          </ul>
        )}
      </section>

      <Tarjetas>
        <Tarjeta etiqueta="Comprobantes" valor={n(k.comprobantes)} detalle={`${millones(k.monto_total)} en total`} enlace="/comprobantes" />
        <Tarjeta etiqueta="Cobertura" valor={`${k.municipios_con_informacion} de ${k.municipios_total}`} detalle="municipios con información" enlace="/municipios" />
        <Tarjeta etiqueta="No vigentes ante el SAT" valor={pct(k.pct_no_vigentes)} tono={k.pct_no_vigentes > 0 ? "alerta" : "ok"}
                 detalle="cancelados o no localizados" />
        <Tarjeta etiqueta="Riesgo alto" valor={n(k.riesgo_alto)} tono={k.riesgo_alto ? "mal" : "ok"} enlace="/riesgo" />
        <Tarjeta etiqueta="Alertas pendientes" valor={n(k.alertas_pendientes)} tono={k.alertas_pendientes ? "alerta" : "ok"} enlace="/alertas" />
        <Tarjeta etiqueta="Coincidencias de RFC por revisar" valor={n(k.cruces_pendientes)} tono={k.cruces_pendientes ? "alerta" : "ok"} enlace="/cruces" />
      </Tarjetas>

      <section>
        <h2>Comparativo por región</h2>
        {conInformacion.length === 0 ? <Vacio>Aún no hay comprobantes cargados.</Vacio> : (
          <>
            <h3>Comprobantes no vigentes por región</h3>
            <Barras filas={conInformacion.map((r) => ({ etiqueta: r.region, valor: r.pct_no_vigentes, tono: r.pct_no_vigentes > 5 ? "mal" : "alerta" }))}
                    maximo={Math.max(10, ...conInformacion.map((r) => r.pct_no_vigentes))} formato={pct} />
          </>
        )}
        <div className="tabla-wrap">
          <table>
            <thead><tr><th>Región</th><th className="num">Municipios con información</th><th className="num">Comprobantes</th>
              <th className="num">Monto</th><th className="num">No vigentes</th><th className="num">Riesgo alto</th><th className="num">Riesgo medio</th></tr></thead>
            <tbody>
              {d.por_region.map((r) => (
                <tr key={r.region}>
                  <td>{r.region}</td><td className="num">{r.municipios_con_informacion} de {r.municipios}</td><td className="num">{n(r.comprobantes)}</td>
                  <td className="num">{millones(r.monto)}</td><td className="num">{r.comprobantes ? pct(r.pct_no_vigentes) : "—"}</td>
                  <td className="num">{n(r.riesgo_alto)}</td><td className="num">{n(r.riesgo_medio)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <h2>Municipios que requieren atención</h2>
        {d.municipios_atencion.length === 0 ? <Vacio>Ningún municipio tiene comprobantes de riesgo alto o medio.</Vacio> : (
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Municipio</th><th>Región</th><th className="num">Riesgo alto</th><th className="num">Riesgo medio</th><th className="num">Comprobantes</th></tr></thead>
              <tbody>
                {d.municipios_atencion.map((m) => (
                  <tr key={m.municipio}><td>{m.municipio}</td><td>{m.region || "—"}</td><td className="num">{m.riesgo_alto}</td>
                    <td className="num">{m.riesgo_medio}</td><td className="num">{n(m.comprobantes)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section>
        <h2>Alertas pendientes por tipo</h2>
        <Barras filas={Object.values(d.alertas_por_tipo).map((a) => ({ etiqueta: a.texto, valor: a.pendientes, tono: "alerta" }))} vacio="No hay alertas pendientes." />
      </section>

      <section>
        <h2>Comprobantes recibidos por mes</h2>
        <ColumnasPorMes datos={d.por_mes} />
      </section>

      <section>
        <h2>Reportes recientes</h2>
        {d.reportes_recientes.length === 0 ? <Vacio>Todavía no se ha generado ningún reporte.</Vacio> : (
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Generado</th><th>Tipo</th><th>Municipio(s)</th><th>Periodo</th><th>Por</th></tr></thead>
              <tbody>
                {d.reportes_recientes.map((r) => (
                  <tr key={r.id}><td>{fechaHora(r.creado_en)}</td><td>{r.tipo}</td><td>{r.municipios}</td>
                    <td>{fecha(r.periodo_inicio)} al {fecha(r.periodo_fin)}</td><td>{r.generado_por || "—"}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Link to="/reportes" className="btn enlace-boton">Generar un reporte</Link>
      </section>
    </>
  );
}
