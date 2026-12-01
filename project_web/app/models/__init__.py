from app.models.app_document import AppUploadedDocument
from app.models.entrega_catalog import ChoferEntrega, ClienteEntrega, LugarEntrega, ProductoTerminado
from app.models.domain import (
    AguaRegistro,
    BolsonRegistro,
    ColumnaIntercambio,
    ConsumoStock,
    Entrega,
    EntregaEvento,
    FiltroLavadoRegistro,
    Equipo,
    IngresoStock,
    MaintenanceAttachment,
    MaintenanceComponent,
    MaintenanceFailure,
    MaintenanceOrder,
    MaintenanceOrderResource,
    MaintenancePlan,
    MaintenancePrediction,
    MaintenanceResource,
    Operador,
    ProductoCatalogo,
    ProductoColor,
    ReactorRegistro,
    SalmueraAnalisis8hs,
    SalmueraRegistro,
    StockAjuste,
)
from app.models.shift import ShiftHandover, ShiftHandoverWarningAction, ShiftSession
from app.models.lab_reagent import LaboratoryReagent, LaboratoryReagentUsage
from app.models.planificacion import PlanificacionActividad, PlanificacionDependencia, PlanificacionSerie
from app.models.objetivos import Objetivo, ObjetivoCambio, ObjetivoMes, ObjetivoPrograma
from app.models.fichas_proceso import FichaProceso, FichaProcesoCambio
from app.models.perfiles_puesto import PerfilPuesto, PerfilPuestoCambio
from app.models.plan_accion import PlanAccion, PlanAccionCambio
from app.models.solicitud_cambio import SolicitudCambio, SolicitudCambioCambio
from app.models.minuta_reunion import MinutaReunion, MinutaReunionCambio
from app.models.revision_direccion import RevisionDireccion, RevisionDireccionCambio
from app.models.mant_checklist import MantChecklist, MantChecklistRegistro
from app.models.desarrollo import DesarrolloCambio, DesarrolloHistorial, DesarrolloProduccion
from app.models.evaluacion_desempeno import EvaluacionDesempeno, EvaluacionDesempenoCambio
from app.models.proveedores import EvaluacionProveedor, Proveedor, ProveedorCambio
from app.models.capacitacion import Capacitacion, CapacitacionCambio
from app.models.desvios import Desvio, DesvioCambio
from app.models.foda import Foda, FodaCambio
from app.models.matriz_legal import RequisitoLegal, RequisitoLegalCambio
from app.models.matriz_riesgos import MatrizRiesgos, MatrizRiesgosCambio
from app.models.parametro import AppParametro
from app.models.security_audit import SecurityAuditLog
from app.models.deadline_alert_email import DeadlineAlertEmail
from app.models.plant_stop import PlantStopAlertEmail, PlantStopEvent
from app.models.stock_alert import StockAlertEmail, StockCriticalAlertSent
from app.models.birthday_reminder_sent import BirthdayReminderSent
from app.models.deadline_reminder_sent import DeadlineReminderSent
from app.models.user import PermisoPuesto, PermisoRecursoConocido, PermisoUsuario, User
from app.models.whatsapp_aviso import WhatsappAviso
from app.models.vencimiento import SectorVencimiento, Vencimiento, VencimientoAvisoWhatsapp, VencimientoHistorial
from app.models.personal import (
    EmpleadoPersonal,
    PersonalApercibimiento,
    PersonalArt,
    PersonalCurso,
    PersonalEntregaEpp,
    PersonalEppAsignacion,
    PersonalEppMovimiento,
    PersonalSolicitudEpp,
    PersonalEppItem,
    PersonalVacacion,
    PersonalVacacionConfig,
    PersonalVacacionPeriodo,
)
from app.models.internal_chat import (
    InternalChatMessage,
    InternalChatParticipant,
    InternalChatThread,
)
from app.models.archivo import ArchivoCarga, ArchivoSubmodulo
from app.models.sgi import (
    SgiDocumento,
    SgiDocumentoHistorial,
    SgiDocumentoPerfil,
    SgiNotificacion,
    SgiProcedimientoAnexo,
    SgiProcedimientoAprobacion,
    SgiProcedimientoControlCambio,
    SgiProcedimientoRegistro,
    SgiProcedimientoRevision,
    SgiRecordAuditLog,
    SgiRecordDefinition,
    SgiRecordDefinitionVersion,
    SgiRecordEntry,
    SgiRecordFile,
)

__all__ = [
    "AppUploadedDocument",
    "User",
    "WhatsappAviso",
    "PermisoUsuario",
    "PermisoPuesto",
    "PermisoRecursoConocido",
    "Operador",
    "SalmueraRegistro",
    "SalmueraAnalisis8hs",
    "BolsonRegistro",
    "ReactorRegistro",
    "AguaRegistro",
    "FiltroLavadoRegistro",
    "ColumnaIntercambio",
    "ProductoCatalogo",
    "IngresoStock",
    "ConsumoStock",
    "StockAjuste",
    "Equipo",
    "MaintenanceComponent",
    "MaintenanceFailure",
    "MaintenanceAttachment",
    "MaintenancePlan",
    "MaintenanceOrder",
    "MaintenanceResource",
    "MaintenanceOrderResource",
    "MaintenancePrediction",
    "ProductoColor",
    "Entrega",
    "EntregaEvento",
    "ProductoTerminado",
    "ClienteEntrega",
    "LugarEntrega",
    "ChoferEntrega",
    "ShiftSession",
    "ShiftHandover",
    "ShiftHandoverWarningAction",
    "LaboratoryReagent",
    "LaboratoryReagentUsage",
    "PlanificacionActividad",
    "PlanificacionSerie",
    "ObjetivoPrograma",
    "Objetivo",
    "ObjetivoMes",
    "ObjetivoCambio",
    "FichaProceso",
    "FichaProcesoCambio",
    "PerfilPuesto",
    "PerfilPuestoCambio",
    "PlanAccion",
    "PlanAccionCambio",
    "SolicitudCambio",
    "SolicitudCambioCambio",
    "MinutaReunion",
    "MinutaReunionCambio",
    "RevisionDireccion",
    "RevisionDireccionCambio",
    "MantChecklist",
    "MantChecklistRegistro",
    "DesarrolloProduccion",
    "DesarrolloCambio",
    "DesarrolloHistorial",
    "EvaluacionDesempeno",
    "EvaluacionDesempenoCambio",
    "EvaluacionProveedor",
    "Proveedor",
    "ProveedorCambio",
    "Capacitacion",
    "CapacitacionCambio",
    "Desvio",
    "DesvioCambio",
    "Foda",
    "FodaCambio",
    "RequisitoLegal",
    "RequisitoLegalCambio",
    "MatrizRiesgos",
    "MatrizRiesgosCambio",
    "AppParametro",
    "PlanificacionDependencia",
    "SecurityAuditLog",
    "BirthdayReminderSent",
    "DeadlineReminderSent",
    "DeadlineAlertEmail",
    "PlantStopAlertEmail",
    "PlantStopEvent",
    "StockAlertEmail",
    "StockCriticalAlertSent",
    "SectorVencimiento",
    "Vencimiento",
    "VencimientoHistorial",
    "VencimientoAvisoWhatsapp",
    "SgiDocumento",
    "SgiDocumentoHistorial",
    "SgiDocumentoPerfil",
    "SgiProcedimientoRevision",
    "SgiProcedimientoControlCambio",
    "SgiProcedimientoRegistro",
    "SgiProcedimientoAnexo",
    "SgiProcedimientoAprobacion",
    "SgiNotificacion",
    "SgiRecordFile",
    "SgiRecordDefinition",
    "SgiRecordDefinitionVersion",
    "SgiRecordEntry",
    "SgiRecordAuditLog",
    "ArchivoSubmodulo",
    "ArchivoCarga",
    "InternalChatThread",
    "InternalChatParticipant",
    "InternalChatMessage",
    "EmpleadoPersonal",
    "PersonalEppItem",
    "PersonalEntregaEpp",
    "PersonalEppAsignacion",
    "PersonalEppMovimiento",
    "PersonalSolicitudEpp",
    "PersonalCurso",
    "PersonalApercibimiento",
    "PersonalArt",
    "PersonalVacacion",
    "PersonalVacacionConfig",
    "PersonalVacacionPeriodo",
]
