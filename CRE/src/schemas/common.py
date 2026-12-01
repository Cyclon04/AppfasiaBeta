from enum import Enum


class SessionMode(str, Enum):
    REGULAR_LESSON = "REGULAR_LESSON"
    DIAGNOSTIC = "DIAGNOSTIC"


class HardwareType(str, Enum):
    V_M = "V-M"  # Voice / Microphone
    T_S = "T-S"  # Touch / Select
    T_A = "T-A"  # Touch / Arrange (Drag and drop)


class TemplateType(str, Enum):
    EL_NOMBRADOR = "El_Nombrador"
    EL_IDENTIFICADOR = "El_Identificador"
    EL_CONSTRUCTOR = "El_Constructor"
    RESCATE_DEL_AVATAR = "Rescate_del_Avatar"
    CAZADOR_BURBUJAS_FONETICAS = "Cazador_Burbujas_Foneticas"
    MEMORAMA_AUDITIVO = "Memorama_Auditivo"


class MetricType(str, Enum):
    IPF = "IPF"  # Indice de Precision Fonologica
    TRA = "TRA"  # Tasa de Respuesta Auditiva
    ICR = "ICR"  # Indice de Comprension Receptiva
    LME = "LME"  # Longitud Media del Enunciado
    RTL = "RTL"  # Riqueza / Diversidad Lexica
    ICG = "ICG"  # Indice de Correccion Gramatical
    IAC = "IAC"  # Indice de Adecuacion Comunicativa


class TerminationReason(str, Enum):
    COMPLETED_NORMALLY = "COMPLETED_NORMALLY"
    TIMEOUT = "TIMEOUT"
    ABORTED_BY_USER = "ABORTED_BY_USER"
    MAX_DURATION_EXCEEDED = "MAX_DURATION_EXCEEDED"
    DOSAGE_TIMEOUT = "DOSAGE_TIMEOUT"
    CEILING_REACHED = "CEILING_REACHED"
    DIAGNOSTIC_CEILING_REACHED = "DIAGNOSTIC_CEILING_REACHED"
    BASAL_CONFIRMED = "BASAL_CONFIRMED"


class EventStatus(str, Enum):
    VALID_RESPONSE = "VALID_RESPONSE"
    TIMEOUT = "TIMEOUT"
    NULL_ATTEMPT = "NULL_ATTEMPT"
    NOISY_ENVIRONMENT = "NOISY_ENVIRONMENT"


class LevelChange(str, Enum):
    MAINTAIN = "MAINTAIN"
    PROMOTE = "PROMOTE"
    DEMOTE = "DEMOTE"


class IntervalStage(str, Enum):
    STAGE_24H = "24H"
    STAGE_72H = "72H"
    STAGE_7D = "7D"
    STAGE_21D = "21D"


class SRSStatus(str, Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    RESET = "RESET"
