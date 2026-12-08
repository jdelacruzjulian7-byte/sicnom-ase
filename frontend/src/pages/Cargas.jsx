import { useState } from "react";
import { api, useAsync } from "../api";
import { useAuth } from "../auth.jsx";
import { Cargando, ErrorMsg, Pestanas, Paginacion, Vacio, TIPO, fechaHora } from "../components.jsx";

const POR_PAGINA = 20;

function Lotes({ municipios }) {
  const { esAdmin } = useAuth();
  const [municipioId, setMunicipioId] = useState("");
  const [pagina, setPagina] = useState(0);
  const [aviso, setAviso] = useState(null);
  const [trabajando, setTrabajando] = useState(null);
  const lista = useAsync(() => api.cargas({ municipio_id: municipioId, skip: pagina * POR_PAGINA, limit: POR_PAGINA }), [municipioId, pagina]);

  const validar = async (id) => {
    setTrabajando(id);
    setAviso(null);
    try {
      const r = await api.revalidar(id, true);
      setAviso(`Carga #${id}: ${r.validados} validados, ${r.errores} sin respuesta del SAT.`);
      lista.recargar();
    } catch (e) {
      setAviso(e.message);
    } finally {
      setTrabajando(null);
    }
  };

  return (
    <>
      <div className="filtros">
        <label>Municipio
          <select value={municipioId} onChange={(e) => { setMunicipioId(e.target.value); setPagina(0); }}>
            <option value="">Todos</option>
            {municipios.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
          </select>
        </label>
      </div>
      {aviso && <p role="status">{aviso}</p>}
      {lista.cargando && <Cargando />}
      {lista.error && <ErrorMsg mensaje={lista.error} onReintentar={lista.recargar} />}
      {lista.data && lista.data.items.length === 0 && <Vacio>No hay cargas registradas con ese filtro.</Vacio>}
      {lista.data && lista.data.items.length > 0 && (
        <>
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>#</th><th>Municipio</th><th>Tipo</th><th>Fecha</th><th className="num">Archivos</th><th className="num">Guardados</th>
                <th className="num">Duplicados</th><th className="num">Rechazados</th><th>Validación SAT</th>{esAdmin && <th>Acciones</th>}</tr></thead>
              <tbody>
                {lista.data.items.map((c) => (
                  <tr key={c.id}>
                    <td>{c.id}</td><td>{c.municipio}</td><td>{TIPO[c.tipo]}</td><td>{fechaHora(c.creada_en)}</td>
                    <td className="num">{c.total_archivos}</td><td className="num">{c.procesados}</td>
                    <td className="num">{c.duplicados}</td><td className="num">{c.con_error}</td>
                    <td>{c.estado === "validada" ? "Terminada" : "Pendiente o parcial"}</td>
                    {esAdmin && (
                      <td><button className="btn btn-sec" disabled={trabajando !== null} onClick={() => validar(c.id)}>
                        {trabajando === c.id ? "Validando…" : "Validar ahora"}</button></td>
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

function Rechazados({ municipios }) {
  const { esAdmin } = useAuth();
  const [filtros, setFiltros] = useState({ municipio_id: "", causa: "estructura" });
  const [pagina, setPagina] = useState(0);
  const [abierto, setAbierto] = useState(null); // { id, contenido }
  const [fallo, setFallo] = useState(null);
  const lista = useAsync(() => api.rechazados({ ...filtros, skip: pagina * POR_PAGINA, limit: POR_PAGINA }), [filtros, pagina]);
  const cambiar = (k) => (e) => { setFiltros({ ...filtros, [k]: e.target.value }); setPagina(0); setAbierto(null); };

  const ver = async (id) => {
    setFallo(null);
    try {
      setAbierto(await api.rechazado(id));
    } catch (e) {
      setFallo(e.message);
    }
  };

  return (
    <>
      <p className="suave">Archivos que no se pudieron registrar. {esAdmin ? "Como administrador puedes abrir el XML para verificar su estructura." : "Un administrador puede abrir el XML para verificar su estructura."}</p>
      <div className="filtros">
        <label>Municipio
          <select value={filtros.municipio_id} onChange={cambiar("municipio_id")}>
            <option value="">Todos</option>
            {municipios.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
          </select>
        </label>
        <label>Causa
          <select value={filtros.causa} onChange={cambiar("causa")}>
            <option value="estructura">Estructura inválida</option>
            <option value="duplicado">UUID duplicado</option>
            <option value="">Todas</option>
          </select>
        </label>
      </div>
      {fallo && <ErrorMsg mensaje={fallo} />}
      {lista.cargando && <Cargando />}
      {lista.error && <ErrorMsg mensaje={lista.error} onReintentar={lista.recargar} />}
      {lista.data && lista.data.items.length === 0 && <Vacio>No hay archivos rechazados con ese filtro.</Vacio>}
      {lista.data && lista.data.items.length > 0 && (
        <>
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Fecha</th><th>Municipio</th><th>Carga</th><th>Archivo</th><th>Motivo</th>{esAdmin && <th>XML</th>}</tr></thead>
              <tbody>
                {lista.data.items.map((r) => (
                  <tr key={r.id}>
                    <td>{fechaHora(r.creado_en)}</td><td>{r.municipio}</td><td>#{r.carga_id}</td><td>{r.archivo}</td><td>{r.motivo}</td>
                    {esAdmin && <td><button className="btn btn-sec" onClick={() => ver(r.id)}>Ver XML</button></td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Paginacion pagina={pagina} total={lista.data.total} porPagina={POR_PAGINA} onCambiar={setPagina} />
        </>
      )}
      {abierto && (
        <section className="resultado">
          <h2>{abierto.archivo}</h2>
          <p className="suave">{abierto.motivo}</p>
          <pre className="xml">{abierto.contenido || "(vacío)"}</pre>
          <button className="btn btn-sec" onClick={() => setAbierto(null)}>Cerrar</button>
        </section>
      )}
    </>
  );
}

export default function Cargas() {
  const [vista, setVista] = useState("lotes");
  const municipios = useAsync(() => api.municipios());
  if (municipios.cargando) return <Cargando />;
  if (municipios.error) return <ErrorMsg mensaje={municipios.error} onReintentar={municipios.recargar} />;
  return (
    <>
      <h1>Cargas y XML rechazados</h1>
      <Pestanas valor={vista} onCambiar={setVista} opciones={[["lotes", "Lotes cargados"], ["rechazados", "XML rechazados"]]} />
      {vista === "lotes" ? <Lotes municipios={municipios.data} /> : <Rechazados municipios={municipios.data} />}
    </>
  );
}
