import { useState } from "react";

const ESTATUS = {
  "Vigente": { texto: "Vigente", clase: "ok", marca: "✓" },
  "Cancelado": { texto: "Cancelado", clase: "mal", marca: "✕" },
  "No Encontrado": { texto: "No localizado", clase: "alerta", marca: "!" },
  "pendiente": { texto: "Pendiente", clase: "neutro", marca: "…" },
  "error_consulta": { texto: "Sin respuesta del SAT", clase: "neutro", marca: "?" },
};

export const estatusInfo = (e) => ESTATUS[e] || { texto: e, clase: "neutro", marca: "·" };

export function Estatus({ valor }) {
  const i = estatusInfo(valor);
  return (
    <span className={`chip chip-${i.clase}`}>
      <span aria-hidden="true">{i.marca}</span> {i.texto}
    </span>
  );
}

export const dinero = (n) =>
  n == null ? "—" : new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" }).format(n);

export const fecha = (f) =>
  f ? new Date(f).toLocaleDateString("es-MX", { day: "2-digit", month: "short", year: "numeric" }) : "—";

export const TIPO = { nomina: "Nómina", proveedor: "Proveedores" };

export function Cargando() {
  return <p className="aviso" role="status">Cargando…</p>;
}

export function ErrorMsg({ mensaje, onReintentar }) {
  return (
    <div className="aviso aviso-error" role="alert">
      <p>{mensaje}</p>
      {onReintentar && <button className="btn btn-sec" onClick={onReintentar}>Reintentar</button>}
    </div>
  );
}

export function Vacio({ children }) {
  return <p className="aviso">{children}</p>;
}

const NIVELES = {
  alto: { texto: "Alto", clase: "mal", marca: "▲" },
  medio: { texto: "Medio", clase: "alerta", marca: "◆" },
  bajo: { texto: "Bajo", clase: "ok", marca: "●" },
};

export function Riesgo({ nivel, score }) {
  const i = NIVELES[nivel] || NIVELES.bajo;
  return (
    <span className={`chip chip-${i.clase}`}>
      <span aria-hidden="true">{i.marca}</span> {i.texto}{score !== "" && score != null ? ` · ${score}` : ""}
    </span>
  );
}

export const fechaHora = (f) =>
  f ? new Date(f).toLocaleString("es-MX", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";

export const ALERTA_TIPO = {
  cfdi_cancelado: { texto: "CFDI cancelado", clase: "mal" },
  cfdi_no_localizado: { texto: "CFDI no localizado", clase: "alerta" },
  rfc_duplicado: { texto: "RFC en varios municipios", clase: "alerta" },
  empleado_proveedor: { texto: "Empleado y proveedor", clase: "alerta" },
  xml_rechazado: { texto: "XML rechazado", clase: "neutro" },
  riesgo_ia: { texto: "Riesgo alto (IA)", clase: "mal" },
};

export function ChipAlerta({ tipo }) {
  const i = ALERTA_TIPO[tipo] || { texto: tipo, clase: "neutro" };
  return <span className={`chip chip-${i.clase}`}>{i.texto}</span>;
}

export function Pestanas({ valor, opciones, onCambiar }) {
  return (
    <div className="pestanas" role="tablist">
      {opciones.map(([clave, texto]) => (
        <button key={clave} role="tab" aria-selected={valor === clave} onClick={() => onCambiar(clave)}>{texto}</button>
      ))}
    </div>
  );
}

export function Paginacion({ pagina, total, porPagina, onCambiar }) {
  const paginas = Math.max(1, Math.ceil(total / porPagina));
  return (
    <div className="paginacion">
      <button className="btn btn-sec" disabled={pagina === 0} onClick={() => onCambiar(pagina - 1)}>Anterior</button>
      <span>Página {pagina + 1} de {paginas} · {total.toLocaleString("es-MX")} registros</span>
      <button className="btn btn-sec" disabled={pagina + 1 >= paginas} onClick={() => onCambiar(pagina + 1)}>Siguiente</button>
    </div>
  );
}

export function Aviso({ children }) {
  return children ? <p role="status" className="ok-msg">{children}</p> : null;
}

// Marca un registro como revisado/atendido con una nota de seguimiento (RF-20, RF-24, seguimiento de alertas)
export function AccionSeguimiento({ pendiente, textoPositivo, onGuardar }) {
  const [abierto, setAbierto] = useState(false);
  const [nota, setNota] = useState("");
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState(null);

  const guardar = async (estatus) => {
    setTrabajando(true);
    setError(null);
    try {
      await onGuardar(estatus, nota.trim() || null);
      setAbierto(false);
      setNota("");
    } catch (e) {
      setError(e.message);
    } finally {
      setTrabajando(false);
    }
  };

  if (!pendiente) {
    return (
      <>
        <button className="btn btn-sec" disabled={trabajando} onClick={() => guardar("pendiente")}>Reabrir</button>
        {error && <span className="texto-error" role="alert">{error}</span>}
      </>
    );
  }
  if (!abierto) return <button className="btn btn-sec" onClick={() => setAbierto(true)}>{textoPositivo}</button>;
  return (
    <div className="seguimiento">
      <label>Nota de seguimiento (opcional)
        <textarea value={nota} onChange={(e) => setNota(e.target.value)} maxLength={500} rows={2} />
      </label>
      <div className="acciones">
        <button className="btn" disabled={trabajando} onClick={() => guardar(textoPositivo.includes("atendida") ? "atendida" : "revisado")}>
          {trabajando ? "Guardando…" : "Confirmar"}
        </button>
        <button className="btn btn-sec" onClick={() => setAbierto(false)}>Cancelar</button>
      </div>
      {error && <span className="texto-error" role="alert">{error}</span>}
    </div>
  );
}
