"""Proveedores (QDV-PG-12): Listado de proveedores (QDV-RG-PG-12_02) y Evaluación de proveedores (QDV-RG-PG-12_03).

El listado tiene un renglón por proveedor con su estado (aprobado, aprobado condicional o desaprobado). Cada
evaluación puntúa de 1 a 3 calidad, plazos, documentación y atención a reclamos; el promedio da el resultado
(≥ 2,5 aprobado; 1,5 a < 2,5 aprobado condicional; < 1,5 desaprobado) y la última evaluación del proveedor
actualiza su estado en el listado. La firma el evaluador designado (parámetro `proveedores_evaluador_user_id`)
desde el sistema; si otro usuario la modifica después, la firma se anula. Las acciones con responsable pasan al
Plan de acción (QDV-RG-PG-02_03).
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import func, select

from app.extensions import db
from app.models import (
    AppParametro,
    Desvio,
    EvaluacionProveedor,
    IngresoStock,
    Proveedor,
    ProveedorCambio,
    SgiDocumento,
    SgiProcedimientoRevision,
    User,
)
from app.services import plan_accion_service as plan
from app.services.fichas_proceso_service import fecha_local, items
from app.services.plan_accion_service import fecha_dmy, parse_fecha
from app.utils.datetime_operacion import now_operacion_naive_local

PROCEDIMIENTO = "QDV-PG-12"
REG_LISTADO = {"codigo": "QDV-RG-PG-12_02", "titulo": "LISTADO DE PROVEEDORES", "revision": "00"}
REG_EVALUACION = {"codigo": "QDV-RG-PG-12_03", "titulo": "EVALUACIÓN DE PROVEEDORES", "revision": "00"}
PARAM_EVALUADOR = "proveedores_evaluador_user_id"

RUBROS: tuple[str, ...] = (
    "Materias primas", "Reactivos de laboratorio", "Insumos", "EPP", "Repuestos", "Transporte", "Calibración",
    "Mantenimiento externo", "Disposición de residuos", "Otros servicios",
)
ESTADOS: tuple[str, ...] = ("Aprobado", "Aprobado condicional", "Desaprobado")
# (clave, criterio, qué se mira). Puntaje de 1 a 3 en cada uno (PG-12, 5.6).
CRITERIOS: tuple[tuple[str, str, str], ...] = (
    ("calidad", "Calidad",
     "Entregas conformes: producto o servicio según la especificación, sin rechazos ni no conformidades."),
    ("plazos", "Cumplimiento de plazos", "Entregas y servicios en la fecha comprometida."),
    ("documentacion", "Documentación",
     "Remito, certificado de calidad por lote, hoja de seguridad y habilitaciones vigentes, según corresponda."),
    ("reclamos", "Atención a reclamos",
     "Respuesta y solución de los reclamos del período. Sin reclamos en el período: 3."),
)
CLAVES_CRITERIOS: tuple[str, ...] = tuple(k for k, _, _ in CRITERIOS)
ESCALA: tuple[tuple[int, str, str], ...] = (
    (3, "Bueno", "Cumple siempre o con desvíos sin importancia."),
    (2, "Regular", "Incumplimientos ocasionales que no afectaron la operación."),
    (1, "Malo", "Incumplimientos frecuentes o que afectaron la calidad, la seguridad o la operación."),
)
# Resultado según el promedio (PG-12, 5.6): (mínimo inclusive, resultado), de mayor a menor.
RESULTADOS: tuple[tuple[float, str], ...] = ((2.5, "Aprobado"), (1.5, "Aprobado condicional"), (0.0, "Desaprobado"))
FILAS_ACCIONES = 3

CAMPO_LABELS: dict[str, str] = {
    "razon_social": "Razón social",
    "cuit": "CUIT",
    "rubro": "Rubro",
    "provee": "Productos o servicios que provee",
    "critico": "Proveedor crítico",
    "contacto": "Contacto",
    "telefono": "Teléfono",
    "email": "Correo",
    "estado": "Estado",
    "fecha_estado": "Fecha del estado",
    "nombres_stock": "Nombres en los ingresos de stock",
    "observaciones": "Observaciones",
    "numero": "N° evaluación",
    "proveedor_id": "Proveedor",
    "periodo": "Período evaluado",
    "fecha": "Fecha de evaluación",
    "evaluador": "Evaluador",
    "calidad": "Calidad",
    "plazos": "Cumplimiento de plazos",
    "documentacion": "Documentación",
    "reclamos": "Atención a reclamos",
    "fundamento": "Fundamento de los puntajes",
    "acciones": "Acciones",
    "firma": "Firma",
    "alta": "Alta",
    "baja": "Baja",
}


def _hoy() -> date:
    return now_operacion_naive_local().date()


def _norm(x: str | None) -> str:
    x = unicodedata.normalize("NFKD", str(x or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", x).strip().lower()


# ------------------------------------------------------------------ evaluador y permisos


def evaluador_user() -> User | None:
    row = db.session.get(AppParametro, PARAM_EVALUADOR)
    if row is None or not str(row.valor or "").isdigit():
        return None
    u = db.session.get(User, int(row.valor))
    return u if u is not None and u.activo else None


def evaluador_nombre() -> str:
    u = evaluador_user()
    return (u.nombre_completo or u.username) if u else ""


def es_evaluador(user: User | None) -> bool:
    ev = evaluador_user()
    return user is not None and ev is not None and int(ev.id) == int(user.id)


def puede_editar(user: User | None) -> bool:
    """Administrador, quien edita documentos del SGI o el evaluador designado (aunque su perfil sea de solo lectura)."""
    from app.auth_utils import user_can_edit_sgi_documentos

    if user is None or not user.activo:
        return False
    return bool(user.is_admin) or user_can_edit_sgi_documentos(user) or es_evaluador(user)


def puede_firmar(e: EvaluacionProveedor, user: User | None) -> bool:
    """Firma el evaluador designado; si no hay uno, el administrador."""
    if user is None or not e.activo or e.firma_at is not None:
        return False
    return es_evaluador(user) if evaluador_user() is not None else bool(user.is_admin)


def firma_texto(e: EvaluacionProveedor | None) -> str:
    if e is None or e.firma_at is None:
        return "Pendiente de firma"
    quien = (e.firma_user.nombre_completo or e.firma_user.username) if e.firma_user else "—"
    return f"Firmado en el sistema por {quien} · {fecha_local(e.firma_at)}"


# ------------------------------------------------------------------ cálculos


def puntajes(e: EvaluacionProveedor | None) -> dict[str, int]:
    if e is None:
        return {}
    return {k: int(getattr(e, k)) for k in CLAVES_CRITERIOS if getattr(e, k) is not None}


def promedio(e: EvaluacionProveedor | None) -> float | None:
    p = puntajes(e)
    return round(sum(p.values()) / len(CLAVES_CRITERIOS), 2) if len(p) == len(CLAVES_CRITERIOS) else None


def resultado_de(prom: float | None) -> str:
    if prom is None:
        return ""
    return next(r for minimo, r in RESULTADOS if prom >= minimo)


def resultado(e: EvaluacionProveedor | None) -> str:
    return resultado_de(promedio(e))


def numero_ar(x: float | None) -> str:
    return "" if x is None else f"{x:.2f}".replace(".", ",")


def acciones(e: EvaluacionProveedor | None) -> list[dict[str, Any]]:
    if e is None:
        return []
    try:
        data = json.loads(e.acciones or "[]")
    except ValueError:
        return []
    return [x for x in data if isinstance(x, dict)]


def plan_numeros(e: EvaluacionProveedor | None) -> dict[int, int]:
    ids = [a["plan_accion_id"] for a in acciones(e) if a.get("plan_accion_id")]
    return {a.id: a.numero for a in (plan.get(i) for i in ids) if a is not None}


def periodos() -> list[str]:
    """Años que se pueden evaluar: el actual y los tres anteriores."""
    y = _hoy().year
    return [str(y - i) for i in range(4)]


def control_cambios() -> list[tuple[str, str, str]]:
    """Emisión inicial con la fecha de aprobación del PG-12 (los registros nacen con el procedimiento)."""
    fa = db.session.scalar(
        select(SgiProcedimientoRevision.fecha_aprobacion)
        .join(SgiDocumento, SgiDocumento.id == SgiProcedimientoRevision.documento_id)
        .where(SgiDocumento.codigo == PROCEDIMIENTO, SgiProcedimientoRevision.estado == "aprobado")
        .order_by(SgiProcedimientoRevision.numero_revision.desc())
        .limit(1)
    )
    return [("00", "Emisión inicial del registro.", fecha_dmy(fa) if fa else f"Con la aprobación del {PROCEDIMIENTO}")]


def labels_context() -> dict[str, Any]:
    return {
        "reg_listado": REG_LISTADO, "reg_evaluacion": REG_EVALUACION, "rubros": RUBROS, "estados": ESTADOS,
        "criterios": CRITERIOS, "escala": ESCALA, "resultados": RESULTADOS, "prov_campo_labels": CAMPO_LABELS,
        "fecha_local": fecha_local, "fecha_dmy": fecha_dmy, "items": items, "puntajes": puntajes, "promedio": promedio,
        "resultado": resultado, "numero_ar": numero_ar, "acciones": acciones, "plan_numeros": plan_numeros,
        "firma_texto": firma_texto, "filas_acciones": FILAS_ACCIONES, "periodos": periodos(),
        "control_cambios": control_cambios(), "evaluador_designado": evaluador_nombre(),
    }


# ------------------------------------------------------------------ historial


def _log(user_id: int | None, campo: str, antes: Any, despues: Any, *, proveedor: Proveedor | None = None,
         evaluacion: EvaluacionProveedor | None = None) -> None:
    db.session.add(
        ProveedorCambio(
            proveedor_id=proveedor.id if proveedor is not None else None,
            evaluacion_id=evaluacion.id if evaluacion is not None else None,
            user_id=user_id,
            campo=campo,
            antes=None if antes in (None, "") else str(antes),
            despues=None if despues in (None, "") else str(despues),
        )
    )


def cambios(*, proveedor: Proveedor | None = None, evaluacion: EvaluacionProveedor | None = None,
            limit: int = 100) -> list[ProveedorCambio]:
    q = select(ProveedorCambio)
    if proveedor is not None:
        q = q.where(ProveedorCambio.proveedor_id == proveedor.id)
    if evaluacion is not None:
        q = q.where(ProveedorCambio.evaluacion_id == evaluacion.id)
    return list(
        db.session.scalars(q.order_by(ProveedorCambio.created_at.desc(), ProveedorCambio.id.desc()).limit(limit)).unique()
    )


# ------------------------------------------------------------------ listado de proveedores


def listar() -> list[Proveedor]:
    return list(db.session.scalars(select(Proveedor).where(Proveedor.activo.is_(True)).order_by(Proveedor.razon_social)))


def get(proveedor_id: int) -> Proveedor | None:
    p = db.session.get(Proveedor, int(proveedor_id))
    return p if p is not None and p.activo else None


def evaluaciones_de(p: Proveedor) -> list[EvaluacionProveedor]:
    return list(
        db.session.scalars(
            select(EvaluacionProveedor)
            .where(EvaluacionProveedor.proveedor_id == p.id, EvaluacionProveedor.activo.is_(True))
            .order_by(EvaluacionProveedor.fecha.desc(), EvaluacionProveedor.numero.desc())
        ).unique()
    )


def ultima_evaluacion(p: Proveedor) -> EvaluacionProveedor | None:
    evs = evaluaciones_de(p)
    return evs[0] if evs else None


def evaluacion_del_periodo(p: Proveedor, periodo: str) -> EvaluacionProveedor | None:
    return next((e for e in evaluaciones_de(p) if e.periodo == periodo), None)


def _limpio_proveedor(data: Any, actual: Proveedor | None) -> tuple[dict[str, Any], list[str]]:
    errores: list[str] = []
    v: dict[str, Any] = {}
    for k, largo in (("razon_social", 255), ("cuit", 20), ("contacto", 255), ("telefono", 60), ("email", 255)):
        v[k] = re.sub(r"\s+", " ", str(data.get(k) or "")).strip()[:largo]
    for k in ("provee", "observaciones"):
        v[k] = str(data.get(k) or "").strip()
    v["rubro"] = str(data.get("rubro") or "").strip()
    v["estado"] = str(data.get("estado") or "").strip()
    v["critico"] = str(data.get("critico") or "").strip().lower() in ("1", "si", "sí", "true", "on")
    nombres: dict[str, str] = {}
    for x in items(str(data.get("nombres_stock") or "")):
        nombres.setdefault(_norm(x), re.sub(r"\s+", " ", x))
    v["nombres_stock"] = "\n".join(nombres.values())
    try:
        v["fecha_estado"] = parse_fecha(data.get("fecha_estado"))
    except ValueError:
        errores.append("Fecha del estado: fecha inválida, usá dd/mm/aaaa.")
        v["fecha_estado"] = None
    if not v["razon_social"]:
        errores.append("La razón social es obligatoria.")
    if v["rubro"] not in RUBROS:
        errores.append("Elegí el rubro de la lista.")
    if v["estado"] not in ESTADOS:
        errores.append("Elegí el estado de la lista.")
    if not v["provee"]:
        errores.append("Indicá qué productos o servicios provee.")
    if v["fecha_estado"] is None and not errores:
        errores.append("La fecha del estado es obligatoria.")
    if v["cuit"] and not re.fullmatch(r"\d{2}-?\d{8}-?\d", v["cuit"]):
        errores.append("CUIT: usá 11 números (con o sin guiones).")
    otros = [p for p in listar() if actual is None or p.id != actual.id]
    if any(_norm(p.razon_social) == _norm(v["razon_social"]) for p in otros):
        errores.append(f"Ya hay un proveedor «{v['razon_social']}» en el listado.")
    tomados = {_norm(n): p.razon_social for p in otros for n in items(p.nombres_stock)}
    for n in items(v["nombres_stock"]):
        if _norm(n) in tomados:
            errores.append(f"«{n}» ya está asociado a {tomados[_norm(n)]}.")
    return v, errores


def _fmt(campo: str, val: Any) -> Any:
    if val in (None, ""):
        return val
    if isinstance(val, date):
        return fecha_dmy(val)
    if isinstance(val, bool):
        return "Sí" if val else "No"
    return val


def crear_proveedor(data: Any, user_id: int | None) -> tuple[Proveedor | None, list[str]]:
    v, errores = _limpio_proveedor(data, None)
    if errores:
        return None, errores
    p = Proveedor(**v)
    db.session.add(p)
    db.session.flush()
    _log(user_id, "alta", None, f"{p.razon_social} ({p.estado})", proveedor=p)
    return p, []


def guardar_proveedor(p: Proveedor, data: Any, user_id: int | None) -> list[str]:
    v, errores = _limpio_proveedor(data, p)
    if errores:
        return errores
    for campo, nuevo in v.items():
        antes = getattr(p, campo)
        if (antes if antes not in ("",) else None) == (nuevo if nuevo not in ("",) else None):
            continue
        setattr(p, campo, nuevo)
        _log(user_id, campo, _fmt(campo, antes), _fmt(campo, nuevo), proveedor=p)
    return []


def baja_proveedor(p: Proveedor, user_id: int | None) -> None:
    p.activo = False
    _log(user_id, "baja", p.razon_social, None, proveedor=p)


def marcas_sin_proveedor() -> list[str]:
    """Nombres usados en los ingresos de stock que no están asociados a ningún proveedor (sin los productos propios)."""
    asociados = {_norm(n) for p in listar() for n in items(p.nombres_stock)}
    marcas = db.session.scalars(select(IngresoStock.marca).group_by(IngresoStock.marca).order_by(IngresoStock.marca))
    return [m for m in marcas if m and m.strip() and _norm(m) not in asociados and _norm(m) != "qdv"]


# ------------------------------------------------------------------ antecedentes para evaluar


def antecedentes(p: Proveedor, periodo: str) -> dict[str, Any]:
    """Lo que el sistema ya sabe del proveedor en el período: ingresos de stock y reportes de NC que lo nombran."""
    nombres = {_norm(n) for n in items(p.nombres_stock)}
    ingresos: list[IngresoStock] = []
    if nombres and periodo.isdigit():
        candidatos = db.session.scalars(
            select(IngresoStock).where(IngresoStock.fecha.like(f"{periodo}-%")).order_by(IngresoStock.fecha)
        )
        ingresos = [i for i in candidatos if _norm(i.marca) in nombres]
    productos: dict[str, dict[str, Any]] = {}
    for i in ingresos:
        d = productos.setdefault(i.producto, {"producto": i.producto, "ingresos": 0, "cantidad": 0.0, "unidad": i.unidad or ""})
        d["ingresos"] += 1
        d["cantidad"] += float(i.cantidad or 0)
    claves = {_norm(p.razon_social), *nombres}
    claves = {c for c in claves if len(c) >= 4}
    desvios: list[Desvio] = []
    if periodo.isdigit() and claves:
        y = int(periodo)
        candidatos = db.session.scalars(
            select(Desvio).where(Desvio.activo.is_(True), Desvio.fecha >= date(y, 1, 1), Desvio.fecha <= date(y, 12, 31))
            .order_by(Desvio.numero)
        )
        for d in candidatos:
            texto = _norm(" ".join((d.descripcion or "", d.fuentes or "", d.requisito or "", d.causa_raiz or "")))
            if any(c in texto for c in claves):
                desvios.append(d)
    return {"ingresos": len(ingresos), "productos": list(productos.values()), "desvios": desvios,
            "primera": ingresos[0].fecha if ingresos else "", "ultima": ingresos[-1].fecha if ingresos else ""}


def pendientes_de_evaluar(periodo: str) -> list[Proveedor]:
    """Proveedores con ingresos de stock en el período y sin evaluación de ese período."""
    return [p for p in listar() if evaluacion_del_periodo(p, periodo) is None and antecedentes(p, periodo)["ingresos"]]


# ------------------------------------------------------------------ evaluaciones


def listar_evaluaciones() -> list[EvaluacionProveedor]:
    return list(
        db.session.scalars(
            select(EvaluacionProveedor)
            .where(EvaluacionProveedor.activo.is_(True))
            .order_by(EvaluacionProveedor.numero.desc())
        ).unique()
    )


def get_evaluacion(evaluacion_id: int) -> EvaluacionProveedor | None:
    e = db.session.get(EvaluacionProveedor, int(evaluacion_id))
    return e if e is not None and e.activo else None


def _acciones_form(data: Any, errores: list[str]) -> list[dict[str, Any]]:
    if hasattr(data, "getlist"):
        crudas = [
            {"accion": data.get(f"acc_accion_{i}"), "responsable": data.get(f"acc_responsable_{i}"),
             "fecha": data.get(f"acc_fecha_{i}"), "plan_accion_id": data.get(f"acc_plan_{i}")}
            for i in range(int(data.get("acc_filas") or 0))
        ]
    else:
        crudas = list(data.get("acciones") or [])
    out: list[dict[str, Any]] = []
    for i, cruda in enumerate(crudas):
        fila: dict[str, Any] = {
            k: re.sub(r"\s+", " ", str(cruda.get(k) or "")).strip()[:255] for k in ("accion", "responsable", "fecha")
        }
        if not any(fila.values()):
            continue
        if not all(fila.values()):
            errores.append(f"Acciones, renglón {i + 1}: completá acción, responsable y fecha.")
        if fila["fecha"]:
            try:
                fila["fecha"] = fecha_dmy(parse_fecha(fila["fecha"]))
            except ValueError:
                errores.append(f"Acciones, renglón {i + 1}: fecha inválida, usá dd/mm/aaaa.")
        if str(cruda.get("plan_accion_id") or "").isdigit():
            fila["plan_accion_id"] = int(cruda["plan_accion_id"])
        out.append(fila)
    return out


def _limpio_evaluacion(data: Any, actual: EvaluacionProveedor | None) -> tuple[dict[str, Any], list[str]]:
    errores: list[str] = []
    v: dict[str, Any] = {}
    pid = str(data.get("proveedor_id") or "").strip()
    prov = get(int(pid)) if pid.isdigit() else None
    if prov is None:
        errores.append("Elegí el proveedor del listado.")
    v["proveedor_id"] = prov.id if prov else None
    v["periodo"] = str(data.get("periodo") or "").strip()
    if v["periodo"] not in periodos() and not (actual is not None and v["periodo"] == actual.periodo):
        errores.append("Elegí el período de la lista.")
    try:
        v["fecha"] = parse_fecha(data.get("fecha"))
    except ValueError:
        errores.append("Fecha de evaluación: fecha inválida, usá dd/mm/aaaa.")
        v["fecha"] = None
    else:
        if v["fecha"] is None:
            errores.append("La fecha de evaluación es obligatoria.")
        elif v["fecha"] > _hoy():
            errores.append("La fecha de evaluación no puede ser futura.")
    v["evaluador"] = re.sub(r"\s+", " ", str(data.get("evaluador") or "")).strip()[:255]
    if not v["evaluador"]:
        errores.append("El evaluador es obligatorio.")
    for k, nombre, _ in CRITERIOS:
        raw = str(data.get(k) or "").strip()
        if raw not in ("1", "2", "3"):
            errores.append(f"{nombre}: elegí un puntaje de 1 a 3.")
            v[k] = None
        else:
            v[k] = int(raw)
    v["fundamento"] = str(data.get("fundamento") or "").strip()
    if not v["fundamento"]:
        errores.append("Escribí el fundamento de los puntajes (en qué te basaste).")
    filas = _acciones_form(data, errores)
    if actual is not None:
        plan.conservar_ids(acciones(actual), filas)
    v["acciones"] = json.dumps(filas, ensure_ascii=False)
    prom = None if any(v[k] is None for k in CLAVES_CRITERIOS) else sum(v[k] for k in CLAVES_CRITERIOS) / len(CLAVES_CRITERIOS)
    if prom is not None and resultado_de(prom) != "Aprobado" and not filas:
        errores.append(
            f"Resultado {resultado_de(prom).lower()}: cargá al menos una acción (comunicación al proveedor, "
            "seguimiento, plan de mejora o suspensión de compras)."
        )
    if prov is not None and v["periodo"]:
        otra = evaluacion_del_periodo(prov, v["periodo"])
        if otra is not None and (actual is None or otra.id != actual.id):
            errores.append(f"{prov.razon_social} ya tiene la evaluación N° {otra.numero} del período {v['periodo']}.")
    return v, errores


def _fmt_ev(campo: str, val: Any) -> Any:
    if val in (None, ""):
        return val
    if campo == "fecha":
        return fecha_dmy(val)
    if campo == "proveedor_id":
        p = db.session.get(Proveedor, int(val))
        return p.razon_social if p else val
    if campo == "acciones":
        return "\n".join(f"{a['accion']} — {a['responsable']} — {a['fecha']}" for a in json.loads(val)) or None
    return val


def _sincronizar_plan(e: EvaluacionProveedor, user_id: int | None) -> None:
    filas = acciones(e)
    base = {
        "origen": "Evaluación", "fecha_deteccion": e.fecha, "tipo_hallazgo": "Otros", "tipo_accion": "Acción de control",
        "causa_raiz": "No aplica",
        "requisito": f"{REG_EVALUACION['codigo']} Evaluación N° {e.numero} ({e.proveedor.razon_social})"[:255],
    }
    plan.sincronizar_filas(filas, base, user_id)
    e.acciones = json.dumps(filas, ensure_ascii=False)


def actualizar_estado(p: Proveedor, user_id: int | None) -> None:
    """El estado del proveedor en el listado es el resultado de su última evaluación."""
    ult = ultima_evaluacion(p)
    if ult is None or not resultado(ult):
        return
    nuevo, fecha = resultado(ult), ult.fecha
    if (p.estado, p.fecha_estado) == (nuevo, fecha):
        return
    _log(user_id, "estado", f"{p.estado} ({fecha_dmy(p.fecha_estado)})", f"{nuevo} ({fecha_dmy(fecha)}) — evaluación N° {ult.numero}",
         proveedor=p)
    p.estado, p.fecha_estado = nuevo, fecha


def _firmar(e: EvaluacionProveedor, user: User) -> None:
    e.firma_user_id = int(user.id)
    e.firma_user = user
    e.firma_at = datetime.now(timezone.utc)
    _log(int(user.id), "firma", None, f"Firmó {user.nombre_completo or user.username}", evaluacion=e)


def crear_evaluacion(data: Any, user: User | None) -> tuple[EvaluacionProveedor | None, list[str]]:
    v, errores = _limpio_evaluacion(data, None)
    if errores:
        return None, errores
    uid = int(user.id) if user else None
    numero = (db.session.scalar(select(func.max(EvaluacionProveedor.numero))) or 0) + 1
    e = EvaluacionProveedor(numero=numero, **v)
    db.session.add(e)
    db.session.flush()
    db.session.refresh(e)
    _log(uid, "alta", None, f"N° {numero}: {e.proveedor.razon_social} {e.periodo} — {resultado(e)}", evaluacion=e)
    _sincronizar_plan(e, uid)
    if user is not None and puede_firmar(e, user):
        _firmar(e, user)
    db.session.flush()
    actualizar_estado(e.proveedor, uid)
    return e, []


def guardar_evaluacion(e: EvaluacionProveedor, data: Any, user: User | None) -> list[str]:
    """Si cambió algo y estaba firmada, la firma se anula; si guarda el evaluador designado, queda firmada de nuevo."""
    v, errores = _limpio_evaluacion(data, e)
    if errores:
        return errores
    uid = int(user.id) if user else None
    proveedor_antes = e.proveedor
    cambio = False
    for campo, nuevo in v.items():
        antes = getattr(e, campo)
        if campo == "acciones" and json.loads(antes or "[]") == json.loads(nuevo):
            continue
        if (antes if antes != "" else None) == (nuevo if nuevo != "" else None):
            continue
        setattr(e, campo, nuevo)
        cambio = True
        _log(uid, campo, _fmt_ev(campo, antes), _fmt_ev(campo, nuevo), evaluacion=e)
    if not cambio:
        return []
    db.session.flush()
    db.session.refresh(e)
    _sincronizar_plan(e, uid)
    if e.firma_at is not None:
        _log(uid, "firma", firma_texto(e), "Anulada porque se modificó la evaluación: hay que volver a firmar.", evaluacion=e)
        e.firma_at, e.firma_user_id, e.firma_user = None, None, None
    if user is not None and puede_firmar(e, user):
        _firmar(e, user)
    db.session.flush()
    actualizar_estado(e.proveedor, uid)
    if proveedor_antes is not None and proveedor_antes.id != e.proveedor_id:
        actualizar_estado(proveedor_antes, uid)
    return []


def firmar(e: EvaluacionProveedor, user: User) -> str:
    if not puede_firmar(e, user):
        raise ValueError("Esta evaluación ya está firmada o no te toca firmarla.")
    _firmar(e, user)
    return f"Listo, firmaste la evaluación N° {e.numero} de {e.proveedor.razon_social}."


def baja_evaluacion(e: EvaluacionProveedor, user_id: int | None) -> None:
    e.activo = False
    _log(user_id, "baja", f"N° {e.numero}: {e.proveedor.razon_social} {e.periodo}", None, evaluacion=e)
    db.session.flush()
    actualizar_estado(e.proveedor, user_id)
