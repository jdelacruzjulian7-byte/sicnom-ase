import { useState } from "react";
import { api, useAsync } from "../api";
import { useAuth } from "../auth.jsx";
import { Cargando, ErrorMsg, Paginacion, Vacio, fechaHora } from "../components.jsx";

const POR_PAGINA = 25;

export default function Bitacora() {
  const { esAdmin } = useAuth();
  const [filtros, setFiltros] = useState({ usuario_id: "", modulo: "", resultado: "", desde: "", hasta: "" });
  const [pagina, setPagina] = useState(0);
  const modulos = useAsync(() => api.bitacoraModulos());
  const usuarios = useAsync(() => (esAdmin ? api.usuarios() : Promise.resolve([])));
  const resumen = useAsync(() => (esAdmin ? api.bitacoraResumen() : Promise.resolve(null)));
  const lista = useAsync(() => api.bitacora({ ...filtros, skip: pagina * POR_PAGINA, limit: POR_PAGINA }), [filtros, pagina]);
  const cambiar = (k) => (e) => { setFiltros({ ...filtros, [k]: e.target.value }); setPagina(0); };

  return (
    <>
      <h1>Bitácora</h1>
      <p className="suave">Registro de las operaciones realizadas en el sistema y de los accesos que se rechazaron.</p>
      {resumen.data && resumen.data.denegados_24h > 0 && (
        <p className="aviso aviso-error" role="status">
          <strong>{resumen.data.denegados_24h}</strong> accesos no autorizados o inicios de sesión fallidos en las últimas 24 horas.{" "}
          <button className="btn btn-sec" onClick={() => { setFiltros({ ...filtros, resultado: "denegado" }); setPagina(0); }}>Ver</button>
        </p>
      )}
      <div className="filtros">
        {esAdmin && (
          <label>Usuario
            <select value={filtros.usuario_id} onChange={cambiar("usuario_id")}>
              <option value="">Todos</option>
              {(usuarios.data || []).map((u) => <option key={u.id} value={u.id}>{u.nombre}</option>)}
            </select>
          </label>
        )}
        <label>Módulo
          <select value={filtros.modulo} onChange={cambiar("modulo")}>
            <option value="">Todos</option>
            {(modulos.data || []).map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </label>
        <label>Resultado
          <select value={filtros.resultado} onChange={cambiar("resultado")}>
            <option value="">Todos</option><option value="ok">Correcto</option><option value="denegado">Denegado</option>
          </select>
        </label>
        <label>Desde<input type="date" value={filtros.desde} onChange={cambiar("desde")} /></label>
        <label>Hasta<input type="date" value={filtros.hasta} onChange={cambiar("hasta")} /></label>
      </div>

      {lista.cargando && <Cargando />}
      {lista.error && <ErrorMsg mensaje={lista.error} onReintentar={lista.recargar} />}
      {lista.data && lista.data.items.length === 0 && <Vacio>No hay registros con esos filtros.</Vacio>}
      {lista.data && lista.data.items.length > 0 && (
        <>
          <div className="tabla-wrap">
            <table>
              <thead><tr><th>Fecha y hora</th><th>Usuario</th><th>Módulo</th><th>Acción</th><th>Detalle</th><th>Resultado</th><th>IP</th></tr></thead>
              <tbody>
                {lista.data.items.map((b) => (
                  <tr key={b.id}>
                    <td>{fechaHora(b.fecha)}</td><td>{b.usuario}</td><td>{b.modulo}</td><td>{b.accion}</td>
                    <td className="celda-larga">{b.detalle || "—"}</td>
                    <td><span className={`chip chip-${b.resultado === "ok" ? "ok" : "mal"}`}>{b.resultado === "ok" ? "✓ Correcto" : "✕ Denegado"}</span></td>
                    <td className="mono">{b.ip || "—"}</td>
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
