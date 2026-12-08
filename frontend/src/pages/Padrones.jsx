import { useState } from "react";
import { api, useAsync } from "../api";
import { Cargando, ErrorMsg, Pestanas, Paginacion, Vacio, dinero, fecha } from "../components.jsx";

const POR_PAGINA = 25;

function Tabla({ tipo, municipios }) {
  const [municipioId, setMunicipioId] = useState("");
  const [texto, setTexto] = useState("");
  const [q, setQ] = useState("");
  const [pagina, setPagina] = useState(0);
  const lista = useAsync(
    () => (tipo === "empleados" ? api.empleados : api.proveedores)({ municipio_id: municipioId, q, skip: pagina * POR_PAGINA, limit: POR_PAGINA }),
    [tipo, municipioId, q, pagina]
  );
  const buscar = (e) => { e.preventDefault(); setQ(texto.trim()); setPagina(0); };

  return (
    <>
      <div className="filtros">
        <label>Municipio
          <select value={municipioId} onChange={(e) => { setMunicipioId(e.target.value); setPagina(0); }}>
            <option value="">Todos</option>
            {municipios.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
          </select>
        </label>
        <form onSubmit={buscar} className="en-linea filtros-busqueda">
          <label>{tipo === "empleados" ? "RFC, nombre o CURP" : "RFC o razón social"}
            <input value={texto} onChange={(e) => setTexto(e.target.value)} />
          </label>
          <button className="btn btn-sec">Buscar</button>
        </form>
      </div>
      {lista.cargando && <Cargando />}
      {lista.error && <ErrorMsg mensaje={lista.error} onReintentar={lista.recargar} />}
      {lista.data && lista.data.items.length === 0 && (
        <Vacio>No hay registros. El padrón se arma con los comprobantes cargados, sin contar los cancelados ni los no localizados.</Vacio>
      )}
      {lista.data && lista.data.items.length > 0 && (
        <>
          <div className="tabla-wrap">
            {tipo === "empleados" ? (
              <table>
                <thead><tr><th>Municipio</th><th>RFC</th><th>Nombre</th><th>CURP</th><th>Último periodo</th>
                  <th className="num">Percibido en el periodo</th><th className="num">Total acumulado</th><th className="num">CFDI</th></tr></thead>
                <tbody>
                  {lista.data.items.map((e) => (
                    <tr key={e.id}><td>{e.municipio}</td><td className="mono">{e.rfc}</td><td>{e.nombre || "—"}</td>
                      <td className="mono">{e.curp || "—"}</td><td>{e.periodo || "—"}</td>
                      <td className="num">{dinero(e.monto_periodo)}</td><td className="num">{dinero(e.total_acumulado)}</td><td className="num">{e.cfdis}</td></tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <table>
                <thead><tr><th>Municipio</th><th>RFC</th><th>Razón social</th><th>Último concepto</th><th>Última factura</th>
                  <th className="num">Monto facturado</th><th className="num">CFDI</th></tr></thead>
                <tbody>
                  {lista.data.items.map((p) => (
                    <tr key={p.id}><td>{p.municipio}</td><td className="mono">{p.rfc}</td><td>{p.razon_social || "—"}</td>
                      <td>{p.ultimo_concepto || "—"}</td><td>{fecha(p.ultima_fecha)}</td>
                      <td className="num">{dinero(p.monto_facturado)}</td><td className="num">{p.cfdis}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
          <Paginacion pagina={pagina} total={lista.data.total} porPagina={POR_PAGINA} onCambiar={setPagina} />
        </>
      )}
    </>
  );
}

export default function Padrones() {
  const [vista, setVista] = useState("empleados");
  const municipios = useAsync(() => api.municipios());
  if (municipios.cargando) return <Cargando />;
  if (municipios.error) return <ErrorMsg mensaje={municipios.error} onReintentar={municipios.recargar} />;
  return (
    <>
      <h1>Empleados y proveedores</h1>
      <Pestanas valor={vista} onCambiar={setVista} opciones={[["empleados", "Empleados"], ["proveedores", "Proveedores"]]} />
      <Tabla key={vista} tipo={vista} municipios={municipios.data} />
    </>
  );
}
