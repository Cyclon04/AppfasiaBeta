from typing import List, Optional
from pydantic import BaseModel, Field
from src.schemas.common import LevelChange


class ComputedMetrics(BaseModel):
    lme: float = Field(..., ge=0.0, description="Longitud Media del Enunciado")
    rtl: float = Field(..., ge=0.0, le=1.0, description="Riqueza / Diversidad Lexica (Type-Token Ratio)")
    icg: float = Field(..., ge=0.0, le=100.0, description="Indice de Correccion Gramatical")
    iac: float = Field(..., ge=0.0, le=100.0, description="Indice de Adecuacion Comunicativa")


class ClinicalEvaluationSummary(BaseModel):
    level_change: LevelChange = Field(default=LevelChange.MAINTAIN)
    assigned_level_effective: int = Field(..., ge=1, le=5)
    consecutive_deficitary_sessions: int = Field(default=0, ge=0)
    lag_tickets_emitted: bool = False
    target_lag_phonemes: List[str] = Field(default_factory=list)


class PrescribedActivityBlueprint(BaseModel):
    template: str = Field(
        default="El_Nombrador",
        description="Plantilla clinica: El_Nombrador, El_Identificador o El_Constructor",
    )
    target_metric: str = Field(
        default="IPF",
        description="Metrica primaria objetivo: IPF, ICR, ICG o IAC",
    )
    target_phoneme: str = Field(
        default="p",
        description="Fonema espanol objetivo (m, p, b, t, k, g, s, l, f, r, rr, pl, tr, ch) o meta-objetivo (sintaxis, pragmatica, categorizacion)",
    )
    is_lag_remediation: bool = Field(
        default=False,
        description="True si esta actividad refuerza un ticket de rezago activo",
    )
    is_milestone_probe: bool = Field(
        default=False,
        description="True si valida un hito reportado por el tutor",
    )
    target_word: Optional[str] = Field(
        default=None,
        description="Palabra del catalogo visual (Mamá, Papá, Vaca, Pelota, Pato, Zapato, Auto, Coche, Gato, Perro, Casa, Sol, Luna, Manzana, Pera, Plátano, Rana, Sapo, Barco, Avión, Tren, Taza, Boca, Fuego, Cubo)",
    )
    distractor_words: List[str] = Field(
        default_factory=list,
        description="Palabras distractoras del catalogo visual (1 a 2 distractores)",
    )
    sentence_words: List[str] = Field(
        default_factory=list,
        description="Palabras ordenadas para construir una oracion en El_Constructor sintactico (3 a 5 palabras)",
    )
    category_pair: List[str] = Field(
        default_factory=list,
        description="Par de categorias semanticas para El_Constructor (ej: ['animales', 'alimentos'])",
    )
    pragmatic_question: Optional[str] = Field(
        default=None,
        description="Pregunta inferencial o de lenguaje figurado para El_Identificador pragmatico (IAC)",
    )
    pragmatic_correct_answer: Optional[str] = Field(
        default=None,
        description="Respuesta correcta a la pregunta pragmatica",
    )
    pragmatic_distractors: List[str] = Field(
        default_factory=list,
        description="2 respuestas distractoras plausibles pero incorrectas para la pregunta pragmatica",
    )
    custom_prompt_text: Optional[str] = Field(
        default=None,
        description="Instruccion hablada personalizada para presentar el ejercicio al nino",
    )
    custom_scaffolding_hint: Optional[str] = Field(
        default=None,
        description="Pista fonologica o semantica hablada si el nino tarda mas de 5 segundos",
    )


class NextSessionPlanSchema(BaseModel):
    clinical_focus_summary: str = Field(
        default="",
        description="Justificacion terapeutica breve de los ejercicios elegidos para la siguiente sesion",
    )
    narrative_theme: Optional[str] = Field(
        default=None,
        description="Tema narrativo personalizado para la siguiente mision",
    )
    narrative_intro_tts: Optional[str] = Field(
        default=None,
        description="Saludo inicial hablado por el avatar al iniciar la siguiente sesion",
    )
    narrative_outro_tts: Optional[str] = Field(
        default=None,
        description="Despedida motivadora hablada por el avatar al concluir la siguiente sesion",
    )
    prescribed_activities: List[PrescribedActivityBlueprint] = Field(
        default_factory=list,
        description="Lista de 4 a 5 ejercicios clinicos disenados por el terapeuta virtual para la siguiente sesion",
    )


class ClinicalEvaluationOutputSchema(BaseModel):
    clinical_reasoning_cot: Optional[str] = Field(
        default=None,
        description=(
            "Cadena de pensamiento clinico estructurada (Chain-of-Thought) previa a la resolucion: "
            "cruce receptivo-expresivo, inercia clinica/inmunidad exogena, lag tickets y sintesis RAG"
        ),
    )
    session_id: str
    patient_id: str
    computed_metrics: ComputedMetrics
    clinical_evaluation: ClinicalEvaluationSummary
    parent_report_markdown: str
    rag_summary_text: str
    next_session_plan: Optional[NextSessionPlanSchema] = Field(
        default=None,
        description="Plan terapeutico de ejercicios y lecciones definido por el CRE para la siguiente sesion del paciente",
    )
