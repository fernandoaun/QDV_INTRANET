from __future__ import annotations

# Catálogo de recursos ACL. Al agregar una clave nueva (módulo o submódulo),
# aparece en Admin → Perfiles como recurso sin asignar hasta que se asigne
# a un puesto / persona o se reconozca el aviso.
PERMISSION_KEYS: list[str] = [
    "produccion",
    "entregas",
    "entregas_programar",
    "entregas_cargar",
    "entregas_entregar",
    "manual",
    "salmuera",
    "bolson_carga",
    "bolson_registro",
    "stock_hub",
    "stock_ingreso_mp",
    "stock_ingreso_lab",
    "stock_consumos",
    "stock_existencias",
    "stock_historial",
    "stock_alertas_config",
    "reactor",
    "agua",
    "graficos",
    "lab_reactivos",
    "recepcion",
    "despacho",
    "admin_usuarios",
    "planificacion",
    "mantenimiento",
    "mantenimiento_equipos",
    "mantenimiento_correctivos",
    "mantenimiento_preventivos",
    "mantenimiento_recursos",
    "mantenimiento_predictivo",
    "sgi_hub",
    "sgi_documentos_edit",
    "archivo_hub",
    "archivo_edit",
    "personal",
]

# Nombre del producto en catálogo de stock (producto terminado / ingresos / consumos).
# Es el nombre canónico único en el ledger para el hipoclorito operativo (turno + Panel + trazabilidad).
HIPOCLORITO_STOCK_NOMBRE_PRODUCTO: str = "Hipoclorito"

# Categoría de stock usada en entregas que descuentan producto terminado (p. ej. hipoclorito embotellado).
ENTREGAS_STOCK_CATEGORIA: str = "producto_terminado"

# Marca fija de trazabilidad comercial/almacén para producto terminado en entregas (p. ej. hipoclorito).
# No define un stock aparte ni modifica el tope operativo del Panel (turno).
ENTREGAS_MARCA_PRODUCTO_TERMINADO_TRAZA: str = "QDV"

# Nombre comercial en catálogo de productos terminados (entregas); equivale operativamente a HIPOCLORITO_STOCK_NOMBRE_PRODUCTO.
HIPOCLORITO_PRODUCTO_TERMINADO_NOMBRE: str = "Hipoclorito de Sodio"

# Variantes históricas u otras grafías de `Entrega.producto` / `ProductoTerminado.stock_producto` equivalentes al mismo producto.
HIPOCLORITO_ENTREGA_ALIASES_ADICIONALES: tuple[str, ...] = ()

# Placeholders hasta que logística asigne cliente y destino tras la carga en camión (operaciones).
ENTREGA_CLIENTE_PENDIENTE_LOGISTICA: str = "Pendiente logística"
ENTREGA_LUGAR_PENDIENTE_LOGISTICA: str = "Sin destino"

MODULE_LABELS: dict[str, str] = {
    "salmuera": "CONTROL HIPOCLORITO",
    "reactor": "CIRCUITO DE SALMUERA",
    "agua": "CIRCUITO DE AGUA",
    "lab_reactivos": "REACTIVOS DE LABORATORIO",
}

# Módulos enlazables desde CONTROL DE REGISTROS (SGI PG/PO).
# blank_endpoint = formulario vacío; filled_endpoint = historial / listado completado.
SGI_REGISTRO_MODULOS: dict[str, dict[str, str]] = {
    "salmuera": {
        "label": MODULE_LABELS["salmuera"],
        "blank_endpoint": "produccion.salmuera",
        "filled_endpoint": "produccion.salmuera_historial",
    },
    "reactor": {
        "label": MODULE_LABELS["reactor"],
        "blank_endpoint": "produccion.reactor",
        "filled_endpoint": "produccion.reactor_historial",
    },
    "agua": {
        "label": MODULE_LABELS["agua"],
        "blank_endpoint": "produccion.agua",
        "filled_endpoint": "produccion.agua_historial",
    },
    "lab_reactivos": {
        "label": MODULE_LABELS["lab_reactivos"],
        "blank_endpoint": "produccion.lab_reactivos_nuevo",
        "filled_endpoint": "produccion.lab_reactivos",
    },
    "mantenimiento": {
        "label": "Mantenimiento",
        "blank_endpoint": "mantenimiento.hub",
        "filled_endpoint": "mantenimiento.hub",
    },
    "bolson_registro": {
        "label": "STOCK",
        "blank_endpoint": "produccion.bolson",
        "filled_endpoint": "produccion.bolson",
    },
    "entregas": {
        "label": "Entregas",
        "blank_endpoint": "entregas.nueva",
        "filled_endpoint": "entregas.historial_entregas_lista",
    },
    "stock_hub": {
        "label": "Stock y consumos",
        "blank_endpoint": "produccion.stock_hub",
        "filled_endpoint": "produccion.stock_ver",
    },
    "objetivos": {
        "label": "Programa de Objetivos",
        "blank_endpoint": "objetivos.en_blanco",
        "filled_endpoint": "objetivos.hub",
    },
    "cmass": {
        "label": "Programa CMASS",
        "blank_endpoint": "objetivos.cmass_en_blanco",
        "filled_endpoint": "objetivos.cmass_hub",
    },
    "fichas_proceso": {
        "label": "Fichas de proceso",
        "blank_endpoint": "fichas.en_blanco",
        "filled_endpoint": "fichas.hub",
    },
    "mant_ordenes": {
        "label": "Órdenes de trabajo",
        "blank_endpoint": "mantenimiento.ordenes",
        "filled_endpoint": "mantenimiento.ordenes",
    },
    "mant_fallas": {
        "label": "Reporte de fallas",
        "blank_endpoint": "mantenimiento.reportar",
        "filled_endpoint": "mantenimiento.correctivos",
    },
    "mant_equipos": {
        "label": "Inventario de equipos",
        "blank_endpoint": "mantenimiento.equipos",
        "filled_endpoint": "mantenimiento.equipos",
    },
    "mant_recursos": {
        "label": "Recursos y repuestos",
        "blank_endpoint": "mantenimiento.recursos",
        "filled_endpoint": "mantenimiento.recursos",
    },
    "mant_predictivo": {
        "label": "Análisis predictivo",
        "blank_endpoint": "mantenimiento.predictivo",
        "filled_endpoint": "mantenimiento.predictivo",
    },
    "mant_checklists": {
        "label": "Checklists de equipos",
        "blank_endpoint": "mantenimiento.checklists",
        "filled_endpoint": "mantenimiento.checklists",
    },
    "plan_mantenimiento": {
        "label": "Plan de mantenimiento",
        "blank_endpoint": "planificacion.plan_mantenimiento_en_blanco",
        "filled_endpoint": "planificacion.plan_mantenimiento",
    },
    "perfiles_puesto": {
        "label": "Perfiles de puesto",
        "blank_endpoint": "perfiles_puesto.en_blanco",
        "filled_endpoint": "perfiles_puesto.hub",
    },
    "plan_accion": {
        "label": "Plan de acción",
        "blank_endpoint": "plan_accion.en_blanco",
        "filled_endpoint": "plan_accion.hub",
    },
    "desarrollo_produccion": {
        "label": "Diseño y desarrollo de producción",
        "blank_endpoint": "desarrollo.hub",
        "filled_endpoint": "desarrollo.hub",
    },
    "solicitud_cambio": {
        "label": "Solicitudes de cambio",
        "blank_endpoint": "solicitud_cambio.en_blanco",
        "filled_endpoint": "solicitud_cambio.hub",
    },
    "minuta_reunion": {
        "label": "Minutas de reunión",
        "blank_endpoint": "minuta_reunion.en_blanco",
        "filled_endpoint": "minuta_reunion.hub",
    },
    "revision_direccion": {
        "label": "Minutas de revisión por la dirección",
        "blank_endpoint": "revision_direccion.en_blanco",
        "filled_endpoint": "revision_direccion.hub",
    },
    "evaluacion_desempeno": {
        "label": "Evaluaciones de desempeño",
        "blank_endpoint": "evaluacion_desempeno.en_blanco",
        "filled_endpoint": "evaluacion_desempeno.hub",
    },
    "proveedores": {
        "label": "Listado de proveedores",
        "blank_endpoint": "proveedores.en_blanco",
        "filled_endpoint": "proveedores.hub",
    },
    "proveedores_evaluacion": {
        "label": "Evaluaciones de proveedores",
        "blank_endpoint": "proveedores.evaluacion_en_blanco",
        "filled_endpoint": "proveedores.evaluaciones",
    },
    "capacitacion": {
        "label": "Registros de capacitación",
        "blank_endpoint": "capacitacion.en_blanco",
        "filled_endpoint": "capacitacion.hub",
    },
    "desvios": {
        "label": "Reportes de NC, PNC y OM",
        "blank_endpoint": "desvios.en_blanco",
        "filled_endpoint": "desvios.hub",
    },
    "desvios_seguimiento": {
        "label": "Seguimiento de PNC, NC y OM",
        "blank_endpoint": "desvios.seguimiento_en_blanco",
        "filled_endpoint": "desvios.seguimiento",
    },
    "foda": {
        "label": "FODA",
        "blank_endpoint": "foda.en_blanco",
        "filled_endpoint": "foda.hub",
    },
    "matriz_legal": {
        "label": "Matriz legal y otros requisitos",
        "blank_endpoint": "matriz_legal.en_blanco",
        "filled_endpoint": "matriz_legal.hub",
    },
    "matriz_riesgos": {
        "label": "Matriz de riesgos y oportunidades",
        "blank_endpoint": "matriz_riesgos.en_blanco",
        "filled_endpoint": "matriz_riesgos.hub",
    },
    "mapa_procesos": {
        "label": "Mapa de procesos",
        "blank_endpoint": "mapa_procesos.hub",
        "filled_endpoint": "mapa_procesos.hub",
    },
    "epp_constancia": {
        "label": "Entregas EPP (Res. 299/11)",
        "blank_endpoint": "personal.epp_constancia_en_blanco",
        "filled_endpoint": "personal.epp_entregas",
    },
    "planificacion": {
        "label": "Planificación",
        "blank_endpoint": "planificacion.nueva",
        "filled_endpoint": "planificacion.tabla",
    },
    "personal": {
        "label": "Personal / RRHH",
        "blank_endpoint": "personal.hub",
        "filled_endpoint": "personal.hub",
    },
    "archivo": {
        "label": "Procedimientos y registros",
        "blank_endpoint": "archivo.hub",
        "filled_endpoint": "archivo.hub",
    },
}

PERMISSION_LABELS: dict[str, str] = {
    "produccion": "Producción (módulo)",
    "entregas": "Entregas (acceso al módulo)",
    "entregas_programar": "Entregas · Programar y editar",
    "entregas_cargar": "Entregas · Cargar camión (operaciones)",
    "entregas_entregar": "Entregas · Marcar entregada",
    "manual": "Manual de uso",
    "salmuera": MODULE_LABELS["salmuera"],
    "bolson_carga": "REALIZAR CONSUMO",
    "bolson_registro": "STOCK",
    "stock_hub": "Stock y consumos (módulo)",
    "stock_ingreso_mp": "Stock · Ingreso de materias primas",
    "stock_ingreso_lab": "Stock · Ingreso de laboratorio",
    "stock_consumos": "Stock · Consumos",
    "stock_existencias": "Stock · Existencias",
    "stock_historial": "Stock · Historial",
    "stock_alertas_config": "Stock · Configurar alertas",
    "reactor": MODULE_LABELS["reactor"],
    "agua": MODULE_LABELS["agua"],
    "graficos": "Gráficos",
    "lab_reactivos": "Reactivos de laboratorio",
    "recepcion": "Recepción",
    "despacho": "Despacho",
    "admin_usuarios": "Administración de usuarios",
    "planificacion": "Planificación y Gantt",
    "mantenimiento": "Mantenimiento (módulo)",
    "mantenimiento_equipos": "Mantenimiento · Equipos y componentes",
    "mantenimiento_correctivos": "Mantenimiento · Correctivos",
    "mantenimiento_preventivos": "Mantenimiento · Preventivos y órdenes",
    "mantenimiento_recursos": "Mantenimiento · Recursos y repuestos",
    "mantenimiento_predictivo": "Mantenimiento · Predictivo",
    "sgi_hub": "SGC – Sistema de Gestión de la Calidad (acceso)",
    "sgi_documentos_edit": "SGC · Crear y editar documentos",
    "archivo_hub": "Procedimientos y registros (acceso)",
    "archivo_edit": "Procedimientos y registros · Crear submódulos y subir archivos",
    "personal": "Personal / RRHH (legajos, EPP, vacaciones)",
}

PERMISSION_TREE: list[dict[str, object]] = [
    {
        "key": "entregas",
        "label": "Entregas",
        "children": [
            {"key": "entregas_programar", "label": "Programar y editar entregas"},
            {"key": "entregas_cargar", "label": "Cargar en camión (operaciones, stock hipoclorito)"},
            {"key": "entregas_entregar", "label": "Marcar como entregada"},
        ],
    },
    {
        "key": "produccion",
        "label": "Producción",
        "children": [
            {"key": "salmuera", "label": MODULE_LABELS["salmuera"]},
            {"key": "reactor", "label": MODULE_LABELS["reactor"]},
            {"key": "agua", "label": MODULE_LABELS["agua"]},
            {"key": "bolson_registro", "label": "Bolson / registro horario"},
            {"key": "bolson_carga", "label": "Bolson / realizar consumo"},
            {"key": "graficos", "label": "Gráficos"},
            {"key": "lab_reactivos", "label": PERMISSION_LABELS["lab_reactivos"]},
        ],
    },
    {
        "key": "stock_hub",
        "label": "Stock y consumos",
        "children": [
            {"key": "stock_ingreso_mp", "label": "Ingreso de materias primas"},
            {"key": "stock_ingreso_lab", "label": "Ingreso de productos de laboratorio"},
            {"key": "stock_consumos", "label": "Consumos"},
            {"key": "stock_existencias", "label": "Existencias"},
            {"key": "stock_historial", "label": "Historial"},
            {"key": "stock_alertas_config", "label": "Alertas / configuración"},
        ],
    },
    {"key": "manual", "label": "Manual de uso", "children": []},
    {"key": "admin_usuarios", "label": "Administración de usuarios", "children": []},
    {"key": "recepcion", "label": "Recepción", "children": []},
    {"key": "despacho", "label": "Despacho", "children": []},
    {"key": "planificacion", "label": "Planificación y Gantt", "children": []},
    {
        "key": "mantenimiento",
        "label": "Mantenimiento",
        "children": [
            {"key": "mantenimiento_equipos", "label": "Equipos y componentes"},
            {"key": "mantenimiento_correctivos", "label": "Correctivos"},
            {"key": "mantenimiento_preventivos", "label": "Preventivos y órdenes"},
            {"key": "mantenimiento_recursos", "label": "Recursos y repuestos"},
            {"key": "mantenimiento_predictivo", "label": "Predictivo"},
        ],
    },
    {
        "key": "sgi_hub",
        "label": "SGC – Sistema de Gestión de la Calidad",
        "children": [
            {"key": "sgi_documentos_edit", "label": "Crear y editar documentos"},
        ],
    },
    {
        "key": "archivo_hub",
        "label": "Procedimientos y registros",
        "children": [
            {"key": "archivo_edit", "label": "Crear submódulos y subir archivos"},
        ],
    },
    {"key": "personal", "label": "Personal / RRHH", "children": []},
]


def _permission_form_keys_ordered() -> tuple[str, ...]:
    """Claves que el formulario admin envía (mismo orden que el árbol en pantalla)."""
    keys: list[str] = []
    for g in PERMISSION_TREE:
        keys.append(str(g["key"]))
        for c in g.get("children") or []:
            keys.append(str(c["key"]))
    return tuple(keys)


PERMISSION_FORM_KEYS: tuple[str, ...] = _permission_form_keys_ordered()

DEFAULT_OPERATORS = ["Operador 1", "Operador 2", "Operador 3"]

VOLTAGE_MIN = 2.0
VOLTAGE_MAX = 4.5
ANALYSIS_INTERVAL_SECONDS = 2 * 60 * 60
# Electrolizadores con formulario y cronómetro propio en pantalla (carga simultánea). Ampliar la tupla para sumar equipos.
SALMUERA_PANEL_ELECTROLIZADORES: tuple[int, ...] = (2, 3)
AGUA_ANALYSIS_INTERVAL_SECONDS = 8 * 60 * 60
FILTRO_LAVADO_INTERVAL_SECONDS = 24 * 60 * 60
SECURITY_DELETE_CODE = "8956"
