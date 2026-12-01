from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask
from flask_wtf.csrf import CSRFError

from config import get_config_dict
from app.extensions import csrf, db, limiter


def create_app() -> Flask:
    base_dir = Path(__file__).resolve().parent.parent
    # En local, .env fija SECRET_KEY / DATABASE_URL. No pisar FLASK_ENV o ENV ya definidos en el proceso
    # (p. ej. pytest o el shell exportó FLASK_ENV=testing antes de importar esta app).
    _flask_env = os.environ.get("FLASK_ENV")
    _env_name = os.environ.get("ENV")
    load_dotenv(base_dir / ".env", override=True)
    if _flask_env is not None:
        os.environ["FLASK_ENV"] = _flask_env
    if _env_name is not None:
        os.environ["ENV"] = _env_name

    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )

    app.config.from_mapping(get_config_dict(base_dir))
    app.config.setdefault("PERMANENT_SESSION_LIFETIME", timedelta(days=14))

    if app.config.get("USE_PROXY_FIX") and not app.config.get("TESTING"):
        from werkzeug.middleware.proxy_fix import ProxyFix

        # Render / reverse proxy: respeta X-Forwarded-Proto para evitar bucles http↔https.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    @app.before_request
    def _normalize_https_behind_proxy():
        from flask import request

        if app.config.get("TESTING"):
            return None
        if (app.config.get("PREFERRED_URL_SCHEME") or "").lower() != "https":
            return None
        if (request.headers.get("X-Forwarded-Proto") or "").lower() == "https":
            request.environ["wsgi.url_scheme"] = "https"
        return None

    if app.config.get("DEBUG"):
        sk = (app.config.get("SECRET_KEY") or "").strip()
        if sk in ("", "dev-only-change-me"):
            app.logger.warning(
                "SECRET_KEY débil o por defecto: copiá .env.example a .env y definí SECRET_KEY para desarrollo."
            )

    db.init_app(app)
    limiter.init_app(app)
    csrf.init_app(app)

    @app.before_request
    def _dev_auto_login():
        """En local con DEV_AUTO_LOGIN=1, inicia sesión como admin (sin formulario)."""
        if not app.config.get("DEV_AUTO_LOGIN") or app.config.get("TESTING"):
            return None
        if not app.config.get("DEBUG"):
            return None

        from flask import request, session
        from sqlalchemy import func as sa_func
        from sqlalchemy import select

        from app.auth_utils import set_session_for_user
        from app.models import User

        if (request.endpoint or "") == "static":
            return None
        if session.get("user_id"):
            return None

        username = (app.config.get("DEV_AUTO_LOGIN_USER") or "admin").strip().lower()
        u = db.session.execute(
            select(User).where(sa_func.lower(User.username) == username, User.activo.is_(True))
        ).scalar_one_or_none()
        if u is None:
            u = db.session.scalars(
                select(User)
                .where(User.is_admin.is_(True), User.activo.is_(True))
                .order_by(User.id)
                .limit(1)
            ).first()
        if u is not None:
            set_session_for_user(u)
            app.logger.info("DEV_AUTO_LOGIN: sesión como %s (id=%s)", u.username, u.id)
        return None

    @app.errorhandler(CSRFError)
    def _csrf_error(exc):
        from flask import flash, jsonify, redirect, request, url_for

        from app.auth_utils import request_wants_json

        msg = "La sesión de seguridad venció. Recargá la página e intentá de nuevo."
        if request_wants_json():
            return jsonify({"ok": False, "error": msg}), 400
        flash(msg, "danger")
        return redirect(request.referrer or url_for("main.dashboard"))

    @app.errorhandler(429)
    def _rate_limit_429(exc):
        from flask import flash, jsonify, redirect, request, url_for

        if (request.path or "").startswith("/api/v1"):
            return jsonify(
                {
                    "error": "rate_limit",
                    "message": "Demasiadas solicitudes a la API. Probá más tarde.",
                }
            ), 429
        p = (request.path or "").rstrip("/") or "/"
        if p == "/login" and request.method == "POST":
            flash(
                "Demasiados intentos desde esta conexión. Esperá unos minutos o probá desde otra red.",
                "danger",
            )
            return redirect(url_for("auth.login")), 303
        return exc

    @app.after_request
    def _security_headers(resp):
        if not app.config.get("SECURITY_HEADERS_ENABLED", True):
            return resp
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        resp.headers.setdefault(
            "Permissions-Policy",
            "accelerometer=(), camera=(), geolocation=(), gyroscope=(), magnetometer=(), microphone=(), payment=(), usb=()",
        )
        csp = (app.config.get("CONTENT_SECURITY_POLICY") or "").strip()
        if csp:
            resp.headers.setdefault("Content-Security-Policy", csp)
        else:
            default_csp = (
                "default-src 'self'; "
                "base-uri 'self'; "
                "frame-ancestors 'self'; "
                "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com https://cdn.jsdelivr.net data:; "
                "img-src 'self' data: blob:; "
                "connect-src 'self'"
            )
            if not app.config.get("DEBUG", False):
                default_csp += "; upgrade-insecure-requests"
            resp.headers.setdefault("Content-Security-Policy", default_csp)
        return resp

    if not app.config.get("DEBUG", False) and not app.config.get("TESTING", False):

        @app.errorhandler(500)
        def _internal_error(_e):
            from flask import flash, jsonify, redirect, request, url_for

            app.logger.exception("Error HTTP 500 — detalle sólo en registro interno.")
            if (request.path or "").startswith("/api/v1"):
                return jsonify({"error": "internal_error", "message": "No se pudo completar la solicitud."}), 500
            flash("Ocurrió un error interno. Si persiste, avisá al administrador.", "danger")
            if request.endpoint not in ("main.index", "auth.login", "main.healthz"):
                return redirect(url_for("main.index")), 302
            return (
                "<h1>Error interno</h1><p>No se pudo cargar la página. "
                "Revisá en Render que la base PostgreSQL esté activa y el deploy haya terminado bien.</p>",
                500,
                {"Content-Type": "text/html; charset=utf-8"},
            )

    from app.api import v1_bp as api_v1_bp
    from app.api.bearer import register_api_bearer

    register_api_bearer(api_v1_bp)
    app.register_blueprint(api_v1_bp)

    from app.services import carga_usuario_service

    carga_usuario_service.register()
    csrf.exempt(api_v1_bp)

    cors_origins = app.config.get("CORS_ORIGINS") or []
    if cors_origins:
        from flask_cors import CORS

        CORS(
            app,
            resources={r"/api/v1/*": {"origins": cors_origins}},
            supports_credentials=True,
            allow_headers=["Content-Type", "Authorization", "X-QDV-WhatsApp"],
            expose_headers=[
                "X-RateLimit-Limit",
                "X-RateLimit-Remaining",
                "X-RateLimit-Reset",
                "Retry-After",
            ],
            methods=["GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"],
        )

    if (app.config.get("API_BEARER_TOKEN") or "").strip() and app.config.get("API_BEARER_USER_ID") is None:
        app.logger.warning(
            "API_BEARER_TOKEN está definido sin API_BEARER_USER_ID: las peticiones Bearer "
            "requieren cabecera X-QDV-WhatsApp (número vinculado a un usuario)."
        )

    from app import models  # noqa: F401  — registra metadata para Alembic

    with app.app_context():
        if app.config.get("TESTING"):
            db.create_all()
        try:
            from app.services.archivo_service import ensure_schema as _ensure_archivo_schema

            _ensure_archivo_schema()
        except Exception:
            app.logger.exception("ensure_schema archivo falló al iniciar")
        from app.bootstrap import ensure_seed_data

        if (os.environ.get("SKIP_SEED_DATA") or "").strip().lower() not in ("1", "true", "yes"):
            try:
                ensure_seed_data()
            except Exception:
                app.logger.exception("ensure_seed_data falló al iniciar la app")

    from app.cli import register_cli
    from app.web.modules.admin import bp as admin_bp
    from app.web.modules.auth import bp as auth_bp
    from app.web.modules.entregas import bp as entregas_bp
    from app.web.modules.export_historicos import bp as export_historicos_bp
    from app.web.modules.mantenimiento import bp as mantenimiento_bp
    from app.web.modules.panel import bp as main_bp
    from app.web.modules.produccion import bp as produccion_bp
    from app.web.modules.shift import bp as shift_bp
    from app.web.modules.planificacion import bp as planificacion_bp
    from app.web.modules.objetivos import bp as objetivos_bp
    from app.web.modules.fichas_proceso import bp as fichas_bp
    from app.web.modules.perfiles_puesto import bp as perfiles_puesto_bp
    from app.web.modules.plan_accion import bp as plan_accion_bp
    from app.web.modules.solicitud_cambio import bp as solicitud_cambio_bp
    from app.web.modules.minuta_reunion import bp as minuta_reunion_bp
    from app.web.modules.revision_direccion import bp as revision_direccion_bp
    from app.web.modules.desarrollo import bp as desarrollo_bp
    from app.web.modules.evaluacion_desempeno import bp as evaluacion_desempeno_bp
    from app.web.modules.proveedores import bp as proveedores_bp
    from app.web.modules.capacitacion import bp as capacitacion_bp
    from app.web.modules.desvios import bp as desvios_bp
    from app.web.modules.foda import bp as foda_bp
    from app.web.modules.matriz_legal import bp as matriz_legal_bp
    from app.web.modules.matriz_riesgos import bp as matriz_riesgos_bp
    from app.web.modules.mapa_procesos import bp as mapa_procesos_bp
    from app.web.modules.accion import bp as accion_bp
    from app.web.modules.vencimientos import bp as vencimientos_bp
    from app.web.modules.trazabilidad import bp as trazabilidad_bp
    from app.web.modules.sgi import bp as sgi_bp
    from app.web.modules.archivo import bp as archivo_bp
    from app.web.modules.personal import bp as personal_bp
    from app.web.modules.chat import bp as chat_bp
    from app.web.modules.scada import bp as scada_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(produccion_bp)
    app.register_blueprint(entregas_bp)
    app.register_blueprint(export_historicos_bp)
    app.register_blueprint(shift_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(planificacion_bp)
    app.register_blueprint(objetivos_bp)
    app.register_blueprint(fichas_bp)
    app.register_blueprint(perfiles_puesto_bp)
    app.register_blueprint(plan_accion_bp)
    app.register_blueprint(solicitud_cambio_bp)
    app.register_blueprint(minuta_reunion_bp)
    app.register_blueprint(revision_direccion_bp)
    app.register_blueprint(desarrollo_bp)
    app.register_blueprint(evaluacion_desempeno_bp)
    app.register_blueprint(proveedores_bp)
    app.register_blueprint(capacitacion_bp)
    app.register_blueprint(desvios_bp)
    app.register_blueprint(foda_bp)
    app.register_blueprint(matriz_legal_bp)
    app.register_blueprint(matriz_riesgos_bp)
    app.register_blueprint(mapa_procesos_bp)
    app.register_blueprint(accion_bp)
    app.register_blueprint(mantenimiento_bp)
    app.register_blueprint(vencimientos_bp)
    app.register_blueprint(trazabilidad_bp)
    app.register_blueprint(sgi_bp)
    app.register_blueprint(archivo_bp)
    app.register_blueprint(personal_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(scada_bp)

    @app.before_request
    def _session_inactivity_touch():
        import time

        from flask import flash, redirect, request, session, url_for

        from app.security_http import safe_internal_redirect_target

        endpoint = request.endpoint or ""
        if endpoint == "static":
            return None
        if endpoint == "auth.login":
            return None
        mins_raw = app.config.get("SESSION_INACTIVITY_MINUTES") or 0
        try:
            mins_i = int(mins_raw)
        except (TypeError, ValueError):
            mins_i = 0
        uid = session.get("user_id")
        if not uid:
            return None
        if mins_i <= 0:
            return None

        now = time.time()
        ts_key = "_activity_ts"
        last = session.get(ts_key)
        if last is not None:
            try:
                if now - float(last) > mins_i * 60:
                    session.clear()
                    flash("Sesión cerrada por inactividad.", "warning")
                    login_next = safe_internal_redirect_target(request.path or "")
                    extra = {}
                    if login_next:
                        extra["next"] = login_next
                    return redirect(url_for("auth.login", **extra))
            except (TypeError, ValueError):
                pass
        session[ts_key] = now
        session.modified = True
        return None

    @app.before_request
    def _guard_operational_shift_writes():
        from flask import flash, jsonify, redirect, request, session, url_for

        from app.auth_utils import (
            current_user,
            endpoint_requires_operational_shift_for_post,
            request_wants_json,
            user_shift_may_write_operational,
        )

        if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
            return None
        u = current_user()
        if u is None:
            return None
        ep = request.endpoint or ""
        if not endpoint_requires_operational_shift_for_post(ep):
            return None
        if user_shift_may_write_operational(u, session):
            return None
        msg = "Modo solo lectura: no podés modificar datos sin turno de planta activo a tu nombre."
        if request_wants_json():
            return jsonify({"ok": False, "error": msg}), 403
        flash(msg, "danger")
        return redirect(request.referrer or url_for("main.dashboard"))

    from app.template_filters import register_template_filters

    register_template_filters(app)

    register_cli(app)

    def _epp_pedidos_pendientes(u):
        """Cantidad de pedidos de EPP pendientes para el menú; None si el usuario no los gestiona."""
        from app.auth_utils import user_can_gestionar_epp

        if u is None or not user_can_gestionar_epp(u):
            return None
        try:
            from app.services.epp_pedidos_service import contar_pendientes

            return contar_pendientes()
        except Exception:
            db.session.rollback()
            return None

    @app.context_processor
    def inject_nav_user():
        from flask import session as flask_session

        from app.extensions import db
        from app.auth_utils import current_user as _current_user
        from app.auth_utils import page_can_edit_effective as _page_can_edit_effective
        from app.auth_utils import has_permission as _has_permission
        from app.auth_utils import user_can as _user_can
        from app.auth_utils import user_can_edit as _user_can_edit
        from app.auth_utils import user_can_view_admin_configuration as _user_can_view_admin_configuration
        from app.auth_utils import user_can_access_entregas_hub
        from app.auth_utils import user_can_access_mantenimiento
        from app.auth_utils import user_can_access_planificacion
        from app.auth_utils import user_can_access_production_hub
        from app.auth_utils import user_can_access_vencimientos as _user_can_access_vencimientos
        from app.auth_utils import user_can_access_sgi as _user_can_access_sgi
        from app.auth_utils import user_can_access_archivo as _user_can_access_archivo
        from app.auth_utils import user_can_access_personal as _user_can_access_personal
        from app.auth_utils import (
            user_can_entregas_cargar_effective,
            user_can_entregas_entregar_effective,
            user_can_entregas_programar_effective,
        )
        from app.auth_utils import user_may_view_entregas_programar
        from app.auth_utils import user_may_view_entregas_historial, user_may_view_entregas_catalogos
        from app.auth_utils import (
            user_can_access_stock_hub,
            user_can_edit_stock_catalogo_alta,
            user_can_view_stock_existencias,
            user_can_view_stock_historial,
            user_can_view_stock_ingreso_categoria,
            user_can_view_stock_consumos,
        )
        from app.constants import MODULE_LABELS
        from app.services import planificacion_service as _planificacion_service
        from app.services import personal_service as _personal_service
        from app.services import shift_handover_service as _shift_handover_service
        from app.services.entregas_service import entrega_pendiente_logistica as _entrega_pendiente_logistica
        from app.user_roles import (
            ROLE_LABELS,
            USER_ROLES_ORDERED,
            role_label,
            user_is_global_read_only,
            user_is_responsable_laboratorio,
        )
        from flask import request

        try:
            u = _current_user()
        except Exception:
            app.logger.exception("inject_nav_user: no se pudo cargar el usuario")
            u = None
        personal_entregas_pendientes = 0
        personal_vacaciones_pendientes = 0
        user_tiene_legajo_personal = False
        cumpleanos_hoy_lista: list = []
        permisos_recursos_nuevos: list = []
        if u is not None:
            try:
                if _personal_service.user_requires_legajo(u):
                    emp_nav = _personal_service.resolve_empleado_for_user(u, commit=True)
                    user_tiene_legajo_personal = emp_nav is not None
                else:
                    user_tiene_legajo_personal = (
                        _personal_service.get_empleado_by_user_id(int(u.id)) is not None
                    )
                personal_entregas_pendientes = _personal_service.count_entregas_epp_pendientes_usuario(int(u.id))
                personal_vacaciones_pendientes = _personal_service.count_vacaciones_pendientes_empleado(int(u.id))
            except Exception:
                app.logger.exception("inject_nav_user: legajo / entregas EPP")
                db.session.rollback()
            try:
                cumpleanos_hoy_lista = _personal_service.cumpleanos_hoy()
            except Exception:
                app.logger.exception("inject_nav_user: cumpleaños de hoy")
                db.session.rollback()
            try:
                from app.services import permiso_asignacion_service as _perm_asig

                if _user_can_view_admin_configuration(u):
                    permisos_recursos_nuevos = _perm_asig.new_unassigned_resources()
            except Exception:
                app.logger.exception("inject_nav_user: recursos nuevos sin asignar")
                db.session.rollback()
        return {
            "nav_user": u,
            "user_can": (lambda perm: _user_can(u, perm)),
            "has_permission": (lambda perm: _has_permission(u, perm)),
            "user_can_edit": (lambda perm: _user_can_edit(u, perm)),
            "user_can_view_admin_configuration": (lambda: _user_can_view_admin_configuration(u)),
            "user_is_global_read_only": (lambda: user_is_global_read_only(u)),
            "user_is_responsable_laboratorio": user_is_responsable_laboratorio(u),
            "epp_pedidos_pendientes": _epp_pedidos_pendientes(u),
            "page_can_edit_current": _page_can_edit_effective(u, request.endpoint, flask_session),
            "user_can_production_hub": user_can_access_production_hub(u),
            "user_can_entregas_hub": user_can_access_entregas_hub(u),
            "user_can_planificacion": user_can_access_planificacion(u),
            "user_can_mantenimiento": user_can_access_mantenimiento(u),
            "user_can_entregas_programar": lambda: user_can_entregas_programar_effective(u),
            "user_can_entregas_programar_view": lambda: user_may_view_entregas_programar(u),
            "user_may_view_entregas_historial": lambda: user_may_view_entregas_historial(u),
            "user_may_view_entregas_catalogos": lambda: user_may_view_entregas_catalogos(u),
            "user_can_entregas_cargar": lambda: user_can_entregas_cargar_effective(u),
            "user_can_entregas_entregar": lambda: user_can_entregas_entregar_effective(u),
            "entrega_pendiente_logistica": _entrega_pendiente_logistica,
            "user_can_stock_hub": user_can_access_stock_hub(u),
            "user_can_stock_ingreso_mp": user_can_view_stock_ingreso_categoria(u, "materia_prima"),
            "user_can_stock_ingreso_lab": user_can_view_stock_ingreso_categoria(u, "laboratorio"),
            "user_can_stock_consumos": user_can_view_stock_consumos(u),
            "user_can_stock_existencias": user_can_view_stock_existencias(u),
            "user_can_stock_historial": user_can_view_stock_historial(u),
            "user_can_stock_catalogo_alta": user_can_edit_stock_catalogo_alta(u),
            "user_can_access_vencimientos": lambda: _user_can_access_vencimientos(u),
            "user_can_access_sgi": lambda: _user_can_access_sgi(u),
            "user_can_access_archivo": lambda: _user_can_access_archivo(u),
            "user_can_access_personal": lambda: _user_can_access_personal(u),
            "module_labels": MODULE_LABELS,
            "user_roles_ordered": USER_ROLES_ORDERED,
            "role_labels": ROLE_LABELS,
            "user_role_label": lambda u=None: role_label(getattr(u, "rol", None) if u is not None else None),
            "planificacion_display_codigo": _planificacion_service.actividad_display_codigo,
            "planificacion_is_atrasada": _planificacion_service.is_atrasada,
            "user_can_force_close_shift": _shift_handover_service.user_can_force_close_shift,
            "planificacion_describir_serie": _planificacion_service.describir_serie,
            "planificacion_resumen_predecesoras": lambda dlist: _planificacion_service.resumen_predecesoras_texto(dlist or []),
            "personal_entregas_pendientes": personal_entregas_pendientes,
            "personal_vacaciones_pendientes": personal_vacaciones_pendientes,
            "user_tiene_legajo_personal": user_tiene_legajo_personal,
            "cumpleanos_hoy": cumpleanos_hoy_lista,
            "permisos_recursos_nuevos": permisos_recursos_nuevos,
        }

    @app.context_processor
    def inject_fecha_operativa_hoy():
        from app.services.plant_stop_service import today_operacion_iso

        return {"fecha_operativa_hoy": today_operacion_iso()}

    @app.context_processor
    def inject_header_operational_indicators():
        from app.services.operational_informed_stock import header_operational_indicators_dict

        try:
            d = header_operational_indicators_dict()
            return {
                "instant_stock": d["instant_display"],
                "last_shift_production": d["production_display"],
                "operational_indicators": d,
            }
        except Exception:
            app.logger.exception("inject_header_operational_indicators falló")
            return {
                "instant_stock": "—",
                "last_shift_production": "—",
                "operational_indicators": None,
            }

    @app.context_processor
    def inject_shift_nav():
        from flask import request, session, url_for

        from app.auth_utils import current_user as _cu
        from app.auth_utils import user_shift_may_write_operational
        from app.services import sgi_notification_service as sgi_notif
        from app.services import shift_handover_service as sh

        empty = {"shift_nav": None, "shift_notifications": None, "sgi_notifications": None}
        try:
            u = _cu()
            if u is None:
                return empty
            shift_notifications = None
            if sh.user_can_view_shift_handover_notifications(u):
                shift_notifications = sh.shift_observation_notifications_nav(session)
            sgi_notifications = sgi_notif.sgi_notifications_nav(session, u)
            if not sh.user_participates_operational_shift(u):
                return {"shift_nav": None, "shift_notifications": shift_notifications, "sgi_notifications": sgi_notifications}
            pending = sh.get_pending_handover()
            open_s = sh.get_open_shift_session()
            declined = bool(session.get(sh.SESSION_KEY_SHIFT_DECLINED))
            mine = open_s is not None and int(open_s.user_id) == int(u.id)
            other = open_s is not None and int(open_s.user_id) != int(u.id)
            operator_line = sh.format_shift_operator_display(open_s) if open_s is not None else ""
            other_name = operator_line if (other and open_s is not None) else ""
            may_write = user_shift_may_write_operational(u, session)
            ep = (request.endpoint or "").strip()
            show_readonly_pill = (not may_write) and (not ep.startswith("shift."))
            banner = None
            if pending is not None:
                banner = {
                    "severity": "warning",
                    "text": "Hay una entrega de turno pendiente de recepción.",
                    "href": url_for("shift.take_shift"),
                    "link_label": "Ir a recepcionar",
                }
            elif declined:
                banner = {
                    "severity": "warning",
                    "text": "Modo solo lectura: no tenés turno de planta tomado. Podés navegar y consultar; para cargar datos activá el turno.",
                    "href": url_for("shift.take_shift"),
                    "link_label": "Activar turno de planta",
                }
            elif other:
                banner = {
                    "severity": "info",
                    "text": "Modo solo lectura: el turno operativo lo tiene "
                    + other_name
                    + ". Podés consultar información; no podés registrar hasta que corresponda el cambio de turno.",
                    "href": None,
                    "link_label": None,
                }
            if ep.startswith("shift.") and banner and declined:
                banner = None
            return {
                "shift_nav": {
                    "eligible": True,
                    "open_mine": mine,
                    "pending": pending is not None,
                    "banner": banner,
                    "show_readonly_pill": show_readonly_pill,
                    "may_write_operational": may_write,
                    "operator_line": operator_line if mine else "",
                },
                "shift_notifications": shift_notifications,
                "sgi_notifications": sgi_notifications,
            }
        except Exception:
            app.logger.exception("inject_shift_nav falló")
            return empty

    @app.context_processor
    def inject_chat_nav():
        from app.auth_utils import current_user as _cu
        from app.services import internal_chat_service as chat_svc

        try:
            u = _cu()
            if u is None:
                return {"chat_nav": None}
            return {"chat_nav": chat_svc.chat_nav_summary(u)}
        except Exception:
            app.logger.exception("inject_chat_nav falló")
            return {"chat_nav": None}

    @app.context_processor
    def inject_app_release():
        from app.services.app_release_service import app_release_context

        return app_release_context()

    @app.context_processor
    def inject_db_backup_status():
        from app.services.db_backup_service import db_backup_context

        try:
            return db_backup_context(app)
        except Exception:
            app.logger.exception("inject_db_backup_status falló")
            return {"db_backup_status": None}

    @app.context_processor
    def inject_primera_vez():
        """Aviso si aún no hay usuarios (no existe clave por defecto en la web)."""
        from sqlalchemy import func, select

        from app.models import User

        try:
            n = db.session.scalar(select(func.count()).select_from(User))
            count = int(n or 0)
            return {
                "hay_usuarios_web": count > 0,
                "setup_db_ok": True,
            }
        except Exception:
            return {
                "hay_usuarios_web": False,
                "setup_db_ok": False,
            }

    from config import get_config_name

    if get_config_name() == "production" and not (app.config.get("APP_UPLOAD_ROOT") or "").strip():
        app.logger.warning(
            "APP_UPLOAD_ROOT no está definido: PDFs de referencia (erlenmeyer) y adjuntos de reactivos se "
            "guardan en la carpeta persistente del usuario (%APPDATA%/QDV/erlenmeyer o ~/.qdv/erlenmeyer). "
            "En PaaS seguí definiendo APP_UPLOAD_ROOT apuntando a un volumen persistente; ver DEPLOY_RENDER.md."
        )

    from app.services.db_backup_scheduler import init_db_backup_scheduler
    from app.services.vencimiento_scheduler import init_vencimiento_mail_scheduler

    init_vencimiento_mail_scheduler(app)
    init_db_backup_scheduler(app)

    return app
