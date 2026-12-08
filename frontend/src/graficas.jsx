import { Link } from "react-router-dom";

// Tarjeta de indicador. `tono`: ok | alerta | mal | neutro. Si trae `enlace`, toda la tarjeta lleva a esa pantalla.
export function Tarjeta({ etiqueta, valor, detalle, tono = "neutro", enlace }) {
  const cuerpo = (
    <>
      <span className="tarjeta-etiqueta">{etiqueta}</span>
      <strong className="tarjeta-valor">{valor}</strong>
      {detalle && <span className="tarjeta-detalle">{detalle}</span>}
    </>
  );
  return enlace
    ? <Link to={enlace} className={`tarjeta tarjeta-${tono} tarjeta-enlace`}>{cuerpo}</Link>
    : <div className={`tarjeta tarjeta-${tono}`}>{cuerpo}</div>;
}

export const Tarjetas = ({ children }) => <div className="tarjetas">{children}</div>;

// Barras horizontales con el número siempre escrito (la barra no es lo único que comunica el valor).
export function Barras({ filas, maximo, formato = (v) => v.toLocaleString("es-MX"), vacio = "Sin datos." }) {
  const tope = maximo ?? Math.max(1, ...filas.map((f) => f.valor));
  if (filas.length === 0) return <p className="aviso">{vacio}</p>;
  return (
    <ul className="barras">
      {filas.map((f) => (
        <li key={f.etiqueta}>
          <span className="barras-etiqueta">{f.etiqueta}</span>
          <span className="barras-pista" aria-hidden="true">
            <span className={`barras-relleno barras-${f.tono || "neutro"}`} style={{ width: `${Math.min(100, (100 * f.valor) / tope)}%` }} />
          </span>
          <span className="barras-valor">{formato(f.valor)}</span>
        </li>
      ))}
    </ul>
  );
}

const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const etiquetaMes = (m) => `${MESES[Number(m.slice(5, 7)) - 1]} ${m.slice(2, 4)}`;

export function ColumnasPorMes({ datos }) {
  const tope = Math.max(1, ...datos.map((d) => d.comprobantes));
  const resumen = datos.map((d) => `${etiquetaMes(d.mes)}: ${d.comprobantes}`).join(", ");
  return (
    <div className="columnas" role="img" aria-label={`Comprobantes recibidos por mes. ${resumen}`}>
      {datos.map((d) => (
        <div key={d.mes} className="columna">
          <span className="columna-valor">{d.comprobantes.toLocaleString("es-MX")}</span>
          <span className="columna-barra" style={{ height: `${Math.max(2, (100 * d.comprobantes) / tope)}px` }} />
          <span className="columna-mes">{etiquetaMes(d.mes)}</span>
        </div>
      ))}
    </div>
  );
}

export const pct = (v) => `${(v ?? 0).toLocaleString("es-MX", { maximumFractionDigits: 1 })} %`;
