import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, useAsync } from "../api";
import { useAuth } from "../auth.jsx";
import { AccionSeguimiento, Cargando, ErrorMsg, Paginacion, Riesgo, Vacio, TIPO, dinero } from "../components.jsx";

const POR_PAGINA = 25;

export default function RiesgoPage() {
  const { esAdmin, puedeProcesos, puedeAtender } = useAuth();
  const resumen = useAsync(() => api.riesgoResumen());
  const municipios = useAsync(() => api.municipios());
  const [filtros, setFiltros] = useState({ nivel: "alto", municipio_id: "" });
  const [pagina, setPagina] = useState(0);
  const lista = useAsync(() => api.riesgoCfdis({ ...filtros, skip: pagina * POR_PAGINA, limit: POR_PAGINA }), [filtros, pagina]);

  const [analizando, setAnalizando] = useState(false);
  const [avisoAnalisis, setAvisoAnalisis] = useState(null);
  const [errorAnalisis, setErrorAnalisis] = useState(null);
  const [subiendo, setSubiendo] = useState(false);
  const [avisoLista, setAvisoLista] = useState(null);
  const [errorLista, setErrorLista] = useState(null);
  const archivo = useRef();

  const nombres = Object.fromEntries((municipios.data || []).map((m) => [m.id, m.nombre]));

  const analizar = async () => {
    setAnalizando(true);
    setErrorAnalisis(null);
    setAvisoAnalisis(null);
    try {
      const r = await api.riesgoAnalizar();
      setAvisoAnalisis(
        `Se analizaron ${r.analizados} comprobantes y se generaron ${r.alertas_nuevas} alertas nuevas.` +
          (r.modelo_estadistico_activo ? "" : " Aún hay pocos comprobantes para el modelo estadístico; solo se aplicaron las reglas.")
      );
      resumen.recargar();
      lista.recargar();
    } catch (e) {
      setErrorAnalisis(e.message);
    } finally {
      setAnalizando(false);
    }
  };

  const subirLista = async (e) => {
    e.preventDefault();
    const f = archivo.current?.files?.[0];
    if (!f) return;
    setSubiendo(true);
    setErrorLista(null);
    setAvisoLista(null);
    try {
      const form = new FormData();
      form.append("archivo", f);
      const r = await api.cargarLista69b(form);
      setAvisoLista(`Lista cargada: ${r.total.toLocaleString("es-MX")} RFC. Vuelve a analizar los comprobantes para aplicarla.`);
      archivo.current.value = "";
      resumen.recargar();
    } catch (err) {
      setErrorLista(err.message);
    } finally {
      setSubiendo(false);
    }
  };

  const cambiar = (campo) => (e) => { setFiltros({ ...filtros, [campo]: e.target.value }); setPagina(0); };
  const r = resumen.data;

  return (
    <>
      <h1>Análisis de riesgo</h1>
      <p className="suave">El puntaje es un indicio para decidir qué revisar primero. No demuestra por sí solo que un comprobante sea apócrifo.</p>

      <section>
        <h2>Lista 69-B del SAT</h2>
        <p className="suave">
          {r && r.lista_69b_cargada > 0 ? `${r.lista_69b_cargada.toLocaleString("es-MX")} RFC cargados.`
            : "Aún no se carga la lista. Descarga el CSV del Art. 69-B del portal del SAT y súbelo aquí."}
        </p>
        {esAdmin ? (
          <form onSubmit={subirLista} className="formulario en-linea">
            <label>Archivo CSV<input ref={archivo} type="file" accept=".csv,text/csv" required /></label>
            <button className="btn btn-sec" disabled={subiendo}>{subiendo ? "Cargando…" : "Cargar lista"}</button>
          </form>
        ) : <p className="suave">Solo un administrador puede actualizar la lista.</p>}
        {errorLista && <ErrorMsg mensaje={errorLista} />}
        {avisoLista && <p role="status">{avisoLista}</p>}
      </section>

      <section>
        <h2>Análisis de comprobantes</h2>
        {puedeProcesos
          ? <button className="btn" onClick={analizar} disabled={analizando}>{analizando ? "Analizando…" : "Analizar comprobantes"}</button>
          : <p className="suave">El análisis lo ejecuta el administrador del sistema.</p>}
        {errorAnalisis && <ErrorMsg mensaje={errorAnalisis} />}
        {avisoAnalisis && <p role="status">{avisoAnalisis}</p>}
        {r && (
          <ul className="leyenda">
            <li><Riesgo nivel="alto" score="" /> <strong>{r.alto}</strong></li>
            <li><Riesgo nivel="medio" score="" /> <strong>{r.medio}</strong></li>
            <li><Riesgo nivel="bajo" score="" /> <strong>{r.bajo}</strong></li>
          </ul>
        )}
      </section>

      <section>
        <h2>Comprobantes por riesgo</h2>
        <div className="filtros">
          <label>Nivel
            <select value={filtros.nivel} onChange={cambiar("nivel")}>
              <option value="">Todos</option><option value="alto">Alto</option><option value="medio">Medio</option><option value="bajo">Bajo</option>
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
        {lista.data && lista.data.length === 0 && (
          <Vacio>{pagina > 0 ? "No hay más resultados." : "Sin resultados. Ejecuta el análisis para calcular el riesgo de los comprobantes."}</Vacio>
        )}
        {lista.data && lista.data.length > 0 && (
          <>
            <div className="tabla-wrap">
              <table>
                <thead><tr><th>Riesgo</th><th>Municipio</th><th>Tipo</th><th>RFC emisor</th><th className="num">Total</th><th>Motivos</th>
                  <th>Revisión</th></tr></thead>
                <tbody>
                  {lista.data.map((c) => (
                    <tr key={c.cfdi_id}>
                      <td><Riesgo nivel={c.nivel} score={c.score} /></td>
                      <td>{nombres[c.municipio_id] || c.municipio_id}</td><td>{TIPO[c.tipo]}</td>
                      <td className="mono"><Link to={`/comprobantes/${c.cfdi_id}`} title={c.uuid}>{c.rfc_emisor}</Link></td>
                      <td className="num">{dinero(c.total)}</td>
                      <td className="celda-larga">
                        {c.motivos.length === 0 ? "Sin indicios" : (
                          <ul className="motivos">{c.motivos.map((m) => <li key={m.codigo}>{m.texto} <span className="suave">(+{m.puntos})</span></li>)}</ul>
                        )}
                      </td>
                      <td className="celda-larga">
                        {!c.alerta_id ? "—" : puedeAtender ? (
                          <AccionSeguimiento pendiente={c.alerta_estatus !== "atendida"} textoPositivo="Marcar como atendida"
                                             onGuardar={async (estatus, nota) => { await api.atenderAlerta(c.alerta_id, estatus, nota); lista.recargar(); }} />
                        ) : (c.alerta_estatus === "atendida" ? "Atendida" : "Pendiente")}
                      </td>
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
      </section>
    </>
  );
}
