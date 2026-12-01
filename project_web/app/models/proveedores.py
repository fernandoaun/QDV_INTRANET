from __future__ import annotations

from datetime import datetime, timezone

from app.extensions import db


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Proveedor(db.Model):
    """Un renglón del Listado de proveedores (registro SGI QDV-RG-PG-12_02)."""

    __tablename__ = "proveedores"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    razon_social = db.Column(db.String(255), nullable=False)
    cuit = db.Column(db.String(20), nullable=False, default="", server_default="")
    rubro = db.Column(db.String(60), nullable=False, default="", server_default="")
    provee = db.Column(db.Text, nullable=False, default="", server_default="")
    critico = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    contacto = db.Column(db.String(255), nullable=False, default="", server_default="")
    telefono = db.Column(db.String(60), nullable=False, default="", server_default="")
    email = db.Column(db.String(255), nullable=False, default="", server_default="")
    # Aprobado / Aprobado condicional / Desaprobado (PG-12, 5.6). Lo actualiza cada evaluación.
    estado = db.Column(db.String(30), nullable=False, default="Aprobado", server_default="Aprobado")
    fecha_estado = db.Column(db.Date, nullable=True)
    # Cómo figura en los ingresos de stock (campo «marca»), uno por renglón: vincula las entregas al proveedor.
    nombres_stock = db.Column(db.Text, nullable=False, default="", server_default="")
    observaciones = db.Column(db.Text, nullable=False, default="", server_default="")
    activo = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)


class EvaluacionProveedor(db.Model):
    """Una evaluación de proveedor (registro SGI QDV-RG-PG-12_03)."""

    __tablename__ = "evaluaciones_proveedor"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    numero = db.Column(db.Integer, nullable=False, index=True)
    proveedor_id = db.Column(db.Integer, db.ForeignKey("proveedores.id", ondelete="RESTRICT"), nullable=False, index=True)
    periodo = db.Column(db.String(20), nullable=False, default="", server_default="")
    fecha = db.Column(db.Date, nullable=True)
    evaluador = db.Column(db.String(255), nullable=False, default="", server_default="")
    # Puntaje 1 a 3 por criterio (PG-12, 5.6).
    calidad = db.Column(db.Integer, nullable=True)
    plazos = db.Column(db.Integer, nullable=True)
    documentacion = db.Column(db.Integer, nullable=True)
    reclamos = db.Column(db.Integer, nullable=True)
    fundamento = db.Column(db.Text, nullable=False, default="", server_default="")
    # JSON [{accion, responsable, fecha, plan_accion_id}]
    acciones = db.Column(db.Text, nullable=False, default="[]", server_default="[]")
    firma_user_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    firma_at = db.Column(db.DateTime(timezone=True), nullable=True)
    activo = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)

    proveedor = db.relationship("Proveedor", lazy="joined")
    firma_user = db.relationship("User", lazy="joined")


class ProveedorCambio(db.Model):
    """Historial de cambios del listado y de las evaluaciones (una tabla para los dos registros)."""

    __tablename__ = "proveedores_cambios"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    proveedor_id = db.Column(db.Integer, db.ForeignKey("proveedores.id", ondelete="CASCADE"), nullable=True, index=True)
    evaluacion_id = db.Column(
        db.Integer, db.ForeignKey("evaluaciones_proveedor.id", ondelete="CASCADE"), nullable=True, index=True
    )
    user_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    campo = db.Column(db.String(32), nullable=False)
    antes = db.Column(db.Text, nullable=True)
    despues = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utc_now, index=True)

    user = db.relationship("User", lazy="joined")
