import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, useAsync } from "../api";
import { useAuth } from "../auth.jsx";
import { Cargando, ErrorMsg } from "../components.jsx";
import { LOTE_ARCHIVOS, clasificar, dividirEnLotes, entradasDeArrastre, leerEntradas } from "../lotes.js";

const n = (v) => v.toLocaleString("es-MX");
const mb = (bytes) => (bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`);
const VACIA = { xml: [], ignorados: 0, bytes: 0, carpeta: null };

export default function Cargar() {
  const { esAdmin } = useAuth();
  const municipios = useAsync(() => api.municipios({ solo_activos: true }));
  const [municipioId, setMunicipioId] = useState("");
  const [tipo, setTipo] = useState("nomina");
  const [seleccion, setSeleccion] = useState(VACIA);
  const [arrastrando, setArrastrando] = useState(false);
  const [leyendo, setLeyendo] = useState(false);
  const [subiendo, setSubiendo] = useState(false);
  const [progreso, setProgreso] = useState(null);       // { lote, de, enviados }
  const [error, setError] = useState(null);
  const [resultado, setResultado] = useState(null);
  const [reintento, setReintento] = useState(null);
  const [validando, setValidando] = useState(false);
  const cancelar = useRef(false);

  const elegir = (archivos) => {
    setSeleccion(clasificar(archivos));
    setResultado(null);
    setReintento(null);
    setError(null);
  };

  const soltar = async (e) => {
    e.preventDefault();
    setArrastrando(false);
    const entradas = entradasDeArrastre(e.dataTransfer);     // hay que tomarlas ahora, antes de esperar
    if (entradas.length === 0) return elegir(e.dataTransfer.files);
    setLeyendo(true);
    try {
      elegir(await leerEntradas(entradas));
    } catch {
      setError("No se pudo leer la carpeta. Usa el botón «Seleccionar carpeta».");
    } finally {
      setLeyendo(false);
    }
  };

  const enviar = async (e) => {
    e.preventDefault();
    setError(null);
    setResultado(null);
    setSubiendo(true);
    cancelar.current = false;
    const tamano = Number(import.meta.env.VITE_LOTE_XML) || LOTE_ARCHIVOS;
    const lotes = dividirEnLotes(seleccion.xml, tamano);
    const errores = [];
    let cargaId = null;
    let ultima = null;
    let enviados = 0;
    try {
      for (let i = 0; i < lotes.length; i++) {
        if (cancelar.current) break;
        setProgreso({ lote: i + 1, de: lotes.length, enviados });
        const form = new FormData();
        form.append("municipio_id", municipioId);
        form.append("tipo", tipo);
        if (cargaId) form.append("carga_id", cargaId);
        form.append("continua", i < lotes.length - 1 ? "true" : "false");   // el último envío cierra la carga
        lotes[i].forEach((f) => form.append("archivos", f));
        ultima = await api.crearCarga(form);
        cargaId = ultima.carga_id;
        enviados += lotes[i].length;
        errores.push(...ultima.errores);
      }
      if (ultima?.en_curso) ultima = await api.finalizarCarga(cargaId);      // se canceló a la mitad: se procesa lo ya guardado
      if (ultima) setResultado({ ...ultima, errores: errores.slice(0, 200), cancelada: cancelar.current, lotes: lotes.length });
      setSeleccion(VACIA);
    } catch (err) {
      let detalle = err.message;
      if (cargaId) {
        try {
          const cierre = await api.finalizarCarga(cargaId);
          detalle += ` Se alcanzaron a guardar ${n(cierre.procesados)} comprobantes de la carga #${cargaId} y ya se procesaron. Vuelve a cargar la misma carpeta: los que ya están guardados se omiten como duplicados.`;
        } catch { /* si tampoco se puede cerrar, el mensaje original basta */ }
      }
      setError(detalle);
    } finally {
      setSubiendo(false);
      setProgreso(null);
    }
  };

  const reintentar = async (directo) => {
    setValidando(true);
    try {
      const r = await api.revalidar(resultado.carga_id, directo);
      setReintento(directo
        ? `Validación terminada: ${r.validados} validados, ${r.errores} sin respuesta del SAT.`
        : r.validacion_sat_en_cola ? "Validación reiniciada en segundo plano." : "Sigue sin ser posible usar la cola de segundo plano.");
    } catch (err) {
      setReintento(err.message);
    } finally {
      setValidando(false);
    }
  };

  if (municipios.cargando) return <Cargando />;
  if (municipios.error) return <ErrorMsg mensaje={municipios.error} onReintentar={municipios.recargar} />;
  const hay = seleccion.xml.length > 0;
  const listo = hay && municipioId && !subiendo && !leyendo;

  return (
    <>
      <h1>Cargar comprobantes</h1>
      <p className="suave">
        Elige el municipio y selecciona una <strong>carpeta completa</strong> con los XML (también sirven las subcarpetas) o varios archivos.
        El sistema revisa cada archivo: los válidos se guardan y los que no lo son quedan apartados en «XML rechazados». Las carpetas grandes se envían solas por lotes.
      </p>
      <form onSubmit={enviar} className="formulario">
        <label>Municipio
          <select value={municipioId} onChange={(e) => setMunicipioId(e.target.value)} required disabled={subiendo}>
            <option value="">Selecciona un municipio</option>
            {municipios.data.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
          </select>
        </label>
        <fieldset disabled={subiendo}>
          <legend>Tipo de comprobantes</legend>
          <label className="opcion"><input type="radio" name="tipo" checked={tipo === "nomina"} onChange={() => setTipo("nomina")} /> Nómina</label>
          <label className="opcion"><input type="radio" name="tipo" checked={tipo === "proveedor"} onChange={() => setTipo("proveedor")} /> Proveedores</label>
        </fieldset>

        <div className={`zona ${arrastrando ? "zona-activa" : ""}`}
             onDragOver={(e) => { e.preventDefault(); setArrastrando(true); }}
             onDragLeave={() => setArrastrando(false)}
             onDrop={soltar}>
          <p>Arrastra aquí una carpeta o varios archivos XML, o elige:</p>
          <div className="acciones centrado">
            <label className="btn btn-sec boton-archivo">
              Seleccionar carpeta
              <input className="oculto-visual" type="file" webkitdirectory="" directory="" multiple disabled={subiendo}
                     onChange={(e) => { elegir(e.target.files); e.target.value = ""; }} />
            </label>
            <label className="btn btn-sec boton-archivo">
              Seleccionar archivos
              <input className="oculto-visual" type="file" accept=".xml,text/xml" multiple disabled={subiendo}
                     onChange={(e) => { elegir(e.target.files); e.target.value = ""; }} />
            </label>
          </div>
          {leyendo && <p className="suave" role="status">Leyendo la carpeta…</p>}
          {hay && !leyendo && (
            <p role="status" className="seleccion">
              <strong>{n(seleccion.xml.length)}</strong> archivos XML listos ({mb(seleccion.bytes)})
              {seleccion.carpeta && <> de la carpeta «{seleccion.carpeta}»</>}
              {seleccion.ignorados > 0 && <>. Se ignoran {n(seleccion.ignorados)} archivos que no son XML</>}.
            </p>
          )}
          {!hay && !leyendo && seleccion.ignorados > 0 && <p className="texto-error" role="alert">No se encontró ningún archivo XML en la selección.</p>}
        </div>

        {subiendo && progreso && (
          <div className="progreso" role="status">
            <progress max={progreso.de} value={progreso.lote - 1} aria-label="Avance de la carga" />
            <span>Enviando lote {progreso.lote} de {progreso.de} · {n(progreso.enviados)} de {n(seleccion.xml.length)} archivos</span>
            <button type="button" className="btn btn-sec" onClick={() => { cancelar.current = true; }}>Cancelar</button>
          </div>
        )}
        {error && <ErrorMsg mensaje={error} />}
        <button className="btn" disabled={!listo}>{subiendo ? "Cargando…" : hay ? `Cargar ${n(seleccion.xml.length)} ${seleccion.xml.length === 1 ? "comprobante" : "comprobantes"}` : "Cargar comprobantes"}</button>
      </form>

      {resultado && (
        <section className="resultado" aria-live="polite">
          <h2>Carga #{resultado.carga_id} {resultado.cancelada ? "cancelada y procesada" : "recibida"}</h2>
          <div className="acciones">
            <button type="button" className="btn btn-sec" onClick={() => window.print()}>Imprimir de nuevo</button>
          </div>
          <ul className="cifras">
            <li><strong>{n(resultado.total_archivos)}</strong> archivos revisados</li>
            <li><strong>{n(resultado.procesados)}</strong> válidos guardados</li>
            <li><strong>{n(resultado.con_error)}</strong> con estructura inválida</li>
            <li><strong>{n(resultado.duplicados)}</strong> ya existían</li>
          </ul>
          <p>
            <strong>{n(resultado.procesados)}</strong> de {n(resultado.total_archivos)} archivos se guardaron.
            {resultado.lotes > 1 && <> Se enviaron en {resultado.lotes} lotes.</>}
            {resultado.cancelada && <> Cancelaste la carga: solo se procesó lo que ya se había enviado.</>}
          </p>
          {resultado.procesados > 0 && (
            resultado.validacion_sat_en_cola
              ? <p className="suave">La validación ante el SAT continúa en segundo plano; el estatus aparece en <Link to="/comprobantes">Comprobantes</Link>.</p>
              : <div className="aviso aviso-error">
                  <p>No se pudo iniciar la validación ante el SAT en segundo plano. Los comprobantes quedaron guardados.</p>
                  {esAdmin
                    ? <div className="acciones">
                        <button className="btn btn-sec" disabled={validando} onClick={() => reintentar(false)}>Reintentar en segundo plano</button>
                        <button className="btn btn-sec" disabled={validando} onClick={() => reintentar(true)}>{validando ? "Validando…" : "Validar ahora"}</button>
                      </div>
                    : <p>Pide a un administrador que reintente la validación.</p>}
                  {reintento && <p>{reintento}</p>}
                </div>
          )}
          {resultado.errores.length > 0 && (
            <>
              <p className="suave">
                {esAdmin && <>Los archivos con problema quedaron en <Link to="/cargas">Cargas y XML rechazados</Link>. </>}
                {!esAdmin && <>Los archivos con problema quedaron apartados; pide al administrador que los revise. </>}
                {resultado.errores.length < resultado.con_error + resultado.duplicados && <> Aquí se muestran los primeros {resultado.errores.length}.</>}
              </p>
              <div className="tabla-wrap">
                <table>
                  <thead><tr><th>Archivo</th><th>Motivo</th></tr></thead>
                  <tbody>{resultado.errores.map((e, i) => <tr key={i}><td>{e.archivo}</td><td>{e.motivo}</td></tr>)}</tbody>
                </table>
              </div>
            </>
          )}
        </section>
      )}
    </>
  );
}
