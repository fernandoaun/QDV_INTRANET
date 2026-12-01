"""Proveedores (QDV-PG-12): Listado (QDV-RG-PG-12_02) y Evaluación de proveedores (QDV-RG-PG-12_03).

Crea las tablas, designa al evaluador (usuario `silvano`, si existe), carga el listado inicial con los
proveedores que figuran como «marca» en los ingresos de stock (nombres unificados) y asocia los registros
del PG-12 a los módulos nuevos.

Revision ID: 20261201_proveedores
Revises: 20261124_firmas_capacitacion_revdir
Create Date: 2026-12-01
"""
from datetime import date, datetime, timezone

from alembic import op
import sqlalchemy as sa

revision: str = "20261201_proveedores"
down_revision: str | None = "20261124_firmas_capacitacion_revdir"
branch_labels: str | None = None
depends_on: str | None = None

FECHA_ALTA = date(2026, 12, 1)
OBS_ALTA = (
    "Alta inicial del listado (01/12/2026): proveedor con compras registradas en los ingresos de stock antes de "
    "implementar el listado. Queda aprobado por su historial hasta su primera evaluación."
)
# (razón social, rubro, crítico, nombres con que figura en los ingresos de stock)
PROVEEDORES = (
    ("Sal Aurora", "Materias primas", True, ("Sal Aurora", "SAL AURORA", "LA AURORA")),
    ("Química Industrial Bahiense S.A.", "Materias primas", True,
     ("Química Industrial Bahiense S.A.", "Quimica Industrial", "Química Ind Bahiense S.A")),
    ("Laboratorios Químicos S.R.L.", "Materias primas", True, ("Laboratorios Químicos S.R.L", "Laboratorios químicos S.R.L")),
    ("Mud Oil Services S.R.L.", "Materias primas", True, ("MUD OIL SERVICES S.R.L", "Mud Oil Services SRL")),
    ("Filtron", "Insumos", False, ("Filtron",)),
    ("M3 Nemáticos S.R.L.", "Insumos", False, ("M3 NEMATICOS S.R.L",)),
    ("Cicarelli", "Reactivos de laboratorio", False, ("Cicarelli", "CICARELLI", "Cecarelli")),
    ("Quimisur", "Reactivos de laboratorio", False, ("Quimisur", "QUIMISUR")),
    ("Biopack", "Reactivos de laboratorio", False, ("Biopack",)),
    ("Anedra", "Reactivos de laboratorio", False, ("Anedra",)),
    ("Lutzer", "Reactivos de laboratorio", False, ("Lutzer",)),
    ("San Remo", "Reactivos de laboratorio", False, ("San Remo",)),
)
MODULOS = {"QDV-RG-PG-12_02": "proveedores", "QDV-RG-PG-12_03": "proveedores_evaluacion"}


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())
    now = sa.text("CURRENT_TIMESTAMP")

    if "proveedores" not in tables:
        op.create_table(
            "proveedores",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("razon_social", sa.String(255), nullable=False),
            sa.Column("cuit", sa.String(20), nullable=False, server_default=""),
            sa.Column("rubro", sa.String(60), nullable=False, server_default=""),
            sa.Column("provee", sa.Text(), nullable=False, server_default=""),
            sa.Column("critico", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("contacto", sa.String(255), nullable=False, server_default=""),
            sa.Column("telefono", sa.String(60), nullable=False, server_default=""),
            sa.Column("email", sa.String(255), nullable=False, server_default=""),
            sa.Column("estado", sa.String(30), nullable=False, server_default="Aprobado"),
            sa.Column("fecha_estado", sa.Date(), nullable=True),
            sa.Column("nombres_stock", sa.Text(), nullable=False, server_default=""),
            sa.Column("observaciones", sa.Text(), nullable=False, server_default=""),
            sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        )
    if "evaluaciones_proveedor" not in tables:
        op.create_table(
            "evaluaciones_proveedor",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("numero", sa.Integer(), nullable=False, index=True),
            sa.Column("proveedor_id", sa.Integer(), sa.ForeignKey("proveedores.id", ondelete="RESTRICT"), nullable=False,
                      index=True),
            sa.Column("periodo", sa.String(20), nullable=False, server_default=""),
            sa.Column("fecha", sa.Date(), nullable=True),
            sa.Column("evaluador", sa.String(255), nullable=False, server_default=""),
            sa.Column("calidad", sa.Integer(), nullable=True),
            sa.Column("plazos", sa.Integer(), nullable=True),
            sa.Column("documentacion", sa.Integer(), nullable=True),
            sa.Column("reclamos", sa.Integer(), nullable=True),
            sa.Column("fundamento", sa.Text(), nullable=False, server_default=""),
            sa.Column("acciones", sa.Text(), nullable=False, server_default="[]"),
            sa.Column("firma_user_id", sa.Integer(), sa.ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True),
            sa.Column("firma_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        )
    if "proveedores_cambios" not in tables:
        op.create_table(
            "proveedores_cambios",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("proveedor_id", sa.Integer(), sa.ForeignKey("proveedores.id", ondelete="CASCADE"), nullable=True,
                      index=True),
            sa.Column("evaluacion_id", sa.Integer(), sa.ForeignKey("evaluaciones_proveedor.id", ondelete="CASCADE"),
                      nullable=True, index=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True),
            sa.Column("campo", sa.String(32), nullable=False),
            sa.Column("antes", sa.Text(), nullable=True),
            sa.Column("despues", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now, index=True),
        )

    # Evaluador designado: Silvano Pacher (lo hace en la práctica, según Gerencia, 01/12/2026).
    if "app_parametros" in tables and "usuarios" in tables:
        uid = bind.execute(sa.text("select id from usuarios where username = 'silvano' and activo")).scalar()
        existe = bind.execute(sa.text("select 1 from app_parametros where clave = 'proveedores_evaluador_user_id'")).scalar()
        if uid and not existe:
            bind.execute(
                sa.text("insert into app_parametros (clave, valor, updated_at) values ('proveedores_evaluador_user_id', :v, :t)"),
                {"v": str(uid), "t": datetime.now(timezone.utc)},
            )

    # Listado inicial desde los ingresos de stock (solo si está vacío).
    if "ingresos_stock" in tables and not bind.execute(sa.text("select count(*) from proveedores")).scalar():
        ts = datetime.now(timezone.utc)
        for razon, rubro, critico, nombres in PROVEEDORES:
            prods = [
                r[0] for r in bind.execute(
                    sa.text("select distinct producto from ingresos_stock where marca in :n order by producto")
                    .bindparams(sa.bindparam("n", expanding=True)),
                    {"n": list(nombres)},
                )
            ]
            if not prods:
                continue
            unicos = list(dict.fromkeys(p.strip() for p in prods if p and p.strip()))
            vistos, provee = set(), []
            for p in unicos:  # «Sal gruesa lavada» y «Sal Gruesa Lavada» → uno
                if p.lower() not in vistos:
                    vistos.add(p.lower())
                    provee.append(p)
            pid = bind.execute(
                sa.text(
                    "insert into proveedores (razon_social, rubro, provee, critico, estado, fecha_estado, nombres_stock, "
                    "observaciones, activo, created_at, updated_at) values (:r, :ru, :pr, :c, 'Aprobado', :f, :n, :o, "
                    ":a, :t, :t) returning id"
                ),
                {"r": razon, "ru": rubro, "pr": ", ".join(provee), "c": critico, "f": FECHA_ALTA, "n": "\n".join(nombres),
                 "o": OBS_ALTA, "a": True, "t": ts},
            ).scalar()
            bind.execute(
                sa.text("insert into proveedores_cambios (proveedor_id, campo, despues, created_at) values (:p, 'alta', :d, :t)"),
                {"p": pid, "d": f"{razon} (Aprobado) — alta inicial desde los ingresos de stock", "t": ts},
            )

    # Registros del PG-12 → módulos nuevos (todas las revisiones que los tengan sin módulo).
    if "sgi_procedimiento_registros" in tables:
        for codigo, modulo in MODULOS.items():
            bind.execute(
                sa.text(
                    "update sgi_procedimiento_registros set modulo = :m, association_type = 'existing_module' "
                    "where nombre like :c and coalesce(modulo, '') = ''"
                ),
                {"m": modulo, "c": f"{codigo} %"},
            )


def downgrade():
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "update sgi_procedimiento_registros set modulo = '', association_type = '' "
            "where modulo in ('proveedores', 'proveedores_evaluacion')"
        )
    )
    bind.execute(sa.text("delete from app_parametros where clave = 'proveedores_evaluador_user_id'"))
    op.drop_table("proveedores_cambios")
    op.drop_table("evaluaciones_proveedor")
    op.drop_table("proveedores")
