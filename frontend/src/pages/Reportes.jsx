import { useState } from "react";
import { api, useAsync } from "../api";
import { useAuth } from "../auth.jsx";
import { Aviso, Cargando, ErrorMsg, Paginacion, Vacio, fecha, fechaHora } from "../components.jsx";

const POR_PAGINA = 15;
const TIPOS = { semanal: "Semanal", mensual: "Mensual", municipio: "Por municipio" };
const kb = (b) => (b > 1_000_000 ? `${(b / 1_000_000).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1000))} KB`);

export default function Reportes() {
  const { esAdmin } = useAuth();
  const municipios = useAsync(() => api.municipios());
  const [form, setForm] = useState({ tipo: "semanal", formato: "pdf", municipio_id: "", desde: "", hasta: "" });
  const [generando, setGenerando] = useState(false);
  const [error, setError] = useState(null);
  const [aviso, setAviso] = useState(null);
  const [filtros, setFiltros] = useState({ tipo: "", municipio_id: "" });
  const [pagina, setPagina] = useState(0);
  // El historial de reportes generados es exclusivo del administrador: los demás perfiles generan
  // su reporte y lo imprimen en el momento.
  const historial = useAsync(() => (esAdmin ? api.reportes({ ...filtros, skip: pagina * POR_PAGINA, limit: POR_PAGINA })
                                             : Promise.resolve({ total: 0, items: [] })), [filtros, pagina, esAdmin]);
  const [descargando, setDescargando] = useState(null);

  const campo = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const nombreArchivo = (r) => `reporte_${r.tipo}_${r.periodo_inicio}_${r.periodo_fin}.${r.formato}`;

  const bajar = async (r) => {
    setError(null);
    setDescargando(r.id);
    try {
      await api.descargarReporte(r.id, nombreArchivo(r));
    } catch (e) {
      setError(e.message);
    } finally {
      setDescargando(null);
    }
  };

  const generar = async (e) => {
    e.preventDefault();
    setError(null);
    setAviso(null);
    setGenerando(true);
    try {
      const r = await api.crearReporte({
        tipo: form.tipo, formato: form.formato, municipio_id: form.municipio_id ? Number(form.municipio_id) : null,
        desde: form.desde || null, hasta: form.hasta || null,
      });
      await api.descargarReporte(r.id, nombreArchivo(r));
      setAviso(`Reporte generado: ${r.municipios}, del ${fecha(r.periodo_inicio)} al ${fecha(r.periodo_fin)}.`);
      historial.recargar();
    } catch (err) {
      setError(err.message);
    } finally {
      setGenerando(false);
    }
  };

  if (municipios.cargando) return <Cargando />;
  if (municipios.error) return <ErrorMsg mensaje={municipios.error} onReintentar={municipios.recargar} />;
  const requiereMunicipio = form.tipo === "municipio";

  return (
    <>
      <h1>Reportes</h1>
      <p className="suave">
        Cada reporte integra los comprobantes recibidos en el periodo, las validaciones ante el SAT, el análisis de riesgo, las alertas y las
        coincidencias de RFC. Para que incluya el riesgo de todos los comprobantes, ejecuta antes el análisis.
      </p>

      <section>
        <h2>Generar un reporte</h2>
        <form onSubmit={generar} className="formulario">
          <label>Tipo de reporte
            <select value={form.tipo} onChange={campo("tipo")}>
              {Object.entries(TIPOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label>Municipio {requiereMunicipio ? "" : "(opcional: sin elegir incluye todos)"}
            <select value={form.municipio_id} onChange={campo("municipio_id")} required={requiereMunicipio}>
              <option value="">{requiereMunicipio ? "Selecciona un municipio" : "Todos los municipios"}</option>
              {municipios.data.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
            </select>
          </label>
          <div className="en-linea">
            <label>Desde (opcional)<input type="date" value={form.desde} onChange={campo("desde")} /></label>
            <label>Hasta (opcional)<input type="date" value={form.hasta} onChange={campo("hasta")} /></label>
          </div>
          <p className="suave">
            Sin fechas: semanal = últimos 7 días; mensual = mes actual; por municipio = último año.
          </p>
          <fieldset>
            <legend>Formato</legend>
            <label className="opcion"><input type="radio" name="formato" checked={form.formato === "pdf"} onChange={() => setForm({ ...form, formato: "pdf" })} /> PDF</label>
            <label className="opcion"><input type="radio" name="formato" checked={form.formato === "xlsx"} onChange={() => setForm({ ...form, formato: "xlsx" })} /> Excel</label>
          </fieldset>
          <button className="btn" disabled={generando}>{generando ? "Generando…" : "Generar y descargar"}</button>
        </form>
        <Aviso>{aviso}</Aviso>
        {error && <ErrorMsg mensaje={error} />}
      </section>

      {esAdmin && <section>
        <h2>Reportes generados</h2>
        <div className="filtros">
          <label>Tipo
            <select value={filtros.tipo} onChange={(e) => { setFiltros({ ...filtros, tipo: e.target.value }); setPagina(0); }}>
              <option value="">Todos</option>
              {Object.entries(TIPOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label>Municipio
            <select value={filtros.municipio_id} onChange={(e) => { setFiltros({ ...filtros, municipio_id: e.target.value }); setPagina(0); }}>
              <option value="">Todos</option>
              {municipios.data.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
            </select>
          </label>
        </div>
        {historial.cargando && <Cargando />}
        {historial.error && <ErrorMsg mensaje={historial.error} onReintentar={historial.recargar} />}
        {historial.data && historial.data.items.length === 0 && <Vacio>Todavía no se ha generado ningún reporte.</Vacio>}
        {historial.data && historial.data.items.length > 0 && (
          <>
            <div className="tabla-wrap">
              <table>
                <thead><tr><th>Generado</th><th>Tipo</th><th>Municipio(s)</th><th>Periodo</th><th className="num">Validaciones</th>
                  <th className="num">Alertas</th><th>Por</th><th>Archivo</th></tr></thead>
                <tbody>
                  {historial.data.items.map((r) => (
                    <tr key={r.id}>
                      <td>{fechaHora(r.creado_en)}</td><td>{TIPOS[r.tipo]}</td><td>{r.municipios}</td>
                      <td>{fecha(r.periodo_inicio)} al {fecha(r.periodo_fin)}</td>
                      <td className="num">{r.total_validaciones}</td><td className="num">{r.total_alertas}</td><td>{r.generado_por || "—"}</td>
                      <td><button className="btn btn-sec" disabled={descargando !== null} onClick={() => bajar(r)}>
                        {descargando === r.id ? "Descargando…" : `${r.formato.toUpperCase()} (${kb(r.tamano)})`}</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Paginacion pagina={pagina} total={historial.data.total} porPagina={POR_PAGINA} onCambiar={setPagina} />
          </>
        )}
      </section>}
    </>
  );
}
