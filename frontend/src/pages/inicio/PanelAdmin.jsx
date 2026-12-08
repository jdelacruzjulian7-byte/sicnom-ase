import { Link } from "react-router-dom";
import { api, useAsync } from "../../api";
import { Cargando, ErrorMsg, Vacio, estatusInfo, fechaHora } from "../../components.jsx";
import { Barras, Tarjeta, Tarjetas } from "../../graficas.jsx";

const ORDEN = ["Vigente", "Cancelado", "No Encontrado", "pendiente", "error_consulta"];
const TONO = { ok: "ok", mal: "mal", alerta: "alerta", neutro: "neutro" };
const n = (v) => (v || 0).toLocaleString("es-MX");

export default function PanelAdmin() {
  const { data: d, error, cargando, recargar } = useAsync(() => api.dashboard("admin"));
  if (cargando) return <Cargando />;
  if (error) return <ErrorMsg mensaje={error} onReintentar={recargar} />;

  const u = d.usuarios, m = d.municipios, v = d.validacion;
  const estatus = ORDEN.filter((k) => d.comprobantes.por_estatus[k]).map((k) => ({
    etiqueta: estatusInfo(k).texto, valor: d.comprobantes.por_estatus[k], tono: TONO[estatusInfo(k).clase] }));

  return (
    <>
      <h1>Panel de administración</h1>
      <p className="suave">Estado del sistema, catálogo, usuarios y seguridad.</p>
      {d.sat_simulado && (
        <p className="aviso aviso-error" role="status">
          <strong>Modo demostración:</strong> las validaciones ante el SAT son simuladas. Para consultar al SAT real, quita
          <code> SAT_SIMULADO</code> del archivo <code>.env</code> y reinicia.
        </p>
      )}

      <Tarjetas>
        <Tarjeta etiqueta="Usuarios activos" valor={u.admin + u.auditor + u.consulta} enlace="/usuarios"
                 detalle={`${u.admin} admin · ${u.auditor} auditores · ${u.consulta} consulta${u.inactivos ? ` · ${u.inactivos} inactivos` : ""}`} />
        <Tarjeta etiqueta="Municipios con información" valor={`${m.con_informacion} de ${m.total}`} enlace="/municipios" />
        <Tarjeta etiqueta="Comprobantes" valor={n(d.comprobantes.total)} enlace="/comprobantes"
                 detalle={`${n(d.padrones.empleados)} empleados · ${n(d.padrones.proveedores)} proveedores`} />
        <Tarjeta etiqueta="Sin respuesta del SAT" valor={n(v.sin_respuesta)} tono={v.sin_respuesta ? "alerta" : "ok"} enlace="/cargas"
                 detalle={v.sin_respuesta ? "Revisa las cargas incompletas" : "Todo validado"} />
        <Tarjeta etiqueta="XML rechazados (7 días)" valor={n(d.rechazados.estructura_7d)} tono={d.rechazados.estructura_7d ? "alerta" : "ok"}
                 enlace="/cargas" detalle={`${n(d.rechazados.estructura_total)} en total`} />
        <Tarjeta etiqueta="Accesos denegados (24 h)" valor={n(d.seguridad.denegados_24h)} tono={d.seguridad.denegados_24h ? "mal" : "ok"} enlace="/bitacora" />
      </Tarjetas>

      <section>
        <h2>Validación ante el SAT</h2>
        {d.comprobantes.total === 0 ? <Vacio>Aún no hay comprobantes cargados.</Vacio> : <Barras filas={estatus} />}
        {v.cargas_incompletas.length > 0 && (
          <>
            <h3>Cargas con validación incompleta</h3>
            <div className="tabla-wrap">
              <table>
                <thead><tr><th>Carga</th><th>Municipio</th><th>Fecha</th><th className="num">Sin respuesta</th></tr></thead>
                <tbody>
                  {v.cargas_incompletas.map((c) => (
                    <tr key={c.id}><td>#{c.id}</td><td>{c.municipio}</td><td>{fechaHora(c.creada_en)}</td><td className="num">{c.pendientes}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="suave">Desde <Link to="/cargas">Cargas y XML rechazados</Link> puedes pulsar «Validar ahora» en cada carga.</p>
          </>
        )}
      </section>

      <section>
        <h2>Catálogo de municipios</h2>
        <ul className="alertas">
          <li><strong>{m.sin_clave}</strong> sin clave INEGI {m.sin_clave > 0 && <>(captúrala con el dato oficial)</>}</li>
          <li><strong>{m.sin_rfc}</strong> sin RFC (con el RFC se detectan nóminas emitidas por alguien distinto al municipio)</li>
          <li><strong>{m.inactivos}</strong> inactivos</li>
        </ul>
        <Link to="/municipios">Ir a Municipios</Link>
      </section>

      <section>
        <h2>Seguridad</h2>
        {d.seguridad.ultimos.length === 0 ? <Vacio>No hay accesos denegados ni inicios de sesión fallidos recientes.</Vacio> : (
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Fecha</th><th>Evento</th><th>Usuario</th><th>IP</th></tr></thead>
              <tbody>
                {d.seguridad.ultimos.map((e, i) => (
                  <tr key={i}><td>{fechaHora(e.fecha)}</td><td>{e.accion}{e.detalle ? ` · ${e.detalle}` : ""}</td><td>{e.usuario}</td><td className="mono">{e.ip || "—"}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section>
        <h2>Actividad reciente</h2>
        {d.actividad.length === 0 ? <Vacio>Sin actividad registrada.</Vacio> : (
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Fecha</th><th>Usuario</th><th>Acción</th><th>Detalle</th></tr></thead>
              <tbody>
                {d.actividad.map((e, i) => (
                  <tr key={i}><td>{fechaHora(e.fecha)}</td><td>{e.usuario}</td><td>{e.accion}</td><td className="celda-larga">{e.detalle || "—"}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {d.ultimo_reporte && <p className="suave">Último reporte: {d.ultimo_reporte.tipo} ({d.ultimo_reporte.formato.toUpperCase()}) de {d.ultimo_reporte.municipios}, {fechaHora(d.ultimo_reporte.creado_en)}.</p>}
      </section>

      <section>
        <h2>Accesos rápidos</h2>
        <div className="acciones">
          {[["/usuarios", "Usuarios"], ["/municipios", "Municipios"], ["/cargas", "XML rechazados"], ["/bitacora", "Bitácora"], ["/reportes", "Reportes"]].map(([a, t]) => (
            <Link key={a} to={a} className="btn btn-sec enlace-boton">{t}</Link>
          ))}
        </div>
      </section>
    </>
  );
}
