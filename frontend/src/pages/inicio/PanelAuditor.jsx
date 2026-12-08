import { useState } from "react";
import { Link } from "react-router-dom";
import { api, useAsync } from "../../api";
import { AccionSeguimiento, Aviso, Cargando, ChipAlerta, ErrorMsg, Vacio, dinero, fechaHora, TIPO } from "../../components.jsx";
import { Tarjeta, Tarjetas } from "../../graficas.jsx";

const n = (v) => (v || 0).toLocaleString("es-MX");
const TIPO_CRUCE = { municipio_duplicado: "RFC en varios municipios", empleado_proveedor: "Empleado y proveedor" };

export default function PanelAuditor() {
  const { data: d, error, cargando, recargar } = useAsync(() => api.dashboard("auditor"));
  const [ejecutando, setEjecutando] = useState(null);
  const [aviso, setAviso] = useState(null);
  const [fallo, setFallo] = useState(null);

  const ejecutar = (clave, accion, mensaje) => async () => {
    setEjecutando(clave);
    setFallo(null);
    setAviso(null);
    try {
      const r = await accion();
      setAviso(mensaje(r));
      recargar();
    } catch (e) {
      setFallo(e.message);
    } finally {
      setEjecutando(null);
    }
  };

  if (cargando) return <Cargando />;
  if (error) return <ErrorMsg mensaje={error} onReintentar={recargar} />;
  const r = d.riesgo;

  return (
    <>
      <h1>Mi bandeja de trabajo</h1>
      <p className="suave">Hola, {d.nombre}. Esto es lo que está pendiente de revisión.</p>

      <Tarjetas>
        <Tarjeta etiqueta="Alertas pendientes" valor={n(d.alertas.pendientes)} tono={d.alertas.pendientes ? "alerta" : "ok"} enlace="/alertas" />
        <Tarjeta etiqueta="Coincidencias de RFC por revisar" valor={n(d.cruces.pendientes)} tono={d.cruces.pendientes ? "alerta" : "ok"} enlace="/cruces" />
        <Tarjeta etiqueta="Riesgo alto por revisar" valor={n(r.alto_pendiente)} tono={r.alto_pendiente ? "mal" : "ok"} enlace="/riesgo"
                 detalle={`${n(r.alto)} alto · ${n(r.medio)} medio`} />
        <Tarjeta etiqueta="Comprobantes sin analizar" valor={n(r.sin_analizar)} tono={r.sin_analizar ? "neutro" : "ok"} enlace="/riesgo" />
      </Tarjetas>

      <section>
        <h2>Acciones</h2>
        <div className="acciones">
          <Link to="/cargar" className="btn enlace-boton">Cargar comprobantes</Link>
          <button className="btn btn-sec" disabled={ejecutando !== null}
                  onClick={ejecutar("cruce", api.ejecutarCruces, (x) => `Cruce terminado: ${x.cruces.nuevos} coincidencias nuevas y ${x.alertas.nuevas} alertas nuevas.`)}>
            {ejecutando === "cruce" ? "Ejecutando…" : "Ejecutar cruce de RFC"}</button>
          <button className="btn btn-sec" disabled={ejecutando !== null}
                  onClick={ejecutar("riesgo", api.riesgoAnalizar, (x) => `Se analizaron ${x.analizados} comprobantes; ${x.alertas_nuevas} alertas nuevas.`)}>
            {ejecutando === "riesgo" ? "Analizando…" : "Analizar comprobantes"}</button>
          <button className="btn btn-sec" disabled={ejecutando !== null}
                  onClick={ejecutar("todo", api.actualizarTodo, (x) => `Listo: ${x.cruces.nuevos} coincidencias nuevas y ${x.alertas.nuevas} alertas nuevas.`)}>
            {ejecutando === "todo" ? "Actualizando…" : "Actualizar todo"}</button>
        </div>
        <Aviso>{aviso}</Aviso>
        {fallo && <ErrorMsg mensaje={fallo} />}
      </section>

      <section>
        <h2>Alertas por atender</h2>
        {d.alertas.recientes.length === 0 ? <Vacio>No tienes alertas pendientes.</Vacio> : (
          <>
            <div className="tabla-wrap">
              <table>
                <thead><tr><th>Fecha</th><th>Tipo</th><th>Municipio</th><th>Descripción</th><th>Seguimiento</th></tr></thead>
                <tbody>
                  {d.alertas.recientes.map((a) => (
                    <tr key={a.id}>
                      <td>{fechaHora(a.creada_en)}</td><td><ChipAlerta tipo={a.tipo} /></td><td>{a.municipio || "—"}</td>
                      <td className="celda-larga">{a.descripcion}{a.cfdi_id && <> <Link to={`/comprobantes/${a.cfdi_id}`}>Ver comprobante</Link></>}</td>
                      <td className="celda-larga">
                        <AccionSeguimiento pendiente textoPositivo="Marcar como atendida"
                                           onGuardar={async (estatus, nota) => { await api.atenderAlerta(a.id, estatus, nota); recargar(); }} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {d.alertas.pendientes > d.alertas.recientes.length && <p className="suave">Se muestran las {d.alertas.recientes.length} más recientes. <Link to="/alertas">Ver todas</Link></p>}
          </>
        )}
      </section>

      <section>
        <h2>Coincidencias de RFC por revisar</h2>
        {d.cruces.recientes.length === 0 ? <Vacio>No hay coincidencias pendientes.</Vacio> : (
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Tipo</th><th>Mes</th><th>RFC</th><th>Municipios</th><th className="num">Monto</th><th>Seguimiento</th></tr></thead>
              <tbody>
                {d.cruces.recientes.map((c) => (
                  <tr key={c.id}>
                    <td>{TIPO_CRUCE[c.tipo]}</td><td>{c.periodo || "—"}</td><td className="mono">{c.rfc}</td><td className="celda-larga">{c.municipios}</td>
                    <td className="num">{dinero(c.monto)}</td>
                    <td className="celda-larga">
                      <AccionSeguimiento pendiente textoPositivo="Marcar como revisada"
                                         onGuardar={async (estatus, nota) => { await api.revisarCruce(c.id, estatus, nota); recargar(); }} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section>
        <h2>Cargas recientes</h2>
        {d.cargas_recientes.length === 0 ? <Vacio>Todavía no hay cargas. <Link to="/cargar">Carga los XML de un municipio</Link>.</Vacio> : (
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Municipio</th><th>Tipo</th><th>Fecha</th><th className="num">Archivos</th><th className="num">Guardados</th><th className="num">Rechazados</th><th>Validación SAT</th></tr></thead>
              <tbody>
                {d.cargas_recientes.map((c) => (
                  <tr key={c.id}>
                    <td>{c.municipio}</td><td>{TIPO[c.tipo]}</td><td>{fechaHora(c.creada_en)}</td>
                    <td className="num">{c.total_archivos}</td><td className="num">{c.procesados}</td><td className="num">{c.rechazados}</td>
                    <td>{c.pendientes_sat > 0 ? `En proceso (${c.pendientes_sat} pendientes)` : "Terminada"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section>
        <h2>Mi actividad</h2>
        <p className="suave">{d.mi_actividad.hoy} operaciones registradas hoy.</p>
        {d.mi_actividad.ultimas.length > 0 && (
          <ul className="alertas">
            {d.mi_actividad.ultimas.map((e, i) => <li key={i}>{fechaHora(e.fecha)} · {e.accion}{e.detalle ? ` — ${e.detalle}` : ""}</li>)}
          </ul>
        )}
      </section>
    </>
  );
}
