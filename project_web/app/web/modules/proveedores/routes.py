from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.auth_utils import current_user, login_required, user_can_access_sgi
from app.extensions import db
from app.services import proveedores_service as svc

bp = Blueprint("proveedores", __name__, url_prefix="/sgi/proveedores")


def _acceso():
    """(usuario, puede_editar, es_admin, redirect|None). Ven quienes acceden al SGI; cargan SGI y el evaluador designado."""
    u = current_user()
    if not user_can_access_sgi(u) and not svc.es_evaluador(u):
        flash("No tenés permiso para ver los proveedores.", "warning")
        return None, False, False, redirect(url_for("main.dashboard"))
    return u, svc.puede_editar(u), bool(u.is_admin), None


def _periodo() -> str:
    p = request.args.get("periodo") or ""
    return p if p in svc.periodos() else svc.periodos()[0]


# ------------------------------------------------------------------ listado (PG-12_02)


@bp.get("/")
@login_required
def hub():
    u, puede_editar, es_admin, redir = _acceso()
    if redir is not None:
        return redir
    periodo = _periodo()
    provs = svc.listar()
    return render_template(
        "proveedores/listado.html", proveedores=provs, blanco=False, puede_editar=puede_editar, periodo=periodo,
        ultima={p.id: svc.ultima_evaluacion(p) for p in provs},
        del_periodo={p.id: svc.evaluacion_del_periodo(p, periodo) for p in provs},
        pendientes={p.id for p in svc.pendientes_de_evaluar(periodo)},
        sin_proveedor=svc.marcas_sin_proveedor() if puede_editar else [],
        **svc.labels_context(),
    )


@bp.get("/en-blanco")
@login_required
def en_blanco():
    u, _, _, redir = _acceso()
    if redir is not None:
        return redir
    return render_template(
        "proveedores/listado.html", proveedores=[], blanco=True, puede_editar=False, periodo=svc.periodos()[0],
        ultima={}, del_periodo={}, pendientes=set(), sin_proveedor=[], **svc.labels_context(),
    )


def _hoja_proveedor(**kw):
    p = kw.get("prov")
    periodo = _periodo()
    kw.setdefault("historial", None)
    kw.setdefault("previo", None)
    return render_template(
        "proveedores/proveedor.html", periodo=periodo,
        evaluaciones=svc.evaluaciones_de(p) if p else [],
        ant=svc.antecedentes(p, periodo) if p else None,
        sin_proveedor=svc.marcas_sin_proveedor() if kw.get("editar") else [],
        **kw, **svc.labels_context(),
    )


@bp.route("/nuevo", methods=["GET", "POST"])
@login_required
def nuevo():
    u, puede_editar, es_admin, redir = _acceso()
    if redir is not None:
        return redir
    if not puede_editar:
        flash("No tenés permiso para cargar proveedores.", "warning")
        return redirect(url_for("proveedores.hub"))
    if request.method == "POST":
        p, errs = svc.crear_proveedor(request.form, u.id)
        if errs or p is None:
            db.session.rollback()
            for e in errs:
                flash(e, "danger")
            return _hoja_proveedor(prov=None, editar=True, puede_editar=True, es_admin=es_admin, previo=request.form)
        db.session.commit()
        flash(f"{p.razon_social} agregado al listado de proveedores.", "success")
        return redirect(url_for("proveedores.ver", proveedor_id=p.id))
    return _hoja_proveedor(prov=None, editar=True, puede_editar=True, es_admin=es_admin)


@bp.route("/<int:proveedor_id>", methods=["GET", "POST"])
@login_required
def ver(proveedor_id: int):
    u, puede_editar, es_admin, redir = _acceso()
    if redir is not None:
        return redir
    p = svc.get(proveedor_id)
    if p is None:
        abort(404)
    if request.method == "POST":
        if not puede_editar:
            flash("No tenés permiso para editar proveedores.", "warning")
            return redirect(url_for("proveedores.ver", proveedor_id=p.id))
        errs = svc.guardar_proveedor(p, request.form, u.id)
        if errs:
            db.session.rollback()
            for e in errs:
                flash(e, "danger")
            return _hoja_proveedor(prov=p, editar=True, puede_editar=True, es_admin=es_admin, previo=request.form)
        db.session.commit()
        flash(f"{p.razon_social} guardado.", "success")
        return redirect(url_for("proveedores.ver", proveedor_id=p.id))
    return _hoja_proveedor(
        prov=p, editar=puede_editar and request.args.get("editar") == "1", puede_editar=puede_editar, es_admin=es_admin,
        historial=svc.cambios(proveedor=p) if request.args.get("historial") == "1" else None,
    )


@bp.post("/<int:proveedor_id>/baja")
@login_required
def baja(proveedor_id: int):
    u, _, es_admin, redir = _acceso()
    if redir is not None:
        return redir
    p = svc.get(proveedor_id)
    if p is None:
        abort(404)
    if not es_admin:
        flash("Solo el administrador da de baja proveedores. Un proveedor desaprobado sigue en el listado.", "warning")
        return redirect(url_for("proveedores.ver", proveedor_id=p.id))
    svc.baja_proveedor(p, u.id)
    db.session.commit()
    flash(f"{p.razon_social} dado de baja del listado. Queda en el historial.", "success")
    return redirect(url_for("proveedores.hub"))


# ------------------------------------------------------------------ evaluaciones (PG-12_03)


@bp.get("/evaluaciones/")
@login_required
def evaluaciones():
    u, puede_editar, es_admin, redir = _acceso()
    if redir is not None:
        return redir
    periodo = _periodo()
    return render_template(
        "proveedores/evaluaciones.html", evaluaciones=svc.listar_evaluaciones(), puede_editar=puede_editar,
        periodo=periodo, pendientes=svc.pendientes_de_evaluar(periodo), **svc.labels_context(),
    )


def _hoja_evaluacion(**kw):
    ev = kw.get("ev")
    prov = ev.proveedor if ev is not None else kw.pop("prov", None)
    periodo = (ev.periodo if ev is not None else None) or kw.pop("periodo", None) or svc.periodos()[0]
    kw.setdefault("historial", None)
    kw.setdefault("previo", None)
    kw.setdefault("puede_firmar", bool(ev) and svc.puede_firmar(ev, current_user()))
    return render_template(
        "proveedores/evaluacion.html", prov=prov, periodo_sel=periodo,
        ant=svc.antecedentes(prov, periodo) if prov else None,
        proveedores=svc.listar() if kw.get("editar") else [],
        **kw, **svc.labels_context(),
    )


@bp.get("/evaluaciones/en-blanco")
@login_required
def evaluacion_en_blanco():
    u, _, _, redir = _acceso()
    if redir is not None:
        return redir
    return _hoja_evaluacion(ev=None, blanco=True, editar=False, puede_editar=False, es_admin=False)


@bp.route("/evaluaciones/nueva", methods=["GET", "POST"])
@login_required
def evaluacion_nueva():
    u, puede_editar, es_admin, redir = _acceso()
    if redir is not None:
        return redir
    if not puede_editar:
        flash("No tenés permiso para cargar evaluaciones de proveedores.", "warning")
        return redirect(url_for("proveedores.evaluaciones"))
    if request.method == "POST":
        ev, errs = svc.crear_evaluacion(request.form, u)
        if errs or ev is None:
            db.session.rollback()
            for e in errs:
                flash(e, "danger")
            pid = request.form.get("proveedor_id") or ""
            return _hoja_evaluacion(
                ev=None, blanco=False, editar=True, puede_editar=True, es_admin=es_admin, previo=request.form,
                prov=svc.get(int(pid)) if pid.isdigit() else None, periodo=request.form.get("periodo"),
            )
        db.session.commit()
        flash(f"Evaluación N° {ev.numero} cargada: {ev.proveedor.razon_social} queda {svc.resultado(ev).lower()}."
              + ("" if ev.firma_at else " Falta la firma del evaluador."), "success")
        return redirect(url_for("proveedores.evaluacion_ver", evaluacion_id=ev.id))
    pid = request.args.get("proveedor_id") or ""
    return _hoja_evaluacion(
        ev=None, blanco=False, editar=True, puede_editar=True, es_admin=es_admin,
        prov=svc.get(int(pid)) if pid.isdigit() else None, periodo=_periodo(),
    )


@bp.route("/evaluaciones/<int:evaluacion_id>", methods=["GET", "POST"])
@login_required
def evaluacion_ver(evaluacion_id: int):
    u, puede_editar, es_admin, redir = _acceso()
    if redir is not None:
        return redir
    ev = svc.get_evaluacion(evaluacion_id)
    if ev is None:
        abort(404)
    if request.method == "POST":
        if not puede_editar:
            flash("No tenés permiso para editar evaluaciones de proveedores.", "warning")
            return redirect(url_for("proveedores.evaluacion_ver", evaluacion_id=ev.id))
        errs = svc.guardar_evaluacion(ev, request.form, u)
        if errs:
            db.session.rollback()
            for e in errs:
                flash(e, "danger")
            return _hoja_evaluacion(ev=ev, blanco=False, editar=True, puede_editar=True, es_admin=es_admin,
                                    previo=request.form)
        db.session.commit()
        flash(f"Evaluación N° {ev.numero} guardada." + ("" if ev.firma_at else " Falta la firma del evaluador."), "success")
        return redirect(url_for("proveedores.evaluacion_ver", evaluacion_id=ev.id))
    return _hoja_evaluacion(
        ev=ev, blanco=False, editar=puede_editar and request.args.get("editar") == "1", puede_editar=puede_editar,
        es_admin=es_admin, historial=svc.cambios(evaluacion=ev) if request.args.get("historial") == "1" else None,
    )


@bp.post("/evaluaciones/<int:evaluacion_id>/firmar")
@login_required
def evaluacion_firmar(evaluacion_id: int):
    u, _, _, redir = _acceso()
    if redir is not None:
        return redir
    ev = svc.get_evaluacion(evaluacion_id)
    if ev is None:
        abort(404)
    try:
        msg = svc.firmar(ev, u)
    except ValueError as exc:
        flash(str(exc), "warning")
    else:
        db.session.commit()
        flash(msg, "success")
    return redirect(url_for("proveedores.evaluacion_ver", evaluacion_id=ev.id))


@bp.post("/evaluaciones/<int:evaluacion_id>/baja")
@login_required
def evaluacion_baja(evaluacion_id: int):
    u, _, es_admin, redir = _acceso()
    if redir is not None:
        return redir
    ev = svc.get_evaluacion(evaluacion_id)
    if ev is None:
        abort(404)
    if not es_admin:
        flash("Solo el administrador da de baja evaluaciones de proveedores.", "warning")
        return redirect(url_for("proveedores.evaluacion_ver", evaluacion_id=ev.id))
    svc.baja_evaluacion(ev, u.id)
    db.session.commit()
    flash(f"Evaluación N° {ev.numero} dada de baja. Queda en el historial.", "success")
    return redirect(url_for("proveedores.evaluaciones"))
