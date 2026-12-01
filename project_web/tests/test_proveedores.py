from __future__ import annotations

import re
from datetime import date

import pytest
from werkzeug.security import generate_password_hash


def _login(app, client, username, **kw):
    from app.extensions import db
    from app.models import User

    with app.app_context():
        db.session.add(User(username=username, password_hash=generate_password_hash("pw-pv"), activo=True, **kw))
        db.session.commit()
    tok = re.search(r'name="csrf_token"\s+value="([^"]+)"', client.get("/login").get_data(as_text=True)).group(1)
    assert client.post("/login", data={"username": username, "password": "pw-pv", "csrf_token": tok}).status_code in (302, 303)
    return client


def _uid(app, username):
    from app.extensions import db
    from app.models import User

    with app.app_context():
        return db.session.query(User).filter_by(username=username).one().id


def _designar(app, user_id):
    from app.extensions import db
    from app.models import AppParametro
    from app.services import proveedores_service as svc

    with app.app_context():
        db.session.merge(AppParametro(clave=svc.PARAM_EVALUADOR, valor=str(user_id)))
        db.session.commit()


ANIO = str(date.today().year)


@pytest.fixture
def proveedor_id(app):
    from app.extensions import db
    from app.models import IngresoStock
    from app.services import proveedores_service as svc

    with app.app_context():
        for i, marca in enumerate(("Sal Aurora", "SAL AURORA", "Otra Marca", "QDV")):
            db.session.add(IngresoStock(categoria="materia_prima", producto="Sal gruesa lavada", marca=marca, cantidad=1000 + i,
                                        unidad="kg", fecha=f"{ANIO}-03-0{i + 1}", hora="10:00", operador="x", created_at_iso="x",
                                        vencimiento="", lote=""))
        p, errs = svc.crear_proveedor(
            {"razon_social": "Sal Aurora", "rubro": "Materias primas", "provee": "Sal gruesa lavada", "critico": "si",
             "estado": "Aprobado", "fecha_estado": "01/12/2026", "nombres_stock": "Sal Aurora\nSAL AURORA\nsal aurora"},
            None,
        )
        assert not errs, errs
        db.session.commit()
        assert p.nombres_stock == "Sal Aurora"  # mayúsculas y acentos no cuentan: la búsqueda los ignora
        return p.id


def _form(pid, **kw):
    base = {"proveedor_id": str(pid), "periodo": ANIO, "fecha": date.today().strftime("%d/%m/%Y"), "evaluador": "Pacher, Silvano",
            "calidad": "3", "plazos": "3", "documentacion": "2", "reclamos": "3", "fundamento": "Sin rechazos; faltó un certificado.",
            "acc_filas": "3"}
    base.update(kw)
    return base


def test_resultados_segun_promedio():
    from app.services import proveedores_service as svc

    assert svc.resultado_de(3) == "Aprobado" and svc.resultado_de(2.5) == "Aprobado"
    assert svc.resultado_de(2.25) == "Aprobado condicional" and svc.resultado_de(1.5) == "Aprobado condicional"
    assert svc.resultado_de(1.25) == "Desaprobado" and svc.resultado_de(None) == ""


def test_antecedentes_y_pendientes(app, proveedor_id):
    from app.services import proveedores_service as svc

    with app.app_context():
        p = svc.get(proveedor_id)
        ant = svc.antecedentes(p, ANIO)
        assert ant["ingresos"] == 2 and ant["productos"][0]["cantidad"] == 2001
        assert [x.id for x in svc.pendientes_de_evaluar(ANIO)] == [proveedor_id]
        assert svc.marcas_sin_proveedor() == ["Otra Marca"]  # QDV es producción propia


def test_evaluador_solo_lectura_evalua_y_firma(app, client, proveedor_id):
    """Silvano tiene perfil de solo lectura pero es el evaluador designado: carga, y al guardar queda firmada."""
    from app.services import plan_accion_service as plan
    from app.services import proveedores_service as svc

    c = _login(app, client, "pytest_pv_silvano", is_admin=False, rol="solo_lectura_total", nombre_completo="Pacher, Silvano")
    _designar(app, _uid(app, "pytest_pv_silvano"))
    assert "Evaluar " + ANIO in c.get("/sgi/proveedores/").get_data(as_text=True)
    # Condicional sin acciones: no guarda.
    r = c.post("/sgi/proveedores/evaluaciones/nueva", data=_form(proveedor_id, calidad="2", plazos="2"))
    assert r.status_code == 200 and "cargá al menos una acción" in r.get_data(as_text=True)
    r = c.post("/sgi/proveedores/evaluaciones/nueva", data=_form(
        proveedor_id, calidad="2", plazos="2", acc_accion_0="Comunicar el resultado al proveedor",
        acc_responsable_0="Pacher, Silvano", acc_fecha_0="15/12/2026"))
    assert r.status_code in (302, 303), r.get_data(as_text=True)
    with app.app_context():
        e = svc.listar_evaluaciones()[0]
        assert (svc.promedio(e), svc.resultado(e)) == (2.25, "Aprobado condicional")  # 2+2+2+3 = 9 / 4
        assert e.firma_at is not None and "Pacher, Silvano" in svc.firma_texto(e)
        p = svc.get(proveedor_id)
        assert p.estado == "Aprobado condicional" and p.fecha_estado == date.today()
        a = svc.acciones(e)[0]
        assert a["plan_accion_id"] and plan.get(a["plan_accion_id"]).origen == "Evaluación"
        assert "QDV-RG-PG-12_03 Evaluación N° 1" in plan.get(a["plan_accion_id"]).requisito
        eid = e.id
        assert svc.pendientes_de_evaluar(ANIO) == []
    # Segunda del mismo período: no.
    r = c.post("/sgi/proveedores/evaluaciones/nueva", data=_form(proveedor_id))
    assert "ya tiene la evaluación N° 1" in r.get_data(as_text=True)
    hoja = c.get(f"/sgi/proveedores/evaluaciones/{eid}").get_data(as_text=True)
    for txt in ("EVALUACIÓN DE PROVEEDORES", "QDV-RG-PG-12_03", "2,25", "Firmado en el sistema", "Plan de acción N° 1",
                "Sal gruesa lavada"):
        assert txt in hoja, txt


def test_otro_edita_y_anula_firma_desaprobado(app, client, proveedor_id):
    from app.services import proveedores_service as svc

    _login(app, app.test_client(), "pytest_pv_ev", is_admin=False, rol="solo_lectura_total", nombre_completo="Pacher, Silvano")
    _designar(app, _uid(app, "pytest_pv_ev"))
    c = _login(app, client, "pytest_pv_admin", is_admin=True, rol="operaciones")
    assert c.post("/sgi/proveedores/evaluaciones/nueva", data=_form(proveedor_id)).status_code in (302, 303)
    with app.app_context():
        e = svc.listar_evaluaciones()[0]
        assert e.firma_at is None  # la carga el admin: falta la firma del evaluador designado
        eid = e.id
    assert c.post(f"/sgi/proveedores/evaluaciones/{eid}/firmar").status_code in (302, 303)
    with app.app_context():
        assert svc.get_evaluacion(eid).firma_at is None  # el admin no firma por el evaluador
    r = c.post(f"/sgi/proveedores/evaluaciones/{eid}", data=_form(
        proveedor_id, calidad="1", plazos="1", documentacion="1", reclamos="2",
        acc_accion_0="Suspender compras y buscar alternativa", acc_responsable_0="Gerencia", acc_fecha_0="10/12/2026"))
    assert r.status_code in (302, 303)
    with app.app_context():
        e = svc.get_evaluacion(eid)
        assert svc.resultado(e) == "Desaprobado" and svc.get(proveedor_id).estado == "Desaprobado"
        assert {x.campo for x in svc.cambios(proveedor=svc.get(proveedor_id))} >= {"alta", "estado"}
    c.post(f"/sgi/proveedores/evaluaciones/{eid}/baja")
    with app.app_context():
        assert svc.get_evaluacion(eid) is None


def test_listado_y_alta_con_validaciones(app, client, proveedor_id):
    from app.services import proveedores_service as svc

    c = _login(app, client, "pytest_pv_sgi", is_admin=False, rol="sgi")
    html = c.get("/sgi/proveedores/").get_data(as_text=True)
    for txt in ("LISTADO DE PROVEEDORES", "QDV-RG-PG-12_02", "Sal Aurora", "Aprobado", "Otra Marca", "Nuevo proveedor"):
        assert txt in html, txt
    blanco = c.get("/sgi/proveedores/en-blanco").get_data(as_text=True)
    assert "QDV-RG-PG-12_02" in blanco and "Sal Aurora" not in blanco
    r = c.post("/sgi/proveedores/nuevo", data={"razon_social": "sal  aurora", "rubro": "Inventado", "provee": "",
                                               "estado": "Aprobado", "fecha_estado": "01/12/2026", "nombres_stock": "SAL AURORA"})
    body = r.get_data(as_text=True)
    for txt in ("Ya hay un proveedor", "Elegí el rubro", "ya está asociado a Sal Aurora"):
        assert txt in body, txt
    r = c.post("/sgi/proveedores/nuevo", data={"razon_social": "Otra S.A.", "rubro": "Transporte", "provee": "Flete",
                                               "estado": "Aprobado", "fecha_estado": "01/12/2026", "cuit": "30-71234567-8",
                                               "nombres_stock": "Otra Marca"})
    assert r.status_code in (302, 303)
    with app.app_context():
        assert [p.razon_social for p in svc.listar()] == ["Otra S.A.", "Sal Aurora"]
        assert svc.marcas_sin_proveedor() == []


def test_sin_permiso(app, client, proveedor_id):
    c = _login(app, client, "pytest_pv_lectura", is_admin=False, rol="solo_lectura_total")
    assert c.get("/sgi/proveedores/").status_code == 200  # ve, pero no es el evaluador designado
    assert c.post("/sgi/proveedores/evaluaciones/nueva", data=_form(proveedor_id)).status_code in (302, 303)
    c2 = _login(app, app.test_client(), "pytest_pv_oper", is_admin=False, rol="operaciones")
    assert c2.get("/sgi/proveedores/", follow_redirects=False).status_code in (302, 303)
    from app.services import proveedores_service as svc

    with app.app_context():
        assert svc.listar_evaluaciones() == []


def test_registro_sgi(app):
    from app.services import sgi_procedimiento_service as proc

    with app.app_context():
        assert proc.registro_modulo_links("proveedores")["filled_url"] == "/sgi/proveedores/"
        assert proc.registro_modulo_links("proveedores_evaluacion")["blank_url"] == "/sgi/proveedores/evaluaciones/en-blanco"
