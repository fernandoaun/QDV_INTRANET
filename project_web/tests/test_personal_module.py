from __future__ import annotations


def test_personal_hub_ok(auth_client):
    r = auth_client.get("/personal/", follow_redirects=True)
    assert r.status_code == 200
    assert b"Personal" in r.data


def test_personal_blocked_nonprivileged(mant_client):
    r = mant_client.get("/personal/", follow_redirects=False)
    assert r.status_code in (302, 303)


def test_ensure_default_epp_catalog_seeds_ropa_y_epp(app):
    from app.services import personal_service as ps

    with app.app_context():
        created = ps.ensure_default_epp_catalog()
        assert created == len(ps.DEFAULT_EPP_CATALOG)
        cats = {it.categoria for it in ps.list_epp_items()}
        assert "ropa" in cats
        assert "epp" in cats
        assert ps.ensure_default_epp_catalog() == 0


def test_epp_entregas_page_seeds_catalog(auth_client):
    r = auth_client.get("/personal/epp/entregas")
    assert r.status_code == 200
    assert b"Pantal" in r.data
    assert b"Casco" in r.data
    assert b"Registrar" in r.data


def test_registrar_entrega_ropa_y_epp(auth_client, app):
    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        ps.ensure_default_epp_catalog()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        ropa = next(it for it in ps.list_epp_items(solo_activos=True) if it.categoria == "ropa")
        epp = next(it for it in ps.list_epp_items(solo_activos=True) if it.categoria == "epp")
        emp_id = emp.id
        ropa_id = ropa.id
        epp_id = epp.id

    for item_id, label in ((ropa_id, "ropa"), (epp_id, "epp")):
        r = auth_client.post(
            "/personal/epp/entregas",
            data={
                "empleado_id": str(emp_id),
                "item_id": str(item_id),
                "tipo_modelo": "Modelo test", "marca": "Marca test", "certificacion": "SI", "cantidad": "1", "emp_dni": "20111222", "epp_descripcion_puesto": "Puesto test", "epp_asignados": str(item_id),
                "fecha": "2026-06-18",
                "talle": "M",
            },
            follow_redirects=False,
        )
        assert r.status_code in (302, 303), label

    with app.app_context():
        pendientes = ps.list_entregas_epp_pendientes_empleado(emp_id)
        assert len(pendientes) == 2


def test_personal_post_forms_include_csrf(auth_client):
    """En producción CSRF está activo; los formularios POST de Personal deben incluir el token."""
    for path in ("/personal/epp/catalogo", "/personal/epp/entregas", "/personal/vacaciones", "/personal/mis-vacaciones"):
        r = auth_client.get(path)
        assert r.status_code == 200
        assert b'name="csrf_token"' in r.data, path


def test_personal_legajo_crud(auth_client):
    r = auth_client.get("/personal/legajos/nuevo", follow_redirects=True)
    assert r.status_code == 200
    assert b"usuario" in r.data.lower()

    r = auth_client.get("/personal/legajos")
    assert r.status_code == 200
    assert b"pytest_admin" in r.data

    r = auth_client.get("/personal/legajos?q=pytest")
    assert r.status_code == 200
    assert b"pytest_admin" in r.data

    r = auth_client.post(
        "/personal/epp/catalogo",
        data={"nombre": "Guantes nitrilo", "categoria": "epp", "requiere_talle": "1", "activo": "1"},
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    r = auth_client.get("/personal/epp/catalogo")
    assert b"Guantes nitrilo" in r.data

    r = auth_client.get("/personal/vacaciones")
    assert r.status_code == 200


def test_legajos_export_xlsx(auth_client, app):
    from io import BytesIO

    from openpyxl import load_workbook

    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        emp_id = emp.id

    r = auth_client.get("/personal/legajos/export.xlsx")
    assert r.status_code == 200
    assert "spreadsheetml" in (r.headers.get("Content-Type") or "")
    assert r.data[:2] == b"PK"
    wb = load_workbook(BytesIO(r.data))
    assert "Datos" in wb.sheetnames
    assert "EPP" in wb.sheetnames
    assert "Cursos" in wb.sheetnames
    assert "Apercibimientos" in wb.sheetnames
    assert "ART" in wb.sheetnames
    assert "Vacaciones" in wb.sheetnames
    assert "Saldos vacaciones" in wb.sheetnames

    r2 = auth_client.get(f"/personal/legajos/{emp_id}/export.xlsx")
    assert r2.status_code == 200
    assert "spreadsheetml" in (r2.headers.get("Content-Type") or "")
    assert r2.data[:2] == b"PK"


def test_mi_legajo_export_xlsx(auth_client):
    r = auth_client.get("/personal/mi-legajo/export.xlsx")
    assert r.status_code == 200
    assert "spreadsheetml" in (r.headers.get("Content-Type") or "")
    assert r.data[:2] == b"PK"


def test_entrega_epp_workflow_devolucion_y_confirmacion(auth_client, app):
    from app.extensions import db
    from app.models import EmpleadoPersonal, PersonalEppItem, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        item = PersonalEppItem(nombre="Pantalón test wf", categoria="ropa", activo=True)
        db.session.add(item)
        db.session.commit()
        emp_id = emp.id
        item_id = item.id
        admin_id = admin.id

    r = auth_client.post(
        "/personal/epp/entregas",
        data={
            "empleado_id": str(emp_id),
            "item_id": str(item_id),
            "tipo_modelo": "Modelo test", "marca": "Marca test", "certificacion": "SI", "cantidad": "1", "emp_dni": "20111222", "epp_descripcion_puesto": "Puesto test", "epp_asignados": str(item_id),
            "fecha": "2026-06-01",
            "talle": "42",
            "cantidad": "1",
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        pendientes = ps.list_entregas_epp_pendientes_empleado(emp_id)
        assert len(pendientes) == 1
        primera_id = pendientes[0].id

    r = auth_client.post(
        "/personal/mis-entregas-epp",
        data={"entrega_id": str(primera_id), "confirmar_recepcion": "1"},
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        primera = ps.ultima_entrega_confirmada_empleado_item(emp_id, item_id)
        assert primera is not None
        assert primera.estado == "confirmada"

    r = auth_client.post(
        "/personal/epp/entregas",
        data={
            "empleado_id": str(emp_id),
            "item_id": str(item_id),
            "tipo_modelo": "Modelo test", "marca": "Marca test", "certificacion": "SI", "cantidad": "1", "emp_dni": "20111222", "epp_descripcion_puesto": "Puesto test", "epp_asignados": str(item_id),
            "fecha": "2026-06-18",
            "talle": "44",
            "cantidad": "1",
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    # Sin devolver la anterior también se registra: queda como adicional, sin prenda anterior vinculada.
    with app.app_context():
        pendientes = ps.list_entregas_epp_pendientes_empleado(emp_id)
        assert len(pendientes) == 1
        assert pendientes[0].prenda_anterior_entrega_id is None
        adicional_id = pendientes[0].id

    r = auth_client.post(
        "/personal/epp/entregas",
        data={
            "empleado_id": str(emp_id),
            "item_id": str(item_id),
            "tipo_modelo": "Modelo test", "marca": "Marca test", "certificacion": "SI", "cantidad": "1", "emp_dni": "20111222", "epp_descripcion_puesto": "Puesto test", "epp_asignados": str(item_id),
            "fecha": "2026-06-18",
            "talle": "44",
            "cantidad": "1",
            "prenda_anterior_devuelta": "1",
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        pendientes = ps.list_entregas_epp_pendientes_empleado(emp_id)
        assert len(pendientes) == 2
        con_devolucion = [en for en in pendientes if en.id != adicional_id]
        assert con_devolucion[0].prenda_anterior_devuelta is True
        assert con_devolucion[0].prenda_anterior_entrega_id is not None
        entrega_id = con_devolucion[0].id

    r = auth_client.get("/personal/mis-entregas-epp")
    assert r.status_code == 200
    assert b"Pendientes de confirmaci" in r.data

    r = auth_client.post(
        "/personal/mis-entregas-epp",
        data={"entrega_id": str(entrega_id), "confirmar_recepcion": "1"},
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        from app.models import PersonalEntregaEpp

        entrega = db.session.get(PersonalEntregaEpp, entrega_id)
        assert entrega is not None
        assert entrega.estado == "confirmada"
        assert entrega.confirmada_by_user_id == admin_id
        assert [en.id for en in ps.list_entregas_epp_pendientes_empleado(emp_id)] == [adicional_id]


def test_mis_entregas_epp_sin_checkbox_muestra_aviso(auth_client, app):
    from app.extensions import db
    from app.models import EmpleadoPersonal, PersonalEppItem, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        item = PersonalEppItem(nombre="Casco test cb", categoria="epp", activo=True)
        db.session.add(item)
        db.session.commit()
        ok, _ = ps.save_entrega_epp(
            {"empleado_id": str(emp.id), "item_id": str(item.id), "fecha": "2026-06-20", "tipo_modelo": "Modelo test", "marca": "Marca test", "certificacion": "SI", "cantidad": "1", "emp_dni": "20111222", "epp_descripcion_puesto": "Puesto test", "epp_asignados": str(item.id)},
            user_id=admin.id,
        )
        assert ok is True
        pendiente = ps.list_entregas_epp_pendientes_empleado(emp.id)[0]

    r = auth_client.post(
        "/personal/mis-entregas-epp",
        data={"entrega_id": str(pendiente.id)},
        follow_redirects=True,
    )
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "casilla" in html.lower()
    assert "border-danger" in html or f"entrega-epp-{pendiente.id}" in html

    with app.app_context():
        from app.models import PersonalEntregaEpp

        entrega = db.session.get(PersonalEntregaEpp, pendiente.id)
        assert entrega is not None
        assert entrega.estado == "pendiente"


def test_ensure_empleado_vincula_legajo_huerfano_por_legajo(app, admin_user):
    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        user = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == user.id).one()
        emp.user_id = None
        emp.legajo = user.username
        db.session.commit()
        emp_id = emp.id

        linked = ps.ensure_empleado_for_user(user)
        assert linked is not None
        assert linked.id == emp_id
        assert linked.user_id == user.id


def test_entrega_epp_envia_aviso_mail_al_registrar(auth_client, app, monkeypatch):
    from app.extensions import db
    from app.models import EmpleadoPersonal, PersonalEppItem, User
    from app.services import personal_service as ps

    sent: list[dict] = []

    def _fake_mail(app, **kwargs):
        sent.append(kwargs)

    monkeypatch.setitem(app.config, "APP_PUBLIC_BASE_URL", "https://intranet.test.example")
    monkeypatch.setattr("app.services.personal_epp_reminder_service.enviar_mail", _fake_mail)
    monkeypatch.setattr("app.services.personal_epp_reminder_service.is_mail_fully_configured", lambda _app: True)

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        emp.email = "empleado@test.example"
        item = PersonalEppItem(nombre="Casco test mail", categoria="epp", activo=True)
        db.session.add(item)
        db.session.commit()
        emp_id = emp.id
        item_id = item.id

    r = auth_client.post(
        "/personal/epp/entregas",
        data={
            "empleado_id": str(emp_id),
            "item_id": str(item_id),
            "tipo_modelo": "Modelo test", "marca": "Marca test", "certificacion": "SI", "cantidad": "1", "emp_dni": "20111222", "epp_descripcion_puesto": "Puesto test", "epp_asignados": str(item_id),
            "fecha": "2026-06-18",
            "talle": "M",
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)
    assert len(sent) == 1
    assert sent[0]["destinatarios"] == ["empleado@test.example"]
    assert "Casco test mail" in sent[0]["asunto"]
    body = (sent[0].get("cuerpo_texto") or "") + (sent[0].get("cuerpo_html") or "")
    assert "https://intranet.test.example/personal/epp/confirmar/" in body


def test_entrega_epp_mail_link_usa_render_external_url(app, monkeypatch):
    from datetime import date

    from app.extensions import db
    from app.models import EmpleadoPersonal
    from app.services.personal_epp_reminder_service import _confirmar_url

    with app.app_context():
        app.config["APP_PUBLIC_BASE_URL"] = "https://qdv-demo.onrender.com"
        emp = EmpleadoPersonal(legajo="LNK-0", apellido="Link", nombre="Test", fecha_ingreso=date(2026, 1, 1))
        db.session.add(emp)
        db.session.commit()
        link = _confirmar_url(app, emp, [])
    assert link.startswith("https://qdv-demo.onrender.com/personal/epp/confirmar/")


def test_run_entrega_epp_reminders_agrupa_por_empleado(app, monkeypatch):
    from datetime import date, datetime, timedelta, timezone

    from app.extensions import db
    from app.models import EmpleadoPersonal, PersonalEntregaEpp, PersonalEppItem
    from app.services.personal_epp_reminder_service import run_entrega_epp_reminders

    sent: list[dict] = []

    def _fake_mail(app, **kwargs):
        sent.append(kwargs)

    monkeypatch.setattr("app.services.personal_epp_reminder_service.enviar_mail", _fake_mail)
    monkeypatch.setattr("app.services.personal_epp_reminder_service.is_mail_fully_configured", lambda _app: True)

    with app.app_context():
        emp = EmpleadoPersonal(
            legajo="MAIL-1",
            apellido="Mail",
            nombre="Test",
            email="mail.test@example.com",
            fecha_ingreso=date(2026, 1, 1),
        )
        db.session.add(emp)
        db.session.flush()
        item1 = PersonalEppItem(nombre="Item mail 1", categoria="ropa", activo=True)
        item2 = PersonalEppItem(nombre="Item mail 2", categoria="epp", activo=True)
        db.session.add_all([item1, item2])
        db.session.flush()
        ayer = datetime.now(timezone.utc) - timedelta(days=1)
        db.session.add_all(
            [
                PersonalEntregaEpp(
                    empleado_id=emp.id,
                    item_id=item1.id,
                    fecha=date(2026, 6, 10),
                    estado="pendiente",
                    aviso_pendiente_at=ayer,
                ),
                PersonalEntregaEpp(
                    empleado_id=emp.id,
                    item_id=item2.id,
                    fecha=date(2026, 6, 12),
                    estado="pendiente",
                    aviso_pendiente_at=ayer,
                ),
            ]
        )
        db.session.commit()

        out = run_entrega_epp_reminders(app, dry_run=False)
        assert out["emails_sent"] == 1
        assert len(sent) == 1
        assert sent[0]["destinatarios"] == ["mail.test@example.com"]
        assert "2 entregas" in sent[0]["asunto"]


def test_entrega_epp_sin_devolucion_queda_adicional(auth_client, app):
    from app.extensions import db
    from app.models import EmpleadoPersonal, PersonalEppItem, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        item = PersonalEppItem(nombre="Camisa test wf", categoria="ropa", activo=True)
        db.session.add(item)
        db.session.commit()
        ok, _ = ps.save_entrega_epp(
            {"empleado_id": str(emp.id), "item_id": str(item.id), "fecha": "2026-05-01", "tipo_modelo": "Modelo test", "marca": "Marca test", "certificacion": "SI", "cantidad": "1", "emp_dni": "20111222", "epp_descripcion_puesto": "Puesto test", "epp_asignados": str(item.id)},
            user_id=1,
        )
        assert ok is True
        pendiente = ps.entrega_epp_pendiente_empleado_item(emp.id, item.id)
        assert pendiente is not None
        ok_confirm, _ = ps.confirmar_entrega_epp(pendiente.id, user_id=emp.user_id)
        assert ok_confirm is True
        emp_id = emp.id
        item_id = item.id

    r = auth_client.post(
        "/personal/epp/entregas",
        data={
            "empleado_id": str(emp_id),
            "item_id": str(item_id),
            "tipo_modelo": "Modelo test", "marca": "Marca test", "certificacion": "SI", "cantidad": "1", "emp_dni": "20111222", "epp_descripcion_puesto": "Puesto test", "epp_asignados": str(item_id),
            "fecha": "2026-06-18",
            "talle": "L",
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        pendientes = ps.list_entregas_epp_pendientes_empleado(emp_id)
        assert len(pendientes) == 1
        assert pendientes[0].prenda_anterior_entrega_id is None
        assert pendientes[0].prenda_anterior_devuelta is False


def test_entrega_epp_varios_items_en_una_entrega(auth_client, app):
    """Se pueden entregar varios a la misma persona: el mismo EPP dos veces y otro distinto,
    aunque ya tenga entregas pendientes de confirmar."""
    from werkzeug.datastructures import MultiDict

    from app.extensions import db
    from app.models import EmpleadoPersonal, PersonalEntregaEpp, PersonalEppItem, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        guante = PersonalEppItem(nombre="Guante multi test", categoria="epp", activo=True)
        anteojo = PersonalEppItem(nombre="Anteojo multi test", categoria="epp", activo=True)
        db.session.add_all([guante, anteojo])
        db.session.commit()
        emp_id, g_id, a_id = emp.id, guante.id, anteojo.id

    def lineas(*items):
        data = MultiDict({
            "empleado_id": str(emp_id), "fecha": "2026-11-30", "emp_dni": "20111222",
            "epp_descripcion_puesto": "Puesto test", "epp_asignados": str(g_id),
        })
        for item_id, cant, modelo in items:
            for k, v in (("item_id", item_id), ("talle", "9"), ("cantidad", cant), ("tipo_modelo", modelo),
                         ("marca", "Marca"), ("certificacion", "SI"), ("prenda_anterior_devuelta", "")):
                data.add(k, str(v))
        return data

    r = auth_client.post("/personal/epp/entregas",
                         data=lineas((g_id, 2, "Nitrilo"), (g_id, 1, "Vaqueta"), (a_id, 1, "Claro")))
    assert r.status_code in (302, 303)
    # Otra más del mismo guante con las anteriores todavía sin confirmar.
    r = auth_client.post("/personal/epp/entregas", data=lineas((g_id, 1, "Nitrilo")))
    assert r.status_code in (302, 303)

    with app.app_context():
        entregas = db.session.query(PersonalEntregaEpp).filter(PersonalEntregaEpp.empleado_id == emp_id).all()
        guantes = sorted((en.tipo_modelo, en.cantidad) for en in entregas if en.item_id == g_id)
        assert guantes == [("Nitrilo", 1), ("Nitrilo", 2), ("Vaqueta", 1)]
        assert [en.tipo_modelo for en in entregas if en.item_id == a_id] == ["Claro"]
        assert all(en.estado == "pendiente" for en in entregas)

    # Una línea incompleta no guarda ninguna.
    with app.app_context():
        antes = db.session.query(PersonalEntregaEpp).count()
        ok, msg = ps.save_entrega_epp(lineas((g_id, 1, "Nitrilo"), (a_id, 1, "")), user_id=1)
        assert ok is False and "línea 2" in msg
        assert db.session.query(PersonalEntregaEpp).count() == antes



def test_user_create_generates_legajo(auth_client, app):
    from app.extensions import db
    from app.models import EmpleadoPersonal, User

    lg = auth_client.get("/admin/usuarios")
    html = lg.get_data(as_text=True)
    import re

    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert m is not None
    r = auth_client.post(
        "/admin/usuarios/nuevo",
        data={
            "username": "nuevo.emp",
            "nombre_completo": "Pérez, Ana",
            "password": "secret12",
            "password2": "secret12",
            "activo": "1",
            "rol": "operaciones",
            "csrf_token": m.group(1),
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        user = db.session.query(User).filter(User.username == "nuevo.emp").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == user.id).one()
        assert emp.apellido == "Pérez"
        assert emp.nombre == "Ana"
        assert emp.fecha_ingreso is not None
        import re
        assert re.fullmatch(r"\d{4}-\d{3}", emp.legajo)
        assert emp.legajo.startswith(str(emp.fecha_ingreso.year))
        user_id = user.id

    r = auth_client.get(f"/personal/legajos/usuario/{user_id}", follow_redirects=False)
    assert r.status_code in (302, 303)


def test_legajo_completeness_indicator(app):
    from datetime import date

    from app.models import EmpleadoPersonal
    from app.services import personal_service as ps

    with app.app_context():
        emp = EmpleadoPersonal(
            legajo="T1",
            apellido="Test",
            nombre="User",
            dni="30123456",
            cuil="20-30123456-1",
            puesto="Operador",
            area="Planta",
            domicilio="Calle 1",
            telefono="123",
            email="a@b.com",
            talle_pantalon="42",
            talle_camisa="L",
            talle_calzado="41",
            talle_guantes="M",
            talle_mameluco="S",
        )
        assert ps.legajo_is_complete(emp) is False
        emp.fecha_nacimiento = date(1990, 1, 1)
        emp.fecha_ingreso = date(2020, 3, 1)
        assert ps.legajo_is_complete(emp) is True


def test_save_empleado_renumber_swapped_legajos_no_crash(app):
    """Renumerar no debe romper si los correlativos estaban invertidos (unique legajo)."""
    from datetime import date

    from app.extensions import db
    from app.models import EmpleadoPersonal
    from app.services import personal_service as ps

    with app.app_context():
        e1 = EmpleadoPersonal(
            legajo="2026-002",
            apellido="Primero",
            nombre="A",
            fecha_ingreso=date(2026, 1, 10),
        )
        e2 = EmpleadoPersonal(
            legajo="2026-001",
            apellido="Segundo",
            nombre="B",
            fecha_ingreso=date(2026, 6, 1),
        )
        db.session.add_all([e1, e2])
        db.session.commit()
        ok, msg, emp = ps.save_empleado(
            {
                "apellido": "Primero",
                "nombre": "A",
                "fecha_ingreso": "2026-01-10",
                "estado": "activo",
            },
            empleado_id=e1.id,
        )
        assert ok is True, msg
        assert emp is not None
        assert e1.legajo == "2026-001"
        assert e2.legajo == "2026-002"


def test_legajo_correlativo_por_anio(app):
    from datetime import date

    from app.extensions import db
    from app.models import EmpleadoPersonal
    from app.services import personal_service as ps

    with app.app_context():
        e1 = EmpleadoPersonal(
            legajo="TMP-1",
            apellido="Primero",
            nombre="A",
            fecha_ingreso=date(2026, 6, 1),
        )
        e2 = EmpleadoPersonal(
            legajo="TMP-2",
            apellido="Segundo",
            nombre="B",
            fecha_ingreso=date(2026, 1, 10),
        )
        db.session.add_all([e1, e2])
        db.session.flush()
        ps.renumber_legajos_for_year(2026)
        db.session.commit()
        assert e2.legajo == "2026-001"
        assert e1.legajo == "2026-002"


def test_users_list_shows_incomplete_legajo(auth_client):
    r = auth_client.get("/admin/usuarios")
    assert r.status_code == 200
    assert b"Incompleto" in r.data or b"Completo" in r.data
    assert b"Legajo RRHH" in r.data


def test_sgi_user_sin_legajo(auth_client, app):
    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.user_roles import ROLE_SGI

    lg = auth_client.get("/admin/usuarios")
    html = lg.get_data(as_text=True)
    import re

    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert m is not None
    r = auth_client.post(
        "/admin/usuarios/nuevo",
        data={
            "username": "usuario.sgi",
            "nombre_completo": "SGI Test",
            "password": "secret12",
            "password2": "secret12",
            "activo": "1",
            "rol": ROLE_SGI,
            "csrf_token": m.group(1),
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        user = db.session.query(User).filter(User.username == "usuario.sgi").one()
        assert db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == user.id).count() == 0

    r = auth_client.get("/admin/usuarios")
    assert b"usuario.sgi" in r.data
    assert b"N/A" in r.data

    r = auth_client.get("/personal/legajos")
    assert r.status_code == 200
    assert b"usuario.sgi" not in r.data


def test_mi_legajo_solo_lectura(auth_client, app):
    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        emp.dni = "12345678"
        emp.fecha_nacimiento = __import__("datetime").date(1990, 1, 1)
        db.session.commit()

    r = auth_client.get("/personal/mi-legajo")
    assert r.status_code == 200
    assert b"Mi legajo" in r.data
    assert b"Solo lectura" in r.data
    assert b"Editar datos" not in r.data
    assert b"12345678" in r.data


def test_cumpleanos_hoy_y_banner(auth_client, app):
    from datetime import date

    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        hoy = ps.today_operacion()
        emp.fecha_nacimiento = date(1985, hoy.month, hoy.day)
        emp.estado = "activo"
        db.session.commit()
        assert len(ps.cumpleanos_hoy()) >= 1

    r = auth_client.get("/")
    assert r.status_code == 200
    assert b"cumplea" in r.data.lower()


def test_birthday_reminders_dry_run(app, admin_user):
    from datetime import date

    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import personal_service as ps
    from app.services.personal_birthday_reminder_service import run_birthday_reminders

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        hoy = ps.today_operacion()
        emp.fecha_nacimiento = date(1985, hoy.month, hoy.day)
        emp.email = "cumple@test.local"
        emp.estado = "activo"
        db.session.commit()
        out = run_birthday_reminders(app, dry_run=True)
        assert out["cumpleaneros"] >= 1


def test_birthday_reminders_once_per_day(app, admin_user, monkeypatch):
    from datetime import date

    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.models.birthday_reminder_sent import (
        KIND_CONGRATS,
        KIND_TEAM,
        TEAM_ENTITY_ID,
        BirthdayReminderSent,
    )
    from app.services import personal_service as ps
    from app.services.personal_birthday_reminder_service import run_birthday_reminders

    sent_calls: list[list[str]] = []

    def fake_enviar_mail(_app, *, destinatarios, **kwargs):
        sent_calls.append(list(destinatarios))

    monkeypatch.setattr(
        "app.services.personal_birthday_reminder_service.enviar_mail",
        fake_enviar_mail,
    )
    monkeypatch.setattr(
        "app.services.personal_birthday_reminder_service.is_mail_fully_configured",
        lambda _app: True,
    )

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        hoy = ps.today_operacion()
        emp.fecha_nacimiento = date(1985, hoy.month, hoy.day)
        emp.email = "cumple@test.local"
        emp.estado = "activo"
        db.session.commit()

        first = run_birthday_reminders(app, dry_run=False)
        second = run_birthday_reminders(app, dry_run=False)

        assert first["congrats_sent"] == 1
        assert first["team_emails_sent"] >= 1
        assert second["congrats_sent"] == 0
        assert second["team_emails_sent"] == 0
        assert len(sent_calls) == first["congrats_sent"] + first["team_emails_sent"]

        rows = db.session.query(BirthdayReminderSent).filter_by(operacion_date=hoy).all()
        kinds = {(r.kind, r.empleado_id) for r in rows}
        assert (KIND_CONGRATS, emp.id) in kinds
        assert (KIND_TEAM, TEAM_ENTITY_ID) in kinds


def test_vacaciones_workflow_solicitud_aprobacion(auth_client, app):
    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        emp.email = "vacaciones@test.local"
        db.session.commit()
        emp_id = emp.id
        admin_id = admin.id
        ps.set_responsable_vacaciones(admin_id, by_user_id=admin_id)
        ok, _ = ps.save_vacacion_periodo(
            {"empleado_id": str(emp_id), "anio": "2026", "dias_asignados": "14"},
            user_id=admin_id,
        )
        assert ok

    r = auth_client.get("/personal/mis-vacaciones")
    assert r.status_code == 200
    assert b"14" in r.data

    r = auth_client.post(
        "/personal/mis-vacaciones",
        data={
            "action": "solicitar",
            "anio": "2026",
            "fecha_desde": "2026-07-01",
            "fecha_hasta": "2026-07-05",
            "observaciones": "Familia",
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        vacs = ps.list_vacaciones(empleado_id=emp_id, estado="solicitada")
        assert len(vacs) == 1
        vac_id = vacs[0].id

    r = auth_client.post(
        "/personal/vacaciones",
        data={"action": "aprobar", "vacacion_id": str(vac_id)},
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        from app.models import PersonalVacacion

        vac = db.session.get(PersonalVacacion, vac_id)
        assert vac is not None
        assert vac.estado == "aprobada"
        saldo = ps.saldo_vacacion_periodo(emp_id, 2026)
        assert saldo["usados"] == 5
        assert saldo["disponibles"] == 9


def test_vacaciones_workflow_modificacion_empleado_confirma(auth_client, app):
    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        emp_id = emp.id
        admin_id = admin.id
        ps.set_responsable_vacaciones(admin_id, by_user_id=admin_id)
        ps.save_vacacion_periodo(
            {"empleado_id": str(emp_id), "anio": "2026", "dias_asignados": "10"},
            user_id=admin_id,
        )
        ok, _, vac = ps.solicitar_vacacion(
            emp_id,
            user_id=admin_id,
            data={"anio": "2026", "fecha_desde": "2026-08-01", "fecha_hasta": "2026-08-03"},
        )
        assert ok and vac is not None
        vac_id = vac.id

    r = auth_client.post(
        "/personal/vacaciones",
        data={
            "action": "modificar",
            "vacacion_id": str(vac_id),
            "fecha_desde": "2026-08-10",
            "fecha_hasta": "2026-08-12",
            "motivo_responsable": "Cobertura de turno",
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        from app.models import PersonalVacacion

        vac = db.session.get(PersonalVacacion, vac_id)
        assert vac.estado == "modificada"

    r = auth_client.post(
        "/personal/mis-vacaciones",
        data={"action": "confirmar", "vacacion_id": str(vac_id)},
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        from app.models import PersonalVacacion

        vac = db.session.get(PersonalVacacion, vac_id)
        assert vac.estado == "aprobada"
        assert vac.confirmada_empleado_at is not None


def test_vacaciones_workflow_rechazo_empleado_confirma(auth_client, app):
    from app.extensions import db
    from app.models import EmpleadoPersonal, PersonalVacacion, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        emp_id = emp.id
        admin_id = admin.id
        ps.set_responsable_vacaciones(admin_id, by_user_id=admin_id)
        ps.save_vacacion_periodo(
            {"empleado_id": str(emp_id), "anio": "2026", "dias_asignados": "10"},
            user_id=admin_id,
        )
        _, _, vac = ps.solicitar_vacacion(
            emp_id,
            user_id=admin_id,
            data={"anio": "2026", "fecha_desde": "2026-09-01", "fecha_hasta": "2026-09-02"},
        )
        vac_id = vac.id

    r = auth_client.post(
        "/personal/vacaciones",
        data={
            "action": "rechazar",
            "vacacion_id": str(vac_id),
            "motivo_responsable": "Falta personal",
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    r = auth_client.post(
        "/personal/mis-vacaciones",
        data={"action": "confirmar", "vacacion_id": str(vac_id)},
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        vac = db.session.get(PersonalVacacion, vac_id)
        assert vac.estado == "cancelada"
        saldo = ps.saldo_vacacion_periodo(emp_id, 2026)
        assert saldo["usados"] == 0


def test_vacaciones_periodo_masivo(app, admin_user):
    from app.extensions import db
    from app.models import User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        ok, msg, n = ps.save_vacacion_periodo_masivo(
            {"anio": "2027", "dias_asignados": "21"},
            user_id=admin.id,
        )
        assert ok and n >= 1
        assert len(ps.list_vacacion_periodos(anio=2027)) >= 1


def test_vacaciones_admin_solicitar_empleado(auth_client, app):
    from app.extensions import db
    from app.models import User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = ps.get_empleado_by_user_id(admin.id)
        ps.save_vacacion_periodo(
            {"empleado_id": str(emp.id), "anio": "2026", "dias_asignados": "14"},
            user_id=admin.id,
        )
        emp_id = emp.id

    r = auth_client.post(
        "/personal/vacaciones",
        data={
            "action": "solicitar_empleado",
            "empleado_id": str(emp_id),
            "anio": "2026",
            "fecha_desde": "2026-11-01",
            "fecha_hasta": "2026-11-03",
        },
        follow_redirects=False,
    )
    assert r.status_code in (302, 303)

    with app.app_context():
        vacs = ps.list_vacaciones(empleado_id=emp_id, estado="solicitada")
        assert any(v.fecha_desde.isoformat() == "2026-11-01" for v in vacs)


def test_responsable_vacaciones_usuario_angel(app, admin_user):
    from app.extensions import db
    from app.models import User
    from app.services import personal_service as ps
    from app.user_roles import ROLE_SOLO_LECTURA_TOTAL

    with app.app_context():
        angel = User(
            username="pytest_angel",
            nombre_completo="Angel Test",
            password_hash="x",
            is_admin=False,
            rol=ROLE_SOLO_LECTURA_TOTAL,
            activo=True,
        )
        db.session.add(angel)
        db.session.commit()
        angel_id = angel.id

        ok, msg = ps.set_responsable_vacaciones(angel_id, by_user_id=1, email="angel@test.local")
        assert ok, msg
        assert ps.user_is_responsable_vacaciones(angel)

        ok2, msg2 = ps.set_responsable_vacaciones(angel_id, by_user_id=1, email="")
        assert not ok2


def test_vacaciones_periodo_lote(app, admin_user):
    from app.extensions import db
    from app.models import User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        empleados = ps.list_empleados(estado="activo")
        assert empleados
        ok, msg, n = ps.save_vacacion_periodo_lote(
            anio=2028,
            empleado_ids=[str(empleados[0].id)],
            dias_values=["15"],
            user_id=admin.id,
        )
        assert ok and n == 1
        saldo = ps.saldo_vacacion_periodo(empleados[0].id, 2028)
        assert saldo["asignados"] == 15


def test_vacaciones_periodo_lote_disponibles_con_usados(app, admin_user):
    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        ps.save_vacacion_periodo(
            {"empleado_id": str(emp.id), "anio": "2025", "dias_asignados": "10"},
            user_id=admin.id,
        )
        ok, _, vac = ps.solicitar_vacacion(
            emp.id,
            user_id=admin.id,
            data={"anio": "2025", "fecha_desde": "2025-12-01", "fecha_hasta": "2025-12-03"},
        )
        assert ok and vac is not None
        ok, msg, n = ps.save_vacacion_periodo_lote(
            anio=2025,
            empleado_ids=[str(emp.id)],
            dias_values=["7"],
            user_id=admin.id,
            input_mode="disponibles",
        )
        assert ok and n == 1, msg
        saldo = ps.saldo_vacacion_periodo(emp.id, 2025)
        assert saldo["usados"] == 3
        assert saldo["disponibles"] == 7
        assert saldo["asignados"] == 10


def test_vacaciones_periodo_independiente_entre_anios(app, admin_user):
    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import personal_service as ps

    with app.app_context():
        ps.sync_empleados_from_users()
        admin = db.session.query(User).filter(User.username == "pytest_admin").one()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == admin.id).one()
        ps.save_vacacion_periodo(
            {"empleado_id": str(emp.id), "anio": "2026", "dias_asignados": "14"},
            user_id=admin.id,
        )
        ok, _, _ = ps.solicitar_vacacion(
            emp.id,
            user_id=admin.id,
            data={"anio": "2026", "fecha_desde": "2026-01-10", "fecha_hasta": "2026-01-14"},
        )
        assert ok
        ok, msg, n = ps.save_vacacion_periodo_lote(
            anio=2025,
            empleado_ids=[str(emp.id)],
            dias_values=["14"],
            user_id=admin.id,
            input_mode="disponibles",
        )
        assert ok and n == 1, msg
        saldo_2025 = ps.saldo_vacacion_periodo(emp.id, 2025)
        saldo_2026 = ps.saldo_vacacion_periodo(emp.id, 2026)
        assert saldo_2025["asignados"] == 14
        assert saldo_2025["disponibles"] == 14
        assert saldo_2026["usados"] == 5
        assert saldo_2026["disponibles"] == 9


def test_resolve_empleado_prefiere_legajo_con_entrega_pendiente(app):
    from datetime import date

    from app.extensions import db
    from app.models import EmpleadoPersonal, PersonalEppItem, User
    from app.services import personal_service as ps
    from app.user_roles import ROLE_ADMINISTRACION

    with app.app_context():
        user = User(
            username="ana.admin",
            password_hash="x",
            is_admin=False,
            activo=True,
            rol=ROLE_ADMINISTRACION,
            nombre_completo="García, Ana",
        )
        db.session.add(user)
        db.session.flush()
        temp = EmpleadoPersonal(
            user_id=user.id,
            legajo=f"TMP-U{user.id}",
            apellido="García",
            nombre="Ana",
            fecha_ingreso=date.today(),
            estado="activo",
        )
        orphan = EmpleadoPersonal(
            user_id=None,
            legajo="2020-010",
            apellido="García",
            nombre="Ana",
            email="ana.admin@empresa.test",
            fecha_ingreso=date(2020, 3, 1),
            estado="activo",
        )
        db.session.add_all([temp, orphan])
        db.session.commit()
        ps.ensure_default_epp_catalog()
        item = db.session.query(PersonalEppItem).first()
        ok, _ = ps.save_entrega_epp(
            {"empleado_id": str(orphan.id), "item_id": str(item.id), "fecha": "2026-06-18", "tipo_modelo": "Modelo test", "marca": "Marca test", "certificacion": "SI", "cantidad": "1", "emp_dni": "20111222", "epp_descripcion_puesto": "Puesto test", "epp_asignados": str(item.id)},
            user_id=1,
        )
        assert ok
        user_id = user.id
        orphan_id = orphan.id

        resolved = ps.resolve_empleado_for_user(user, commit=True)
        assert resolved is not None
        assert resolved.id == orphan_id
        assert resolved.user_id == user_id
        assert ps.get_empleado_by_user_id(user_id) is not None
        assert ps.list_entregas_epp_pendientes_empleado(orphan_id)


def test_mis_entregas_epp_login_next_administracion(app):
    import re
    from datetime import date

    from werkzeug.security import generate_password_hash

    from app.extensions import db
    from app.models import EmpleadoPersonal, PersonalEppItem, User
    from app.services import personal_service as ps
    from app.user_roles import ROLE_ADMINISTRACION

    with app.app_context():
        user = User(
            username="maria.adm",
            password_hash=generate_password_hash("clave-test"),
            is_admin=False,
            activo=True,
            rol=ROLE_ADMINISTRACION,
            nombre_completo="López, María",
        )
        db.session.add(user)
        db.session.flush()
        emp = EmpleadoPersonal(
            user_id=None,
            legajo="2019-007",
            apellido="López",
            nombre="María",
            email="maria.adm@empresa.test",
            fecha_ingreso=date(2019, 1, 1),
            estado="activo",
        )
        db.session.add(emp)
        db.session.commit()
        ps.ensure_default_epp_catalog()
        item = db.session.query(PersonalEppItem).first()
        ok, _ = ps.save_entrega_epp(
            {"empleado_id": str(emp.id), "item_id": str(item.id), "fecha": "2026-06-18", "tipo_modelo": "Modelo test", "marca": "Marca test", "certificacion": "SI", "cantidad": "1", "emp_dni": "20111222", "epp_descripcion_puesto": "Puesto test", "epp_asignados": str(item.id)},
            user_id=1,
        )
        assert ok
        assert emp.user_id == user.id

    client = app.test_client()
    r = client.get("/login?next=/personal/mis-entregas-epp")
    assert r.status_code == 200
    csrf = re.search(r'name="csrf_token"\s+value="([^"]+)"', r.get_data(as_text=True)).group(1)
    r2 = client.post(
        "/login",
        data={
            "username": "maria.adm",
            "password": "clave-test",
            "csrf_token": csrf,
            "next": "/personal/mis-entregas-epp",
        },
        follow_redirects=False,
    )
    assert r2.status_code in (302, 303)
    assert "/personal/mis-entregas-epp" in (r2.headers.get("Location") or "")
    r3 = client.get("/personal/mis-entregas-epp")
    assert r3.status_code == 200
    assert b"Confirmar entrega" in r3.data

def test_legajo_puesto_syncs_with_organigrama(app):
    """Puesto del legajo <-> organigrama (no usa el rol/perfil del sistema)."""
    from datetime import date
    from werkzeug.security import generate_password_hash

    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import personal_service as ps
    from app.services import sgi_anexo_service as anexo_svc

    with app.app_context():
        u = User(
            username="pytest_legajo_org",
            password_hash=generate_password_hash("x"),
            rol="administracion",
            activo=True,
        )
        db.session.add(u)
        db.session.flush()
        emp = EmpleadoPersonal(
            legajo="2099-099",
            apellido="Org",
            nombre="Test",
            fecha_ingreso=date(2099, 1, 1),
            estado="activo",
            user_id=u.id,
            puesto="",
        )
        db.session.add(emp)
        db.session.commit()

        ok, msg, saved = ps.save_empleado(
            {
                "apellido": "Org",
                "nombre": "Test",
                "fecha_ingreso": "2099-01-01",
                "estado": "activo",
                "org_puestos": ["responsable_mantenimiento", "choferes"],
            },
            empleado_id=emp.id,
            user_id=u.id,
        )
        assert ok, msg
        db.session.refresh(emp)
        label = emp.puesto or ""
        assert "MANTENIMIENTO" in label.upper() or "mantenimiento" in label.lower()
        assert "CHOFER" in label.upper() or "chofer" in label.lower()

        # Admin/organigrama sync refleja en legajo
        anexo_svc.organigrama_sync_user_puestos(int(u.id), ["operarios_planta"])
        db.session.refresh(emp)
        assert "OPERARIOS" in (emp.puesto or "").upper() or "planta" in (emp.puesto or "").lower()


def test_legajo_tab_procedimientos_aprobados_asignados(auth_client, app):
    from werkzeug.security import generate_password_hash

    from app.extensions import db
    from app.models import EmpleadoPersonal, User
    from app.services import archivo_service as avs
    from app.services import personal_service as ps
    from app.services import sgi_documento_perfil_service as perfil_svc
    from app.services import sgi_procedimiento_service as proc_svc
    from app.user_roles import ROLE_MANTENIMIENTO, ROLE_OPERACIONES

    with app.app_context():
        editor = db.session.query(User).filter(User.username == "pytest_admin").one()
        op = User(
            username="pytest_legajo_op",
            password_hash=generate_password_hash("x"),
            rol=ROLE_OPERACIONES,
            activo=True,
            is_admin=False,
        )
        db.session.add(op)
        db.session.commit()
        ps.sync_empleados_from_users()
        emp = db.session.query(EmpleadoPersonal).filter(EmpleadoPersonal.user_id == op.id).one()
        emp_id = emp.id

        doc_ok, rev_ok, err = proc_svc.create_procedimiento_visual(
            "PG", editor.id, "tester", titulo="HIGIENE PLANTA LEGAJO"
        )
        assert err is None
        perfil_svc.sync_perfiles_documento(doc_ok.id, [ROLE_OPERACIONES])
        ok, msg, _ = proc_svc.save_revision_content(
            rev_ok.id,
            {
                "titulo": "HIGIENE PLANTA LEGAJO",
                "secciones": {},
                "registros": [
                    {
                        "nombre": "Planilla higiene",
                        "quien_archiva": "Planta",
                        "como": "Papel",
                        "donde": "Oficina",
                        "tiempo_guarda": "1 año",
                        "usuarios": "Operadores",
                        "disposicion_final": "Archivo",
                    }
                ],
                "anexos": [],
            },
            editor.id,
            "tester",
        )
        assert ok, msg
        rev_ok.reviso = "R"
        rev_ok.revisor_correo = "r@example.com"
        rev_ok.aprobo = "A"
        rev_ok.aprobador_correo = "a@example.com"
        db.session.commit()
        ok, msg = proc_svc.enviar_a_revision(rev_ok.id, editor.id, "tester")
        assert ok, msg
        ok, msg = proc_svc.marcar_como_revisado(rev_ok.id, editor.id, "tester")
        assert ok, msg
        ok, msg = proc_svc.aprobar_revision(rev_ok.id, editor.id, "tester")
        assert ok, msg
        doc_ok_id, rev_ok_id = doc_ok.id, rev_ok.id
        payload = proc_svc.revision_to_payload(proc_svc.get_revision(rev_ok_id))
        registro_id = payload["registros"][0]["id"]

        doc_other, rev_other, err2 = proc_svc.create_procedimiento_visual(
            "PO", editor.id, "tester", titulo="MANTENIMIENTO SOLO"
        )
        assert err2 is None
        perfil_svc.sync_perfiles_documento(doc_other.id, [ROLE_MANTENIMIENTO])
        rev_other.reviso = "R"
        rev_other.revisor_correo = "r@example.com"
        rev_other.aprobo = "A"
        rev_other.aprobador_correo = "a@example.com"
        db.session.commit()
        ok, msg = proc_svc.enviar_a_revision(rev_other.id, editor.id, "tester")
        assert ok, msg
        ok, msg = proc_svc.marcar_como_revisado(rev_other.id, editor.id, "tester")
        assert ok, msg
        ok, msg = proc_svc.aprobar_revision(rev_other.id, editor.id, "tester")
        assert ok, msg

        doc_draft, _rev_d, err3 = proc_svc.create_procedimiento_visual(
            "PG", editor.id, "tester", titulo="BORRADOR NO DEBE SALIR"
        )
        assert err3 is None
        perfil_svc.sync_perfiles_documento(doc_draft.id, [ROLE_OPERACIONES])
        db.session.commit()

        tree = avs.hub_tree(for_user=op, solo_aprobados=True)
        n = sum(len(s["procedimientos"]) for s in tree)
        titles = [it["doc"].titulo for s in tree for it in s["procedimientos"]]
        assert n == 1
        assert "HIGIENE PLANTA LEGAJO" in titles
        assert "MANTENIMIENTO SOLO" not in titles
        assert "BORRADOR NO DEBE SALIR" not in titles

    r = auth_client.get(f"/personal/legajos/{emp_id}?tab=procedimientos")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "Procedimientos" in html
    assert "HIGIENE PLANTA LEGAJO" in html
    assert "Planilla higiene" in html or "PLANILLA HIGIENE" in html
    assert "MANTENIMIENTO SOLO" not in html
    assert "BORRADOR NO DEBE SALIR" not in html
    assert f"/sgi/pg/procedimientos/{doc_ok_id}/revision/{rev_ok_id}/export/pdf" in html
    assert f"/archivo/procedimientos/{doc_ok_id}/registros/{registro_id}" in html



def test_listas_muestran_solo_activos_por_defecto(auth_client, app):
    from werkzeug.security import generate_password_hash

    from app.extensions import db
    from app.models import User

    with app.app_context():
        db.session.add_all([
            User(username="pt_pasante_baja", password_hash=generate_password_hash("x"), is_admin=False, activo=False, rol="laboratorista"),
            User(username="pt_operador_activo", password_hash=generate_password_hash("x"), is_admin=False, activo=True, rol="operaciones"),
        ])
        db.session.commit()
    html = auth_client.get("/admin/usuarios").get_data(as_text=True)
    assert "pt_operador_activo" in html and "pt_pasante_baja" not in html
    assert "Ver también desactivados" in html
    assert "pt_pasante_baja" in auth_client.get("/admin/usuarios?inactivos=1").get_data(as_text=True)
    legajos = auth_client.get("/personal/legajos").get_data(as_text=True)
    assert "pt_operador_activo" in legajos and "pt_pasante_baja" not in legajos
    assert "pt_pasante_baja" in auth_client.get("/personal/legajos?estado=todos").get_data(as_text=True)
