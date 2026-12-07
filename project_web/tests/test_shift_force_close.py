from __future__ import annotations

import re

import pytest


def _csrf(html: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert m is not None
    return m.group(1)


def _login(client, username: str, password: str) -> None:
    page = client.get("/login")
    r = client.post("/login", data={"username": username, "password": password, "csrf_token": _csrf(page.get_data(as_text=True))})
    assert r.status_code in (302, 303)


@pytest.fixture
def turno_abierto(app):
    from werkzeug.security import generate_password_hash

    from app.extensions import db
    from app.models import ShiftSession, User
    from app.user_roles import ROLE_OPERACIONES, ROLE_RESPONSABLE_LABORATORIO

    with app.app_context():
        op = User(username="pt_op_olvido", password_hash=generate_password_hash("x1"), is_admin=False, activo=True, rol=ROLE_OPERACIONES)
        op2 = User(username="pt_op_sig", password_hash=generate_password_hash("x2"), is_admin=False, activo=True, rol=ROLE_OPERACIONES)
        lab = User(username="pt_lucia", nombre_completo="Lucía Test", password_hash=generate_password_hash("x3"), is_admin=False, activo=True, rol=ROLE_RESPONSABLE_LABORATORIO)
        db.session.add_all([op, op2, lab])
        db.session.flush()
        s = ShiftSession(user_id=int(op.id), effective_role=ROLE_OPERACIONES, started_at_iso="2026-10-07T16:50:24",
                         status="open", created_at_iso="2026-10-07T16:50:24", updated_at_iso="2026-10-07T16:50:24")
        db.session.add(s)
        db.session.commit()
        return {"session_id": int(s.id), "op_id": int(op.id)}


def test_responsable_laboratorio_cierra_turno_olvidado(app, client, turno_abierto):
    from app.extensions import db
    from app.models import ShiftHandover, ShiftSession

    _login(client, "pt_lucia", "x3")
    assert "Cerrar turno olvidado" in client.get("/dashboard").get_data(as_text=True)
    page = client.get("/operacion/turno/cerrar-olvidado")
    assert page.status_code == 200
    r = client.post("/operacion/turno/cerrar-olvidado", data={
        "csrf_token": _csrf(page.get_data(as_text=True)),
        "hypochlorite_stock_liters": "12500", "motivo": "Se fue sin entregar", "confirmar": "1",
    })
    assert r.status_code in (302, 303)
    with app.app_context():
        s = db.session.get(ShiftSession, turno_abierto["session_id"])
        assert s.status == "closed" and s.ended_at_iso
        ho = db.session.query(ShiftHandover).filter_by(shift_session_id=s.id).one()
        assert ho.status == "pending_reception"
        assert ho.outgoing_user_id == turno_abierto["op_id"]
        assert ho.hypochlorite_stock_liters == 12500
        assert "Lucía Test" in ho.closing_notes and "Se fue sin entregar" in ho.closing_notes


def test_cierre_exige_stock_y_confirmacion(app, client, turno_abierto):
    from app.extensions import db
    from app.models import ShiftSession

    _login(client, "pt_lucia", "x3")
    page = client.get("/operacion/turno/cerrar-olvidado")
    client.post("/operacion/turno/cerrar-olvidado", data={"csrf_token": _csrf(page.get_data(as_text=True)), "motivo": "x", "confirmar": "1"})
    client.post("/operacion/turno/cerrar-olvidado", data={"csrf_token": _csrf(page.get_data(as_text=True)), "hypochlorite_stock_liters": "100", "motivo": "x"})
    with app.app_context():
        assert db.session.get(ShiftSession, turno_abierto["session_id"]).status == "open"


def test_operador_no_puede_cerrar_turno_ajeno(app, client, turno_abierto):
    from app.extensions import db
    from app.models import ShiftSession

    _login(client, "pt_op_sig", "x2")
    r = client.get("/operacion/turno/cerrar-olvidado")
    assert r.status_code in (302, 303)
    r = client.post("/operacion/turno/cerrar-olvidado", data={"hypochlorite_stock_liters": "1", "motivo": "x", "confirmar": "1"})
    with app.app_context():
        assert db.session.get(ShiftSession, turno_abierto["session_id"]).status == "open"


def test_el_siguiente_operador_recepciona_el_turno_cerrado(app, client, turno_abierto):
    from app.extensions import db
    from app.models import ShiftSession, User
    from app.services import shift_handover_service as sh

    with app.app_context():
        lab = db.session.query(User).filter_by(username="pt_lucia").one()
        s = db.session.get(ShiftSession, turno_abierto["session_id"])
        ho = sh.persist_forced_handover({"hypochlorite_stock_liters": "900", "stock_confirmado": "900", "motivo": "olvido", "confirmar": "1"}, lab, s, "2026-10-08T07:00:00")
        hid = int(ho.id)
    _login(client, "pt_op_sig", "x2")
    page = client.get(f"/operacion/turno/recibir/{hid}")
    assert page.status_code == 200
    r = client.post(f"/operacion/turno/recibir/{hid}", data={
        "csrf_token": _csrf(page.get_data(as_text=True)), "confirm_read": "1",
        "reception_mode": "accepted", "with_laboratorist": "no",
    })
    assert r.status_code in (302, 303)
    with app.app_context():
        nuevo = sh.get_open_shift_session()
        assert nuevo is not None and nuevo.user.username == "pt_op_sig"


def _handover_pendiente(app, turno_abierto, stock: str) -> int:
    from app.extensions import db
    from app.models import ShiftSession, User
    from app.services import shift_handover_service as sh

    with app.app_context():
        lab = db.session.query(User).filter_by(username="pt_lucia").one()
        s = db.session.get(ShiftSession, turno_abierto["session_id"])
        return int(sh.persist_forced_handover({"hypochlorite_stock_liters": stock, "stock_confirmado": stock, "motivo": "x", "confirmar": "1"}, lab, s, "2026-10-08T07:00:00").id)


def test_el_entrante_corrige_el_stock_al_recibir(app, client, turno_abierto):
    from app.extensions import db
    from app.models import ShiftHandover

    hid = _handover_pendiente(app, turno_abierto, "1700")
    _login(client, "pt_op_sig", "x2")
    page = client.get(f"/operacion/turno/recibir/{hid}")
    assert "stock_corregido" in page.get_data(as_text=True)
    r = client.post(f"/operacion/turno/recibir/{hid}", data={
        "csrf_token": _csrf(page.get_data(as_text=True)), "confirm_read": "1",
        "reception_mode": "accepted", "with_laboratorist": "no", "stock_corregido": "17.000",
    })
    assert r.status_code in (302, 303)
    with app.app_context():
        ho = db.session.get(ShiftHandover, hid)
        assert ho.status == "received"
        assert ho.hypochlorite_stock_liters == 17000
        assert ho.hypochlorite_stock_liters_informado == 1700
        assert ho.reception_status == "accepted_with_observations"
        assert "informado 1.700 L, real 17.000 L" in ho.reception_notes
    detalle = client.get(f"/operacion/turno/historial/{hid}")
    assert detalle.status_code == 200
    assert "el saliente informó 1700" in detalle.get_data(as_text=True)


def test_recibir_sin_corregir_no_toca_el_stock(app, client, turno_abierto):
    from app.extensions import db
    from app.models import ShiftHandover

    hid = _handover_pendiente(app, turno_abierto, "9000")
    _login(client, "pt_op_sig", "x2")
    page = client.get(f"/operacion/turno/recibir/{hid}")
    client.post(f"/operacion/turno/recibir/{hid}", data={
        "csrf_token": _csrf(page.get_data(as_text=True)), "confirm_read": "1",
        "reception_mode": "accepted", "with_laboratorist": "no", "stock_corregido": "",
    })
    with app.app_context():
        ho = db.session.get(ShiftHandover, hid)
        assert ho.status == "received" and ho.reception_status == "accepted"
        assert ho.hypochlorite_stock_liters == 9000 and ho.hypochlorite_stock_liters_informado is None


def test_parse_stock_corregido():
    from app.services.shift_handover_service import _parse_stock_corregido as p

    assert p("", 100) is None
    assert p("100", 100) is None
    assert p("17.000", 1700) == 17000
    assert p("17000", 1700) == 17000
    assert p("15.500,5", 0) == 15500.5
    assert p("12.5", 0) == 12.5
    with pytest.raises(ValueError):
        p("mucho", 0)


def _ingreso_camion_despues_de_entregar(app, litros: float = 19_700.0) -> None:
    from app.extensions import db
    from app.models import IngresoStock

    with app.app_context():
        db.session.add(IngresoStock(categoria="producto_terminado", producto="Hipoclorito", marca="QDV", vencimiento="-",
                                    lote="L1", cantidad=litros, unidad="L", fecha="2026-10-08", hora="09:00",
                                    operador="Lucía", created_at_iso="2026-10-08T09:00:00"))
        db.session.commit()


def test_con_camion_en_el_medio_no_se_acepta_el_stock_de_la_entrega(app, client, turno_abierto):
    """Entró un camión después de entregar: el entrante tiene que medir y corregir, o explicar por qué no cambia."""
    from app.extensions import db
    from app.models import ShiftHandover

    hid = _handover_pendiente(app, turno_abierto, "9500")
    _ingreso_camion_despues_de_entregar(app)
    _login(client, "pt_op_sig", "x2")
    page = client.get(f"/operacion/turno/recibir/{hid}")
    html = page.get_data(as_text=True)
    assert "entraron 19.700 L" in html and "29.200 L" in html
    base = {"csrf_token": _csrf(html), "confirm_read": "1", "reception_mode": "accepted", "with_laboratorist": "no"}

    r = client.post(f"/operacion/turno/recibir/{hid}", data=base, follow_redirects=True)
    assert "Medí los tanques" in r.get_data(as_text=True)
    with app.app_context():
        assert db.session.get(ShiftHandover, hid).status == "pending_reception"

    client.post(f"/operacion/turno/recibir/{hid}", data=base | {"stock_corregido": "29000"})
    with app.app_context():
        ho = db.session.get(ShiftHandover, hid)
        assert ho.status == "received" and ho.hypochlorite_stock_liters == 29_000
        assert ho.hypochlorite_stock_liters_informado == 9_500


def test_con_camion_en_el_medio_se_puede_explicar_en_observaciones(app, client, turno_abierto):
    from app.extensions import db
    from app.models import ShiftHandover

    hid = _handover_pendiente(app, turno_abierto, "9500")
    _ingreso_camion_despues_de_entregar(app)
    _login(client, "pt_op_sig", "x2")
    page = client.get(f"/operacion/turno/recibir/{hid}")
    client.post(f"/operacion/turno/recibir/{hid}", data={
        "csrf_token": _csrf(page.get_data(as_text=True)), "confirm_read": "1", "reception_mode": "accepted",
        "with_laboratorist": "no", "reception_notes": "El camión se descargó en el tanque de reserva",
    })
    with app.app_context():
        ho = db.session.get(ShiftHandover, hid)
        assert ho.status == "received" and ho.reception_status == "accepted_with_observations"
        assert ho.hypochlorite_stock_liters == 9_500


def test_stock_de_cierre_bajo_pide_confirmacion():
    from app.services import shift_handover_service as sh

    assert sh.stock_de_cierre({"hypochlorite_stock_liters": "9.340"}, "x") == 9340
    assert sh.stock_de_cierre({"hypochlorite_stock_liters": "26.500"}, "x") == 26500
    assert sh.stock_de_cierre({"hypochlorite_stock_liters": "0"}, "x") == 0
    for raw in ("934", "26,5", "17"):
        with pytest.raises(sh.StockCierreSospechoso):
            sh.stock_de_cierre({"hypochlorite_stock_liters": raw}, "x")
    assert sh.stock_de_cierre({"hypochlorite_stock_liters": "934", "stock_confirmado": "934"}, "x") == 934
    with pytest.raises(sh.StockCierreSospechoso):  # cambió el número: se vuelve a preguntar
        sh.stock_de_cierre({"hypochlorite_stock_liters": "93", "stock_confirmado": "934"}, "x")


def test_cierre_olvidado_con_stock_bajo_vuelve_a_preguntar(app, client, turno_abierto):
    from app.extensions import db
    from app.models import ShiftHandover

    _login(client, "pt_lucia", "x3")
    page = client.get("/operacion/turno/cerrar-olvidado")
    data = {"csrf_token": _csrf(page.get_data(as_text=True)), "hypochlorite_stock_liters": "934", "motivo": "x", "confirmar": "1"}
    r = client.post("/operacion/turno/cerrar-olvidado", data=data)
    html = r.get_data(as_text=True)
    assert "934 litros" in html and 'name="stock_confirmado" value="934"' in html
    with app.app_context():
        assert db.session.query(ShiftHandover).count() == 0
    client.post("/operacion/turno/cerrar-olvidado", data={**data, "stock_confirmado": "934"})
    with app.app_context():
        assert db.session.query(ShiftHandover).one().hypochlorite_stock_liters == 934


def _entrega_propia(app, turno_abierto, handed_over_at: str) -> int:
    from app.extensions import db
    from app.models import ShiftSession, User
    from app.services import shift_handover_service as sh

    with app.app_context():
        op = db.session.get(User, turno_abierto["op_id"])
        s = db.session.get(ShiftSession, turno_abierto["session_id"])
        sh.persist_handover_submission({"hypochlorite_stock_liters": "9000"}, op, s, [], handed_over_at)
        return int(sh.get_pending_handover().id)


def test_no_recibe_su_propia_entrega_reciente(app, client, turno_abierto, monkeypatch):
    from app.services import shift_handover_service as sh

    hid = _entrega_propia(app, turno_abierto, "2026-10-08T07:00:00")
    monkeypatch.setattr(sh, "now_local_iso", lambda: "2026-10-08T13:00:00")
    _login(client, "pt_op_olvido", "x1")
    r = client.get(f"/operacion/turno/recibir/{hid}")
    assert r.status_code in (302, 303)


def test_vuelve_a_recibir_su_entrega_tras_7_horas(app, client, turno_abierto, monkeypatch):
    from app.extensions import db
    from app.models import ShiftHandover
    from app.services import shift_handover_service as sh

    hid = _entrega_propia(app, turno_abierto, "2026-10-08T07:00:00")
    monkeypatch.setattr(sh, "now_local_iso", lambda: "2026-10-08T14:30:00")
    _login(client, "pt_op_olvido", "x1")
    page = client.get(f"/operacion/turno/recibir/{hid}")
    assert page.status_code == 200
    assert "nadie la recibió" in page.get_data(as_text=True)
    r = client.post(f"/operacion/turno/recibir/{hid}", data={
        "csrf_token": _csrf(page.get_data(as_text=True)), "confirm_read": "1",
        "reception_mode": "accepted", "with_laboratorist": "no",
    })
    assert r.status_code in (302, 303)
    with app.app_context():
        ho = db.session.get(ShiftHandover, hid)
        assert ho.status == "received" and ho.reception_status == "accepted_with_observations"
        assert "operador siguiente no recibió su turno" in ho.reception_notes
        assert sh.get_open_shift_session().user_id == turno_abierto["op_id"]
