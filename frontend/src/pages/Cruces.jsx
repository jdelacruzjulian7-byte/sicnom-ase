import { useState } from "react";
import { api, useAsync } from "../api";
import { useAuth } from "../auth.jsx";
import { AccionSeguimiento, Aviso, Cargando, ErrorMsg, Paginacion, Vacio, dinero } from "../components.jsx";

const POR_PAGINA = 20;
const TIPO = { municipio_duplicado: "RFC en varios municipios", empleado_proveedor: "Empleado y proveedor" };

export default function Cruces() {
  const { puede, puedeAtender } = useAuth();
  const [filtros, setFiltros] = useState({ tipo: "", estatus: "pendiente", municipio_id: "" });
  const [texto, setTexto] = useState("");
  const [q, setQ] = useState("");
  const [pagina, setPagina] = useState(0);
  const [trabajando, setTrabajando] = useState(false);
  const [aviso, setAviso] = useState(null);
  const [fallo, setFallo] = useState(null);
  const municipios = useAsync(() => api.municipios());
  const resumen = useAsync(() => api.crucesResumen());
  const lista = useAsync(() => api.cruces({ ...filtros, q, skip: pagina * POR_PAGINA, limit: POR_PAGINA }), [filtros, q, pagina]);

  const cambiar = (k) => (e) => { setFiltros({ ...filtros, [k]: e.target.value }); setPagina(0); };
  const buscar = (e) => { e.preventDefault(); setQ(texto.trim().toUpperCase()); setPagina(0); };
  const refrescar = () => { lista.recargar(); resumen.recargar(); };

  const ejecutar = async () => {
    setTrabajando(true);
    setFallo(null);
    setAviso(null);
    try {
      const r = await api.ejecutarCruces();
      setAviso(`Cruce terminado: ${r.cruces.municipio_duplicado} coincidencias entre municipios y ${r.cruces.empleado_proveedor} empleado-proveedor (${r.cruces.nuevos} nuevas).`);
      refrescar();
    } catch (e) {
      setFallo(e.message);
    } finally {
      setTrabajando(false);
    }
  };

  const r = resumen.data;
  return (
    <>
      <h1>Cruces de RFC</h1>
      <p className="suave">
        Detecta el mismo RFC con nómina en más de un municipio durante el mismo mes, y RFC que aparecen a la vez como empleado y como proveedor.
        Una coincidencia es un indicio para revisar, no una irregularidad confirmada.
      </p>
      {r && <p><strong>{r.pendientes}</strong> pendientes de revisión · {r.revisadas} revisadas</p>}
      {puede("cruces") && (
        <>
          <button className="btn" onClick={ejecutar} disabled={trabajando}>{trabajando ? "Ejecutando…" : "Ejecutar cruce de RFC"}</button>
          <Aviso>{aviso}</Aviso>
        </>
      )}
      {fallo && <ErrorMsg mensaje={fallo} />}

      <div className="filtros">
        <label>Tipo
          <select value={filtros.tipo} onChange={cambiar("tipo")}>
            <option value="">Todos</option><option value="municipio_duplicado">RFC en varios municipios</option>
            <option value="empleado_proveedor">Empleado y proveedor</option>
          </select>
        </label>
        <label>Estatus
          <select value={filtros.estatus} onChange={cambiar("estatus")}>
            <option value="pendiente">Pendientes</option><option value="revisado">Revisadas</option><option value="">Todas</option>
          </select>
        </label>
        <label>Municipio
          <select value={filtros.municipio_id} onChange={cambiar("municipio_id")}>
            <option value="">Todos</option>
            {(municipios.data || []).map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
          </select>
        </label>
        <form onSubmit={buscar} className="en-linea filtros-busqueda">
          <label>RFC<input value={texto} onChange={(e) => setTexto(e.target.value)} maxLength={13} /></label>
          <button className="btn btn-sec">Buscar</button>
        </form>
      </div>

      {lista.cargando && <Cargando />}
      {lista.error && <ErrorMsg mensaje={lista.error} onReintentar={lista.recargar} />}
      {lista.data && lista.data.items.length === 0 && <Vacio>No hay coincidencias con esos filtros.</Vacio>}
      {lista.data && lista.data.items.length > 0 && (
        <>
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Tipo</th><th>Mes</th><th>RFC</th><th>Detalle</th><th className="num">Monto</th><th>Estatus</th>{puedeAtender && <th>Seguimiento</th>}</tr></thead>
              <tbody>
                {lista.data.items.map((c) => (
                  <tr key={c.id}>
                    <td>{TIPO[c.tipo]}</td><td>{c.periodo || "—"}</td><td className="mono">{c.rfc}</td>
                    <td className="celda-larga">{c.detalle}{c.nota && <><br /><em className="suave">Nota: {c.nota}</em></>}</td>
                    <td className="num">{dinero(c.monto)}</td>
                    <td>{c.estatus === "revisado" ? "Revisada" : "Pendiente"}</td>
                    {puedeAtender && (
                      <td className="celda-larga">
                        <AccionSeguimiento pendiente={c.estatus !== "revisado"} textoPositivo="Marcar como revisada"
                                           onGuardar={async (estatus, nota) => { await api.revisarCruce(c.id, estatus, nota); refrescar(); }} />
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
