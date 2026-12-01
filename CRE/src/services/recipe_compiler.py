from datetime import datetime, timezone
import hashlib
import logging
import re
from typing import Any, Dict, List, Optional, Set
import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.atom import ResourceAtom
from src.models.clinical_evaluation import ClinicalEvaluationRecord
from src.models.session_recipe import SessionRecipeRecord
from src.models.telemetry_log import TelemetryLogRecord
from src.repositories.clinical_memory_repository import ClinicalMemoryRepository
from src.repositories.dictionary_repository import DictionaryRepository, MINIGAME_TEMPLATES
from src.repositories.patient_state_repository import PatientStateRepository
from src.repositories.session_recipe_repository import SessionRecipeRepository
from src.repositories.spaced_repetition_repository import SpacedRepetitionRepository
from src.repositories.telemetry_repository import TelemetryRepository
from src.schemas.clinical_evaluation import NextSessionPlanSchema, PrescribedActivityBlueprint
from src.schemas.common import SessionMode
from src.schemas.session_recipe import (
    ActivityItem,
    ContingencyMinigame,
    DiagnosticRules,
    NarrativeConfig,
    SessionRecipeSchema,
)
from src.services.embedding_service import EmbeddingService

logger = logging.getLogger("recipe_compiler")

DEFAULT_DISTRACTOR_POOL = [
    {"text": "Pelota", "image_url": "assets/img/pelota.png"},
    {"text": "Gato", "image_url": "assets/img/gato.png"},
    {"text": "Sol", "image_url": "assets/img/sol.png"},
    {"text": "Zapato", "image_url": "assets/img/zapato.png"},
]

# Master 25-concept visual and phonetic dictionary for dynamic template filling
CLINICAL_CONCEPT_BANK: Dict[str, Dict[str, Any]] = {
    "mama": {
        "word": "Mamá",
        "image_url": "assets/img/mama.png",
        "target_phoneme": "m",
        "expected_phonemes": ["m", "a", "m", "a"],
        "semantic_category": "familia",
        "suggested_level": 1,
        "difficulty": "BAJA",
        "scaffolding_audio_url": "assets/audio/hints/empieza_con_ma.mp3",
    },
    "papa": {
        "word": "Papá",
        "image_url": "assets/img/papa.png",
        "target_phoneme": "p",
        "expected_phonemes": ["p", "a", "p", "a"],
        "semantic_category": "familia",
        "suggested_level": 1,
        "difficulty": "BAJA",
        "scaffolding_audio_url": "assets/audio/hints/empieza_con_pa.mp3",
    },
    "vaca": {
        "word": "Vaca",
        "image_url": "assets/img/vaca.png",
        "target_phoneme": "b",
        "expected_phonemes": ["b", "a", "k", "a"],
        "semantic_category": "animales",
        "suggested_level": 1,
        "difficulty": "BAJA",
        "audio_stimulus_url": "assets/audio/prompts/busca_vaca.mp3",
        "scaffolding_audio_url": "assets/audio/hints/hace_muuu.mp3",
    },
    "pelota": {
        "word": "Pelota",
        "image_url": "assets/img/pelota.png",
        "target_phoneme": "p",
        "expected_phonemes": ["p", "e", "l", "o", "t", "a"],
        "semantic_category": "juguetes",
        "suggested_level": 1,
        "difficulty": "BAJA",
        "audio_stimulus_url": "assets/audio/prompts/busca_pelota.mp3",
        "scaffolding_audio_url": "assets/audio/hints/rebota_pelota.mp3",
    },
    "pato": {
        "word": "Pato",
        "image_url": "assets/img/pato.png",
        "target_phoneme": "p",
        "expected_phonemes": ["p", "a", "t", "o"],
        "semantic_category": "animales",
        "suggested_level": 1,
        "difficulty": "BAJA",
        "scaffolding_audio_url": "assets/audio/hints/dice_cuac.mp3",
    },
    "zapato": {
        "word": "Zapato",
        "image_url": "assets/img/zapato.png",
        "target_phoneme": "s",
        "expected_phonemes": ["s", "a", "p", "a", "t", "o"],
        "semantic_category": "ropa",
        "suggested_level": 2,
        "difficulty": "MEDIA",
    },
    "auto": {
        "word": "Auto",
        "image_url": "assets/img/auto.png",
        "target_phoneme": "t",
        "expected_phonemes": ["a", "u", "t", "o"],
        "semantic_category": "vehiculos",
        "suggested_level": 2,
        "difficulty": "BAJA",
    },
    "coche": {
        "word": "Coche",
        "image_url": "assets/img/coche.png",
        "target_phoneme": "ch",
        "expected_phonemes": ["k", "o", "ch", "e"],
        "semantic_category": "vehiculos",
        "suggested_level": 3,
        "difficulty": "MEDIA",
        "audio_stimulus_url": "assets/audio/prompts/busca_coche.mp3",
    },
    "gato": {
        "word": "Gato",
        "image_url": "assets/img/gato.png",
        "target_phoneme": "g",
        "expected_phonemes": ["g", "a", "t", "o"],
        "semantic_category": "animales",
        "suggested_level": 2,
        "difficulty": "MEDIA",
        "audio_stimulus_url": "assets/audio/prompts/busca_gato.mp3",
        "scaffolding_audio_url": "assets/audio/hints/hace_miau.mp3",
    },
    "perro": {
        "word": "Perro",
        "image_url": "assets/img/perro.png",
        "target_phoneme": "rr",
        "expected_phonemes": ["p", "e", "rr", "o"],
        "semantic_category": "animales",
        "suggested_level": 4,
        "difficulty": "ALTA",
        "audio_stimulus_url": "assets/audio/prompts/busca_perro.mp3",
        "scaffolding_audio_url": "assets/audio/hints/vibra_la_lengua.mp3",
    },
    "casa": {
        "word": "Casa",
        "image_url": "assets/img/casa.png",
        "target_phoneme": "k",
        "expected_phonemes": ["k", "a", "s", "a"],
        "semantic_category": "hogar",
        "suggested_level": 2,
        "difficulty": "MEDIA",
        "audio_stimulus_url": "assets/audio/prompts/busca_casa.mp3",
        "scaffolding_audio_url": "assets/audio/hints/donde_vivimos.mp3",
    },
    "sol": {
        "word": "Sol",
        "image_url": "assets/img/sol.png",
        "target_phoneme": "s",
        "expected_phonemes": ["s", "o", "l"],
        "semantic_category": "naturaleza",
        "suggested_level": 2,
        "difficulty": "BAJA",
        "scaffolding_audio_url": "assets/audio/hints/quema_y_calienta.mp3",
    },
    "luna": {
        "word": "Luna",
        "image_url": "assets/img/luna.png",
        "target_phoneme": "l",
        "expected_phonemes": ["l", "u", "n", "a"],
        "semantic_category": "naturaleza",
        "suggested_level": 3,
        "difficulty": "MEDIA",
        "scaffolding_audio_url": "assets/audio/hints/brilla_de_noche.mp3",
    },
    "manzana": {
        "word": "Manzana",
        "image_url": "assets/img/manzana.png",
        "target_phoneme": "m",
        "expected_phonemes": ["m", "a", "n", "s", "a", "n", "a"],
        "semantic_category": "alimentos",
        "suggested_level": 2,
        "difficulty": "MEDIA",
        "scaffolding_audio_url": "assets/audio/hints/es_una_fruta.mp3",
    },
    "pera": {
        "word": "Pera",
        "image_url": "assets/img/pera.png",
        "target_phoneme": "r",
        "expected_phonemes": ["p", "e", "r", "a"],
        "semantic_category": "alimentos",
        "suggested_level": 4,
        "difficulty": "ALTA",
        "scaffolding_audio_url": "assets/audio/hints/fruta_verde_dulce.mp3",
    },
    "platano": {
        "word": "Plátano",
        "image_url": "assets/img/platano.png",
        "target_phoneme": "pl",
        "expected_phonemes": ["p", "l", "a", "t", "a", "n", "o"],
        "semantic_category": "alimentos",
        "suggested_level": 4,
        "difficulty": "ALTA",
        "scaffolding_audio_url": "assets/audio/hints/fruta_amarilla.mp3",
    },
    "rana": {
        "word": "Rana",
        "image_url": "assets/img/rana.png",
        "target_phoneme": "rr",
        "expected_phonemes": ["rr", "a", "n", "a"],
        "semantic_category": "animales",
        "suggested_level": 4,
        "difficulty": "ALTA",
    },
    "sapo": {
        "word": "Sapo",
        "image_url": "assets/img/sapo.png",
        "target_phoneme": "s",
        "expected_phonemes": ["s", "a", "p", "o"],
        "semantic_category": "animales",
        "suggested_level": 3,
        "difficulty": "MEDIA",
        "scaffolding_audio_url": "assets/audio/hints/empieza_con_sa.mp3",
    },
    "barco": {
        "word": "Barco",
        "image_url": "assets/img/barco.png",
        "target_phoneme": "b",
        "expected_phonemes": ["b", "a", "r", "k", "o"],
        "semantic_category": "vehiculos",
        "suggested_level": 3,
        "difficulty": "MEDIA",
    },
    "avion": {
        "word": "Avión",
        "image_url": "assets/img/avion.png",
        "target_phoneme": "b",
        "expected_phonemes": ["a", "b", "j", "o", "n"],
        "semantic_category": "vehiculos",
        "suggested_level": 3,
        "difficulty": "MEDIA",
    },
    "tren": {
        "word": "Tren",
        "image_url": "assets/img/tren.png",
        "target_phoneme": "tr",
        "expected_phonemes": ["t", "r", "e", "n"],
        "semantic_category": "vehiculos",
        "suggested_level": 4,
        "difficulty": "ALTA",
        "scaffolding_audio_url": "assets/audio/hints/va_por_las_vias.mp3",
    },
    "taza": {
        "word": "Taza",
        "image_url": "assets/img/taza.png",
        "target_phoneme": "t",
        "expected_phonemes": ["t", "a", "s", "a"],
        "semantic_category": "hogar",
        "suggested_level": 2,
        "difficulty": "BAJA",
        "scaffolding_audio_url": "assets/audio/hints/para_tomar_leche.mp3",
    },
    "boca": {
        "word": "Boca",
        "image_url": "assets/img/boca.png",
        "target_phoneme": "b",
        "expected_phonemes": ["b", "o", "k", "a"],
        "semantic_category": "partes_cuerpo",
        "suggested_level": 2,
        "difficulty": "BAJA",
        "scaffolding_audio_url": "assets/audio/hints/para_comer.mp3",
    },
    "fuego": {
        "word": "Fuego",
        "image_url": "assets/img/fuego.png",
        "target_phoneme": "f",
        "expected_phonemes": ["f", "w", "e", "g", "o"],
        "semantic_category": "naturaleza",
        "suggested_level": 3,
        "difficulty": "MEDIA",
        "scaffolding_audio_url": "assets/audio/hints/quema_y_calienta.mp3",
    },
    "cubo": {
        "word": "Cubo",
        "image_url": "assets/img/cubo.png",
        "target_phoneme": "k",
        "expected_phonemes": ["k", "u", "b", "o"],
        "semantic_category": "juguetes",
        "suggested_level": 2,
        "difficulty": "BAJA",
    },
    "dado": {
        "word": "Dado",
        "image_url": "assets/img/dado.png",
        "target_phoneme": "d",
        "expected_phonemes": ["d", "a", "d", "o"],
        "semantic_category": "juguetes",
        "suggested_level": 2,
        "difficulty": "BAJA",
        "scaffolding_audio_url": "assets/audio/hints/tiene_puntos.mp3",
    },
    "globo": {
        "word": "Globo",
        "image_url": "assets/img/globo.png",
        "target_phoneme": "gl",
        "expected_phonemes": ["g", "l", "o", "b", "o"],
        "semantic_category": "juguetes",
        "suggested_level": 4,
        "difficulty": "ALTA",
        "audio_stimulus_url": "assets/audio/prompts/busca_globo.mp3",
        "scaffolding_audio_url": "assets/audio/hints/flota_aire.mp3",
    },
    "oso": {
        "word": "Oso",
        "image_url": "assets/img/oso.png",
        "target_phoneme": "s",
        "expected_phonemes": ["o", "s", "o"],
        "semantic_category": "animales",
        "suggested_level": 2,
        "difficulty": "BAJA",
        "scaffolding_audio_url": "assets/audio/hints/animal_peludo.mp3",
    },
    "elefante": {
        "word": "Elefante",
        "image_url": "assets/img/elefante.png",
        "target_phoneme": "f",
        "expected_phonemes": ["e", "l", "e", "f", "a", "n", "t", "e"],
        "semantic_category": "animales",
        "suggested_level": 5,
        "difficulty": "ALTA",
        "scaffolding_audio_url": "assets/audio/hints/tiene_trompa.mp3",
    },
    "mariposa": {
        "word": "Mariposa",
        "image_url": "assets/img/mariposa.png",
        "target_phoneme": "r",
        "expected_phonemes": ["m", "a", "r", "i", "p", "o", "s", "a"],
        "semantic_category": "animales",
        "suggested_level": 5,
        "difficulty": "ALTA",
        "audio_stimulus_url": "assets/audio/prompts/busca_mariposa.mp3",
        "scaffolding_audio_url": "assets/audio/hints/alas_colores.mp3",
    },
    "agua": {
        "word": "Agua",
        "image_url": "assets/img/agua.png",
        "target_phoneme": "g",
        "expected_phonemes": ["a", "g", "w", "a"],
        "semantic_category": "alimentos",
        "suggested_level": 1,
        "difficulty": "BAJA",
        "audio_stimulus_url": "assets/audio/prompts/busca_agua.mp3",
    },
    "leche": {
        "word": "Leche",
        "image_url": "assets/img/leche.png",
        "target_phoneme": "l",
        "expected_phonemes": ["l", "e", "ch", "e"],
        "semantic_category": "alimentos",
        "suggested_level": 2,
        "difficulty": "BAJA",
        "audio_stimulus_url": "assets/audio/prompts/busca_leche.mp3",
    },
    "jugo": {
        "word": "Jugo",
        "image_url": "assets/img/jugo.png",
        "target_phoneme": "j",
        "expected_phonemes": ["j", "u", "g", "o"],
        "semantic_category": "alimentos",
        "suggested_level": 4,
        "difficulty": "MEDIA",
    },
    "pan": {
        "word": "Pan",
        "image_url": "assets/img/pan.png",
        "target_phoneme": "p",
        "expected_phonemes": ["p", "a", "n"],
        "semantic_category": "alimentos",
        "suggested_level": 1,
        "difficulty": "BAJA",
    },
    "sopa": {
        "word": "Sopa",
        "image_url": "assets/img/sopa.png",
        "target_phoneme": "s",
        "expected_phonemes": ["s", "o", "p", "a"],
        "semantic_category": "alimentos",
        "suggested_level": 2,
        "difficulty": "BAJA",
        "audio_stimulus_url": "assets/audio/prompts/busca_sopa.mp3",
        "scaffolding_audio_url": "assets/audio/hints/comida_caliente.mp3",
    },
    "uva": {
        "word": "Uva",
        "image_url": "assets/img/uva.png",
        "target_phoneme": "b",
        "expected_phonemes": ["u", "b", "a"],
        "semantic_category": "alimentos",
        "suggested_level": 2,
        "difficulty": "MEDIA",
    },
    "fruta": {
        "word": "Fruta",
        "image_url": "assets/img/fruta.png",
        "target_phoneme": "fr",
        "expected_phonemes": ["f", "r", "u", "t", "a"],
        "semantic_category": "alimentos",
        "suggested_level": 4,
        "difficulty": "ALTA",
        "scaffolding_audio_url": "assets/audio/hints/dulce_y_sana.mp3",
    },
    "mesa": {
        "word": "Mesa",
        "image_url": "assets/img/mesa.png",
        "target_phoneme": "m",
        "expected_phonemes": ["m", "e", "s", "a"],
        "semantic_category": "hogar",
        "suggested_level": 1,
        "difficulty": "BAJA",
        "scaffolding_audio_url": "assets/audio/hints/tiene_patas.mp3",
    },
    "silla": {
        "word": "Silla",
        "image_url": "assets/img/silla.png",
        "target_phoneme": "s",
        "expected_phonemes": ["s", "i", "ll", "a"],
        "semantic_category": "hogar",
        "suggested_level": 3,
        "difficulty": "MEDIA",
        "audio_stimulus_url": "assets/audio/prompts/busca_silla.mp3",
        "scaffolding_audio_url": "assets/audio/hints/para_sentarse.mp3",
    },
    "cama": {
        "word": "Cama",
        "image_url": "assets/img/cama.png",
        "target_phoneme": "k",
        "expected_phonemes": ["k", "a", "m", "a"],
        "semantic_category": "hogar",
        "suggested_level": 3,
        "difficulty": "MEDIA",
        "scaffolding_audio_url": "assets/audio/hints/para_dormir.mp3",
    },
    "plato": {
        "word": "Plato",
        "image_url": "assets/img/plato.png",
        "target_phoneme": "pl",
        "expected_phonemes": ["p", "l", "a", "t", "o"],
        "semantic_category": "hogar",
        "suggested_level": 4,
        "difficulty": "ALTA",
        "scaffolding_audio_url": "assets/audio/hints/para_servir.mp3",
    },
    "vaso": {
        "word": "Vaso",
        "image_url": "assets/img/vaso.png",
        "target_phoneme": "b",
        "expected_phonemes": ["b", "a", "s", "o"],
        "semantic_category": "hogar",
        "suggested_level": 2,
        "difficulty": "BAJA",
    },
    "estufa": {
        "word": "Estufa",
        "image_url": "assets/img/estufa.png",
        "target_phoneme": "f",
        "expected_phonemes": ["e", "s", "t", "u", "f", "a"],
        "semantic_category": "hogar",
        "suggested_level": 5,
        "difficulty": "MEDIA",
    },
    "refrigerador": {
        "word": "Refrigerador",
        "image_url": "assets/img/refrigerador.png",
        "target_phoneme": "fr",
        "expected_phonemes": ["rr", "e", "f", "r", "i", "g", "e", "r", "a", "d", "o", "r"],
        "semantic_category": "hogar",
        "suggested_level": 5,
        "difficulty": "ALTA",
        "scaffolding_audio_url": "assets/audio/hints/mantiene_frio.mp3",
    },
    "reloj": {
        "word": "Reloj",
        "image_url": "assets/img/reloj.png",
        "target_phoneme": "r",
        "expected_phonemes": ["rr", "e", "l", "o", "j"],
        "semantic_category": "hogar",
        "suggested_level": 5,
        "difficulty": "ALTA",
    },
    "carro": {
        "word": "Carro",
        "image_url": "assets/img/carro.png",
        "target_phoneme": "rr",
        "expected_phonemes": ["k", "a", "rr", "o"],
        "semantic_category": "vehiculos",
        "suggested_level": 3,
        "difficulty": "MEDIA",
        "scaffolding_audio_url": "assets/audio/hints/vibra_la_lengua.mp3",
    },
    "bicicleta": {
        "word": "Bicicleta",
        "image_url": "assets/img/bicicleta.png",
        "target_phoneme": "kl",
        "expected_phonemes": ["b", "i", "s", "i", "k", "l", "e", "t", "a"],
        "semantic_category": "vehiculos",
        "suggested_level": 5,
        "difficulty": "ALTA",
        "audio_stimulus_url": "assets/audio/prompts/busca_bicicleta.mp3",
        "scaffolding_audio_url": "assets/audio/hints/dos_ruedas.mp3",
    },
    "flor": {
        "word": "Flor",
        "image_url": "assets/img/flor.png",
        "target_phoneme": "fl",
        "expected_phonemes": ["f", "l", "o", "r"],
        "semantic_category": "naturaleza",
        "suggested_level": 3,
        "difficulty": "MEDIA",
        "audio_stimulus_url": "assets/audio/prompts/busca_flor.mp3",
        "scaffolding_audio_url": "assets/audio/hints/huele_bien.mp3",
    },
    "nube": {
        "word": "Nube",
        "image_url": "assets/img/nube.png",
        "target_phoneme": "n",
        "expected_phonemes": ["n", "u", "b", "e"],
        "semantic_category": "naturaleza",
        "suggested_level": 3,
        "difficulty": "MEDIA",
        "scaffolding_audio_url": "assets/audio/hints/flota_en_cielo.mp3",
    },
    "arbol": {
        "word": "Árbol",
        "image_url": "assets/img/arbol.png",
        "target_phoneme": "r",
        "expected_phonemes": ["a", "r", "b", "o", "l"],
        "semantic_category": "naturaleza",
        "suggested_level": 3,
        "difficulty": "MEDIA",
    },
    "hoja": {
        "word": "Hoja",
        "image_url": "assets/img/hoja.png",
        "target_phoneme": "j",
        "expected_phonemes": ["o", "j", "a"],
        "semantic_category": "naturaleza",
        "suggested_level": 4,
        "difficulty": "MEDIA",
    },
    "lluvia": {
        "word": "Lluvia",
        "image_url": "assets/img/lluvia.png",
        "target_phoneme": "ll",
        "expected_phonemes": ["ll", "u", "b", "j", "a"],
        "semantic_category": "naturaleza",
        "suggested_level": 3,
        "difficulty": "MEDIA",
    },
    "montana": {
        "word": "Montaña",
        "image_url": "assets/img/montana.png",
        "target_phoneme": "t",
        "expected_phonemes": ["m", "o", "n", "t", "a", "n", "a"],
        "semantic_category": "naturaleza",
        "suggested_level": 5,
        "difficulty": "ALTA",
        "scaffolding_audio_url": "assets/audio/hints/muy_alta.mp3",
    },
    "rio": {
        "word": "Río",
        "image_url": "assets/img/rio.png",
        "target_phoneme": "rr",
        "expected_phonemes": ["rr", "i", "o"],
        "semantic_category": "naturaleza",
        "suggested_level": 3,
        "difficulty": "MEDIA",
    },
    "estrella": {
        "word": "Estrella",
        "image_url": "assets/img/estrella.png",
        "target_phoneme": "tr",
        "expected_phonemes": ["e", "s", "t", "r", "e", "ll", "a"],
        "semantic_category": "naturaleza",
        "suggested_level": 4,
        "difficulty": "ALTA",
        "scaffolding_audio_url": "assets/audio/hints/brilla_cielo.mp3",
    },
    "mano": {
        "word": "Mano",
        "image_url": "assets/img/mano.png",
        "target_phoneme": "m",
        "expected_phonemes": ["m", "a", "n", "o"],
        "semantic_category": "partes_cuerpo",
        "suggested_level": 1,
        "difficulty": "BAJA",
        "scaffolding_audio_url": "assets/audio/hints/cinco_dedos.mp3",
    },
    "brazo": {
        "word": "Brazo",
        "image_url": "assets/img/brazo.png",
        "target_phoneme": "br",
        "expected_phonemes": ["b", "r", "a", "s", "o"],
        "semantic_category": "partes_cuerpo",
        "suggested_level": 4,
        "difficulty": "ALTA",
        "scaffolding_audio_url": "assets/audio/hints/parte_cuerpo.mp3",
    },
    "pie": {
        "word": "Pie",
        "image_url": "assets/img/pie.png",
        "target_phoneme": "p",
        "expected_phonemes": ["p", "j", "e"],
        "semantic_category": "partes_cuerpo",
        "suggested_level": 1,
        "difficulty": "BAJA",
    },
    "gorra": {
        "word": "Gorra",
        "image_url": "assets/img/gorra.png",
        "target_phoneme": "rr",
        "expected_phonemes": ["g", "o", "rr", "a"],
        "semantic_category": "ropa",
        "suggested_level": 3,
        "difficulty": "MEDIA",
        "audio_stimulus_url": "assets/audio/prompts/busca_gorra.mp3",
        "scaffolding_audio_url": "assets/audio/hints/en_la_cabeza.mp3",
    },
    "camisa": {
        "word": "Camisa",
        "image_url": "assets/img/camisa.png",
        "target_phoneme": "s",
        "expected_phonemes": ["k", "a", "m", "i", "s", "a"],
        "semantic_category": "ropa",
        "suggested_level": 3,
        "difficulty": "MEDIA",
    },
    "abrigo": {
        "word": "Abrigo",
        "image_url": "assets/img/abrigo.png",
        "target_phoneme": "br",
        "expected_phonemes": ["a", "b", "r", "i", "g", "o"],
        "semantic_category": "ropa",
        "suggested_level": 4,
        "difficulty": "ALTA",
    },
    "granja": {
        "word": "Granja",
        "image_url": "assets/img/granja.png",
        "target_phoneme": "gr",
        "expected_phonemes": ["g", "r", "a", "n", "j", "a"],
        "semantic_category": "lugares",
        "suggested_level": 4,
        "difficulty": "ALTA",
        "audio_stimulus_url": "assets/audio/prompts/busca_granja.mp3",
        "scaffolding_audio_url": "assets/audio/hints/viven_animales.mp3",
    },
    "escuela": {
        "word": "Escuela",
        "image_url": "assets/img/escuela.png",
        "target_phoneme": "k",
        "expected_phonemes": ["e", "s", "k", "w", "e", "l", "a"],
        "semantic_category": "lugares",
        "suggested_level": 5,
        "difficulty": "MEDIA",
    },
    "parque": {
        "word": "Parque",
        "image_url": "assets/img/parque.png",
        "target_phoneme": "p",
        "expected_phonemes": ["p", "a", "r", "k", "e"],
        "semantic_category": "lugares",
        "suggested_level": 5,
        "difficulty": "MEDIA",
    },
    "biblioteca": {
        "word": "Biblioteca",
        "image_url": "assets/img/biblioteca.png",
        "target_phoneme": "bl",
        "expected_phonemes": ["b", "i", "b", "l", "i", "o", "t", "e", "k", "a"],
        "semantic_category": "lugares",
        "suggested_level": 5,
        "difficulty": "ALTA",
        "audio_stimulus_url": "assets/audio/prompts/busca_biblioteca.mp3",
        "scaffolding_audio_url": "assets/audio/hints/muchos_libros.mp3",
    },
    "libro": {
        "word": "Libro",
        "image_url": "assets/img/libro.png",
        "target_phoneme": "br",
        "expected_phonemes": ["l", "i", "b", "r", "o"],
        "semantic_category": "escuela",
        "suggested_level": 4,
        "difficulty": "ALTA",
    },
    "instrumento": {
        "word": "Instrumento",
        "image_url": "assets/img/instrumento.png",
        "target_phoneme": "tr",
        "expected_phonemes": ["i", "n", "s", "t", "r", "u", "m", "e", "n", "t", "o"],
        "semantic_category": "musica",
        "suggested_level": 5,
        "difficulty": "ALTA",
        "scaffolding_audio_url": "assets/audio/hints/hace_musica.mp3",
    },
}

CATEGORY_DISPLAY_LABELS: Dict[str, str] = {
    "animales": "Animales",
    "alimentos": "Alimentos",
    "vehiculos": "Transporte",
    "transporte": "Transporte",
    "juguetes": "Juguetes",
    "hogar": "Hogar",
    "naturaleza": "Naturaleza",
    "familia": "Familia",
    "partes_cuerpo": "Cuerpo",
    "cuerpo": "Cuerpo",
    "ropa": "Ropa",
    "lugares": "Lugares",
    "escuela": "Escuela",
    "musica": "Música",
}

MILESTONE_KEYWORD_PHONEME_MAP = {
    "perro": "rr",
    "carro": "rr",
    "vibrante": "rr",
    "fonema rr": "rr",
    "rr": "rr",
    "pera": "r",
    "fonema r": "r",
    "platano": "pl",
    "tren": "tr",
    "sinfon": "tr",
    "granja": "gr",
    "gran": "gr",
    "frase": "sintaxis",
    "oracion": "sintaxis",
    "verbo": "sintaxis",
    "palabra": "sintaxis",
    "silaba": "sintaxis",
    "sapo": "s",
    "sopa": "s",
    "fonema s": "s",
    "luna": "l",
    "fonema l": "l",
    "fuego": "f",
    "fonema f": "f",
    "casa": "k",
    "fonema k": "k",
    "mama": "m",
    "fonema m": "m",
    "papa": "p",
    "fonema p": "p",
}


def _normalize_concept_key(word: str) -> str:
    return (
        word.strip()
        .lower()
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
        .replace("ñ", "n")
    )


def _get_coherent_distractors(
    target_word: str,
    display_img: str,
    count: int = 2,
    preferred_words: Optional[List[str]] = None,
) -> List[Dict[str, str]]:
    """Select distractors from the same semantic category before falling back to generic pool."""
    target_norm = _normalize_concept_key(target_word)
    target_concept = CLINICAL_CONCEPT_BANK.get(target_norm)
    target_cat = target_concept["semantic_category"] if target_concept else None

    chosen: List[Dict[str, str]] = []
    seen_texts = {target_word.lower()}
    seen_imgs = {display_img}

    def _try_add(word: str, img: str) -> None:
        if len(chosen) >= count:
            return
        w_low = word.strip().lower()
        if not w_low or w_low in seen_texts or img in seen_imgs:
            return
        seen_texts.add(w_low)
        seen_imgs.add(img)
        chosen.append({"text": word, "image_url": img})

    # 1. Preferred words from LLM blueprint (if they belong to the same category or if category unknown)
    if preferred_words:
        for pw in preferred_words:
            pw_concept = CLINICAL_CONCEPT_BANK.get(_normalize_concept_key(pw))
            if pw_concept and (not target_cat or pw_concept["semantic_category"] == target_cat):
                _try_add(pw_concept["word"], pw_concept["image_url"])

    # 2. Same semantic category concepts from CLINICAL_CONCEPT_BANK
    if target_cat and len(chosen) < count:
        for concept in CLINICAL_CONCEPT_BANK.values():
            if concept["semantic_category"] == target_cat:
                _try_add(concept["word"], concept["image_url"])

    # 3. Remaining preferred words (if category didn't have enough)
    if preferred_words and len(chosen) < count:
        for pw in preferred_words:
            pw_concept = CLINICAL_CONCEPT_BANK.get(_normalize_concept_key(pw))
            if pw_concept:
                _try_add(pw_concept["word"], pw_concept["image_url"])

    # 4. Generic distractor pool fallback
    for cand in DEFAULT_DISTRACTOR_POOL:
        _try_add(cand["text"], cand["image_url"])

    return chosen


def ensure_vm_fallback_options(config: Dict[str, Any], hardware: str) -> Dict[str, Any]:
    """
    Guarantees every V-M (El_Nombrador) activity carries fallback_ts_options
    so IRE MODALITY_FALLBACK_TS can degrade gracefully to tactile selection,
    and normalizes El_Constructor semantic category keys for frontend compatibility.
    """
    enriched = dict(config or {})

    # Normalize El_Constructor semantic categorization keys (name/label and target_category_id/correct_category_id)
    if isinstance(enriched.get("categories"), list):
        norm_cats = []
        for cat in enriched["categories"]:
            if isinstance(cat, dict):
                c_copy = dict(cat)
                label_val = c_copy.get("name") or c_copy.get("label") or c_copy.get("category_id", "Categoria")
                c_copy["name"] = label_val
                c_copy["label"] = label_val
                norm_cats.append(c_copy)
        enriched["categories"] = norm_cats

    if isinstance(enriched.get("categorizable_items"), list):
        norm_items = []
        for itm in enriched["categorizable_items"]:
            if isinstance(itm, dict):
                i_copy = dict(itm)
                target_cat = i_copy.get("target_category_id") or i_copy.get("correct_category_id") or ""
                i_copy["target_category_id"] = target_cat
                i_copy["correct_category_id"] = target_cat
                norm_items.append(i_copy)
        enriched["categorizable_items"] = norm_items

    if hardware != "V-M":
        return enriched

    existing = enriched.get("fallback_ts_options")
    if isinstance(existing, list) and len(existing) >= 2:
        return enriched

    target_word = str(enriched.get("target_word") or "Objetivo").strip()
    display_img = enriched.get("display_image_url") or "assets/img/casa.png"

    options: List[Dict[str, Any]] = [
        {
            "option_id": "FB_1",
            "image_url": display_img,
            "text": target_word,
            "is_correct": True,
        }
    ]

    for cand in _get_coherent_distractors(target_word, display_img, count=2):
        options.append(
            {
                "option_id": f"FB_{len(options) + 1}",
                "image_url": cand["image_url"],
                "text": cand["text"],
                "is_correct": False,
            }
        )

    enriched["fallback_ts_options"] = options
    return enriched


class SessionRecipeCompiler:
    # Dosage durations according to AAP (Section 2.1)
    DOSAGE_DURATIONS = {
        1: 720,   # Level 1: 10-12 min
        2: 720,   # Level 2: 10-12 min
        3: 1080,  # Level 3: 15-20 min
        4: 1500,  # Level 4: 25-30 min
        5: 1500,  # Level 5: 25-30 min
    }

    THEMES_BY_LEVEL = {
        1: {
            "theme": "Descubriendo_Mi_Mundo",
            "intro": "Hola{name}. Hoy descubriremos sonidos divertidos juntos.",
            "outro": "Lo hiciste maravilloso{name}. Ahora es tiempo de descansar.",
        },
        2: {
            "theme": "Exploradores_Granja",
            "intro": "Hola{name}. Hoy ayudaremos a los animalitos de la granja a encontrar su comida.",
            "outro": "Gran trabajo en la granja hoy{name}. Hiciste un gran esfuerzo.",
        },
        3: {
            "theme": "Aventura_Espacial",
            "intro": "Preparate para despegar{name}. Viajaremos entre estrellas y planetas magicos.",
            "outro": "Mision espacial completada con exito{name}. Buen viaje de regreso.",
        },
        4: {
            "theme": "Detectives_Palabras",
            "intro": "Bienvenido al club de detectives{name}. Tenemos un enigma linguistico por resolver.",
            "outro": "Excelente deduccion{name}. Resolviste todas las pistas.",
        },
        5: {
            "theme": "Mision_Filosofica",
            "intro": "Hola explorador mental{name}. Hoy desafiaremos nuestra imaginacion con grandes preguntas.",
            "outro": "Reflexion fantastica{name}. Has demostrado un gran pensamiento critico hoy.",
        },
    }

    LEVEL_PREFERRED_CATEGORIES = {
        1: {"familia", "animales", "juguetes", "hogar", "cuerpo", "partes_cuerpo"},
        2: {"animales", "alimentos", "naturaleza"},
        3: {"naturaleza", "transporte", "vehiculos", "animales"},
        4: {"alimentos", "lugares", "transporte", "vehiculos"},
        5: {"lugares", "naturaleza", "animales", "hogar"},
    }

    THEMES_BY_CATEGORY = {
        "animales": {
            "theme": "Exploradores_Animales",
            "intro": "Hola{name}. Hoy visitaremos a los animalitos y jugaremos con sus sonidos.",
            "outro": "Gran trabajo con los animales hoy{name}. Hiciste un esfuerzo maravilloso.",
        },
        "alimentos": {
            "theme": "Cocina_Divertida",
            "intro": "Hola{name}. Hoy prepararemos deliciosas palabras en la cocina.",
            "outro": "Excelente trabajo en la cocina hoy{name}. Lo hiciste increíble.",
        },
        "transporte": {
            "theme": "Viaje_Sobre_Ruedas",
            "intro": "Hola{name}. Hoy viajaremos por tierra, mar y aire descubriendo palabras.",
            "outro": "Fantástico viaje hoy{name}. Llegamos muy lejos juntos.",
        },
        "vehiculos": {
            "theme": "Viaje_Sobre_Ruedas",
            "intro": "Hola{name}. Hoy viajaremos por tierra, mar y aire descubriendo palabras.",
            "outro": "Fantástico viaje hoy{name}. Llegamos muy lejos juntos.",
        },
        "naturaleza": {
            "theme": "Aventura_Naturaleza",
            "intro": "Hola{name}. Hoy exploraremos el cielo, los árboles y la naturaleza juntos.",
            "outro": "Maravillosa exploración hoy{name}. Disfrutamos mucho la naturaleza.",
        },
        "hogar": {
            "theme": "Tesoros_Del_Hogar",
            "intro": "Hola{name}. Hoy jugaremos con los objetos favoritos de nuestra casa.",
            "outro": "Excelente trabajo en casa hoy{name}. Cada palabra sonó muy clara.",
        },
        "familia": {
            "theme": "Momentos_En_Familia",
            "intro": "Hola{name}. Hoy practicaremos palabras llenas de cariño en familia.",
            "outro": "Hermoso trabajo hoy{name}. Seguimos creciendo juntos.",
        },
        "juguetes": {
            "theme": "Taller_De_Juguetes",
            "intro": "Hola{name}. Hoy nos divertiremos jugando y nombrando nuestros juguetes.",
            "outro": "Qué gran aventura de juegos hoy{name}. Lo hiciste genial.",
        },
        "ropa": {
            "theme": "Armario_De_Colores",
            "intro": "Hola{name}. Hoy elegiremos prendas divertidas para vestirnos y hablar.",
            "outro": "Fantástico trabajo hoy{name}. Elegiste cada palabra muy bien.",
        },
        "cuerpo": {
            "theme": "Conociendo_Mi_Cuerpo",
            "intro": "Hola{name}. Hoy descubriremos palabras sobre nuestro propio cuerpo.",
            "outro": "Muy bien hecho hoy{name}. Aprendiste y practicaste con alegría.",
        },
        "partes_cuerpo": {
            "theme": "Conociendo_Mi_Cuerpo",
            "intro": "Hola{name}. Hoy descubriremos palabras sobre nuestro propio cuerpo.",
            "outro": "Muy bien hecho hoy{name}. Aprendiste y practicaste con alegría.",
        },
        "lugares": {
            "theme": "Paseo_Por_La_Ciudad",
            "intro": "Hola{name}. Hoy recorreremos lugares increíbles llenos de historias.",
            "outro": "Excelente recorrido hoy{name}. Nos vemos en la próxima aventura.",
        },
    }

    def __init__(self, session: AsyncSession):
        self.session = session
        self.dict_repo = DictionaryRepository(session)
        self.patient_repo = PatientStateRepository(session)
        self.srs_repo = SpacedRepetitionRepository(session)
        self.recipe_repo = SessionRecipeRepository(session)
        self.memory_repo = ClinicalMemoryRepository(session)
        self.telemetry_repo = TelemetryRepository(session)
        self._persisted_atom_ids: Set[str] = set()

    @staticmethod
    def _is_valid_regular_atom(atom: Optional[ResourceAtom]) -> bool:
        if not isinstance(atom, ResourceAtom):
            return False
        if atom.template in MINIGAME_TEMPLATES:
            return False
        if str(atom.atom_id or "").startswith("ATOM_MINI"):
            return False
        return True

    @staticmethod
    def _infer_phoneme_from_text(text: str) -> Optional[str]:
        lowered = (
            text.lower()
            .replace("á", "a")
            .replace("é", "e")
            .replace("í", "i")
            .replace("ó", "o")
            .replace("ú", "u")
        )
        explicit = re.findall(r"/([a-z]{1,2})/", lowered)
        if explicit:
            return explicit[0]
        for kw, ph in MILESTONE_KEYWORD_PHONEME_MAP.items():
            if kw in lowered:
                return ph
        return None

    @staticmethod
    def _resolve_concept(word_or_key: Optional[str], fallback_phoneme: str = "p") -> Dict[str, Any]:
        if word_or_key:
            clean_key = _normalize_concept_key(word_or_key)
            if clean_key in CLINICAL_CONCEPT_BANK:
                return CLINICAL_CONCEPT_BANK[clean_key]
        for concept in CLINICAL_CONCEPT_BANK.values():
            if concept["target_phoneme"] == fallback_phoneme:
                return concept
        return CLINICAL_CONCEPT_BANK["casa"]

    async def _compile_blueprint_to_atom(
        self,
        blueprint: PrescribedActivityBlueprint,
        level: int,
    ) -> ResourceAtom:
        """
        Instantiates a dynamic ResourceAtom from an LLM-prescribed blueprint
        using the 3 clinical templates (El_Nombrador, El_Identificador, El_Constructor)
        and the 67-concept visual/audio catalog, registering it in resources_dictionary.
        """
        template = blueprint.template if blueprint.template in (
            "El_Nombrador",
            "El_Identificador",
            "El_Constructor",
        ) else "El_Nombrador"
        phoneme = (blueprint.target_phoneme or "p").strip().lower()

        if template == "El_Nombrador":
            hardware = "V-M"
            metric = "IPF"
            concept = self._resolve_concept(blueprint.target_word, fallback_phoneme=phoneme)
            target_word = concept["word"]
            display_img = concept["image_url"]
            phoneme = concept["target_phoneme"]

            distractors: List[Dict[str, Any]] = [
                {
                    "option_id": "FB_1",
                    "image_url": display_img,
                    "text": target_word,
                    "is_correct": True,
                }
            ]
            for d_cand in _get_coherent_distractors(
                target_word=target_word,
                display_img=display_img,
                count=2,
                preferred_words=blueprint.distractor_words,
            ):
                distractors.append(
                    {
                        "option_id": f"FB_{len(distractors) + 1}",
                        "image_url": d_cand["image_url"],
                        "text": d_cand["text"],
                        "is_correct": False,
                    }
                )

            config: Dict[str, Any] = {
                "timeout_sec": 8.0 if level <= 2 else 6.0,
                "display_image_url": display_img,
                "target_word": target_word,
                "expected_phonemes": concept["expected_phonemes"],
                "target_phoneme": phoneme,
                "min_ipf_threshold": 75.0 if level <= 1 else (80.0 if level == 2 else 85.0),
                "fallback_ts_options": distractors,
            }
            if concept.get("scaffolding_audio_url"):
                config["scaffolding_audio_url"] = concept["scaffolding_audio_url"]
            if blueprint.custom_scaffolding_hint:
                config["scaffolding_text"] = blueprint.custom_scaffolding_hint
            if blueprint.custom_prompt_text:
                config["prompt_text"] = blueprint.custom_prompt_text

            sig = f"NOMB:{level}:{target_word}:{phoneme}"
            sem_cat = concept["semantic_category"]
            diff = concept["difficulty"]

        elif template == "El_Identificador":
            hardware = "T-S"
            if blueprint.target_metric == "IAC" or blueprint.pragmatic_question:
                metric = "IAC"
                phoneme = "pragmatica"
                question = blueprint.pragmatic_question or "Que significa la expresion: estar en las nubes?"
                correct_ans = blueprint.pragmatic_correct_answer or "Estar distraido pensando en otra cosa"
                dist_ans = blueprint.pragmatic_distractors or [
                    "Volar en un avion alto",
                    "Tener frio en la lluvia",
                ]
                options = [{"option_id": "OPT_1", "text": correct_ans, "is_correct": True}]
                for idx_d, d_txt in enumerate(dist_ans[:2], 2):
                    options.append({"option_id": f"OPT_{idx_d}", "text": d_txt, "is_correct": False})
                config = {
                    "timeout_sec": 10.0,
                    "prompt_text": question,
                    "options": options,
                }
                if blueprint.custom_scaffolding_hint:
                    config["scaffolding_text"] = blueprint.custom_scaffolding_hint
                sig = f"IDENT_IAC:{level}:{question[:32]}"
                sem_cat = "inferencias"
                diff = "ALTA"
            else:
                metric = "ICR"
                concept = self._resolve_concept(blueprint.target_word, fallback_phoneme=phoneme)
                target_word = concept["word"]
                phoneme = concept["target_phoneme"]
                options = [
                    {
                        "option_id": "OPT_1",
                        "image_url": concept["image_url"],
                        "text": target_word,
                        "is_correct": True,
                    }
                ]
                needed_distractors = 1 if level == 1 else 2
                for d_cand in _get_coherent_distractors(
                    target_word=target_word,
                    display_img=concept["image_url"],
                    count=needed_distractors,
                    preferred_words=blueprint.distractor_words,
                ):
                    options.append(
                        {
                            "option_id": f"OPT_{len(options) + 1}",
                            "image_url": d_cand["image_url"],
                            "text": d_cand["text"],
                            "is_correct": False,
                        }
                    )

                config = {
                    "timeout_sec": 6.0,
                    "target_word": target_word,
                    "prompt_text": blueprint.custom_prompt_text or f"Busca: {target_word}",
                    "options": options,
                }
                if concept.get("audio_stimulus_url") and not blueprint.custom_prompt_text:
                    config["audio_stimulus_url"] = concept["audio_stimulus_url"]
                if concept.get("scaffolding_audio_url") and not blueprint.custom_scaffolding_hint:
                    config["scaffolding_audio_url"] = concept["scaffolding_audio_url"]
                if blueprint.custom_scaffolding_hint:
                    config["scaffolding_text"] = blueprint.custom_scaffolding_hint
                sig = f"IDENT_ICR:{level}:{target_word}:{','.join(o['text'] for o in options)}"
                sem_cat = concept["semantic_category"]
                diff = concept["difficulty"]

        else:  # El_Constructor
            hardware = "T-A"
            if blueprint.sentence_words and len(blueprint.sentence_words) >= 2:
                metric = "ICG"
                phoneme = "sintaxis"
                words = [str(w).strip() for w in blueprint.sentence_words if str(w).strip()][:6]
                blocks = [
                    {"block_id": f"BLK_{idx}", "text": w, "correct_position": idx}
                    for idx, w in enumerate(words, 1)
                ]
                sentence_str = " ".join(words)
                config = {
                    "timeout_sec": 14.0 if level <= 3 else 18.0,
                    "prompt_text": blueprint.custom_prompt_text or f"Ordena la oracion: {sentence_str}",
                    "draggable_blocks": blocks,
                }
                if blueprint.custom_scaffolding_hint:
                    config["scaffolding_text"] = blueprint.custom_scaffolding_hint
                sig = f"CONST_SYN:{level}:{sentence_str.lower()}"
                sem_cat = "sintaxis"
                diff = "MEDIA" if level <= 3 else "ALTA"
            else:
                metric = "ICR"
                phoneme = "categorizacion"
                raw_cats = [str(c).strip().lower() for c in (blueprint.category_pair or []) if str(c).strip()]
                valid_cats = [c for c in raw_cats if c in CATEGORY_DISPLAY_LABELS]
                if len(valid_cats) < 2:
                    valid_cats = ["animales", "alimentos"]
                cat_a, cat_b = valid_cats[0], valid_cats[1]
                cat_id_a = f"CAT_{cat_a.upper()}"
                cat_id_b = f"CAT_{cat_b.upper()}"

                categories = [
                    {
                        "category_id": cat_id_a,
                        "name": CATEGORY_DISPLAY_LABELS[cat_a],
                        "label": CATEGORY_DISPLAY_LABELS[cat_a],
                    },
                    {
                        "category_id": cat_id_b,
                        "name": CATEGORY_DISPLAY_LABELS[cat_b],
                        "label": CATEGORY_DISPLAY_LABELS[cat_b],
                    },
                ]
                items_a = [c for c in CLINICAL_CONCEPT_BANK.values() if c["semantic_category"] == cat_a][:2]
                items_b = [c for c in CLINICAL_CONCEPT_BANK.values() if c["semantic_category"] == cat_b][:2]
                cat_items: List[Dict[str, Any]] = []
                for entry in items_a:
                    cat_items.append(
                        {
                            "item_id": f"ITM_{len(cat_items) + 1}",
                            "text": entry["word"],
                            "image_url": entry["image_url"],
                            "target_category_id": cat_id_a,
                            "correct_category_id": cat_id_a,
                        }
                    )
                for entry in items_b:
                    cat_items.append(
                        {
                            "item_id": f"ITM_{len(cat_items) + 1}",
                            "text": entry["word"],
                            "image_url": entry["image_url"],
                            "target_category_id": cat_id_b,
                            "correct_category_id": cat_id_b,
                        }
                    )
                config = {
                    "timeout_sec": 14.0,
                    "prompt_text": blueprint.custom_prompt_text
                    or f"Clasifica en {CATEGORY_DISPLAY_LABELS[cat_a]} y {CATEGORY_DISPLAY_LABELS[cat_b]}",
                    "categories": categories,
                    "categorizable_items": cat_items,
                }
                sig = f"CONST_CAT:{level}:{cat_a}:{cat_b}"
                sem_cat = "categorias"
                diff = "BAJA" if level == 1 else "MEDIA"

        digest = hashlib.sha256(sig.encode("utf-8")).hexdigest()[:6].upper()
        atom_id = f"ATOM_LLM_L{level}_{digest}"

        atom = ResourceAtom(
            atom_id=atom_id,
            target_phoneme=phoneme,
            suggested_level=level,
            semantic_category=sem_cat,
            articulation_difficulty=diff,
            template=template,
            hardware=hardware,
            target_metric=metric,
            config=ensure_vm_fallback_options(config, hardware),
        )

        # Persist dynamic atom in resources_dictionary if running against a real DB session
        if atom_id not in self._persisted_atom_ids:
            self._persisted_atom_ids.add(atom_id)
            try:
                existing = await self.dict_repo.get_by_id(atom_id)
                if not isinstance(existing, ResourceAtom):
                    if isinstance(self.session, AsyncSession):
                        async with self.session.begin_nested():
                            self.session.add(atom)
                            await self.session.flush()
                    else:
                        self.session.add(atom)
                        await self.session.flush()
            except Exception as persist_err:
                logger.debug("Skipping dynamic atom DB persist for %s: %s", atom_id, persist_err)

        return atom

    async def _load_recent_patient_plan_and_history(
        self,
        patient_id: str,
        current_level: int,
    ) -> tuple[Optional[NextSessionPlanSchema], Set[str], List[str]]:
        """
        Loads the latest LLM NextSessionPlanSchema from clinical_evaluations (if any)
        and the set of atom_ids / target_words recently seen by the patient to ensure variety.
        """
        recent_atom_ids: Set[str] = set()
        recent_words: List[str] = []
        latest_plan: Optional[NextSessionPlanSchema] = None

        try:
            stmt_eval = (
                select(ClinicalEvaluationRecord)
                .where(ClinicalEvaluationRecord.patient_id == patient_id)
                .order_by(ClinicalEvaluationRecord.created_at.desc())
                .limit(1)
            )
            res_eval = await self.session.execute(stmt_eval)
            eval_rec = res_eval.scalars().first()
            if isinstance(eval_rec, ClinicalEvaluationRecord) and isinstance(eval_rec.evaluation_output, dict):
                raw_plan = eval_rec.evaluation_output.get("next_session_plan")
                if isinstance(raw_plan, dict) and raw_plan.get("prescribed_activities"):
                    latest_plan = NextSessionPlanSchema(**raw_plan)
        except Exception:
            latest_plan = None

        try:
            stmt_rec = (
                select(SessionRecipeRecord)
                .where(
                    SessionRecipeRecord.patient_id == patient_id,
                    SessionRecipeRecord.mode == "REGULAR_LESSON",
                )
                .order_by(SessionRecipeRecord.created_at.desc())
                .limit(5)
            )
            res_rec = await self.session.execute(stmt_rec)
            records = res_rec.scalars().all()
            for r in records or []:
                if isinstance(r, SessionRecipeRecord) and isinstance(r.recipe, dict):
                    for act in r.recipe.get("activities") or []:
                        if isinstance(act, dict):
                            aid = act.get("atom_id")
                            if aid:
                                recent_atom_ids.add(str(aid))
                            tw = (act.get("config") or {}).get("target_word")
                            if tw and str(tw) not in recent_words:
                                recent_words.append(str(tw))
        except Exception:
            pass

        return latest_plan, recent_atom_ids, recent_words

    async def get_or_compile_next_recipe(
        self,
        patient_id: str,
        mode: SessionMode = SessionMode.REGULAR_LESSON,
        reference_time: Optional[datetime] = None,
    ) -> SessionRecipeSchema:
        """
        Returns the pre-compiled REGULAR_LESSON recipe defined by the CRE after the
        previous diagnostic or daily session if it has not been consumed yet and matches
        the patient's current clinical state; otherwise compiles a fresh dynamic recipe.
        """
        if mode != SessionMode.REGULAR_LESSON:
            return await self.compile_recipe(patient_id=patient_id, mode=mode, reference_time=reference_time)

        now = reference_time or datetime.now(timezone.utc)
        try:
            patient_state = await self.patient_repo.get_by_id(patient_id)
            latest_rec = await self.recipe_repo.get_latest_regular_by_patient(patient_id)
            if (
                isinstance(latest_rec, SessionRecipeRecord)
                and isinstance(latest_rec.recipe, dict)
                and patient_state is not None
            ):
                # Check if this pre-compiled session was already played (has telemetry)
                telemetry_rec = await self.telemetry_repo.get_by_session_id(latest_rec.session_id)
                is_unconsumed = not isinstance(telemetry_rec, TelemetryLogRecord)

                recipe_level = int(latest_rec.recipe.get("assigned_level") or 0)
                pending_milestones = list(getattr(patient_state, "pending_milestones", None) or [])
                recipe_activities = [
                    a for a in (latest_rec.recipe.get("activities") or []) if isinstance(a, dict)
                ]
                has_probe_in_recipe = any(bool(a.get("is_milestone_probe")) for a in recipe_activities)
                milestones_satisfied = (not pending_milestones) or has_probe_in_recipe

                # Invalidate pre-compiled recipe if SRS items became due or lag tickets changed
                srs_satisfied = True
                try:
                    due_items = await self.srs_repo.get_due_items(patient_id=patient_id, reference_time=now, limit=10)
                    due_atoms = {it.atom_id for it in (due_items or []) if getattr(it, "atom_id", None)}
                    if due_atoms:
                        recipe_atoms = {a.get("atom_id") for a in recipe_activities if a.get("atom_id")}
                        if not due_atoms.issubset(recipe_atoms):
                            srs_satisfied = False
                except Exception:
                    pass

                lags_satisfied = True
                active_lags = [str(t).strip().lower() for t in (patient_state.active_lag_tickets or []) if str(t).strip()]
                if active_lags:
                    has_lag_in_recipe = any(bool(a.get("is_lag_ticket_remediation")) for a in recipe_activities)
                    if not has_lag_in_recipe:
                        lags_satisfied = False

                if (
                    is_unconsumed
                    and recipe_level == patient_state.current_level
                    and milestones_satisfied
                    and srs_satisfied
                    and lags_satisfied
                ):
                    daily_limit = self.DOSAGE_DURATIONS.get(recipe_level, 720)
                    used_today = 0
                    try:
                        used_today = await self.telemetry_repo.get_daily_accumulated_seconds(
                            patient_id=patient_id, reference_date=now.date()
                        )
                    except Exception:
                        used_today = 0
                    remaining_today = max(0, daily_limit - used_today)
                    effective_max = remaining_today

                    updated_dict = dict(latest_rec.recipe)
                    updated_dict["max_duration_sec"] = effective_max
                    updated_dict["daily_dosage_limit_sec"] = daily_limit
                    updated_dict["daily_dosage_used_sec"] = used_today
                    updated_dict["daily_dosage_remaining_sec"] = remaining_today
                    return SessionRecipeSchema(**updated_dict)
        except Exception as exc:
            logger.debug("Falling back to fresh recipe compilation for %s: %s", patient_id, exc)

        return await self.compile_recipe(patient_id=patient_id, mode=mode, reference_time=now)

    async def compile_recipe(
        self,
        patient_id: str,
        mode: SessionMode = SessionMode.REGULAR_LESSON,
        reference_time: Optional[datetime] = None,
        llm_plan: Optional[NextSessionPlanSchema] = None,
    ) -> SessionRecipeSchema:
        """
        Compiles next daily session recipe matching patient clinical state,
        LLM-prescribed therapeutic blueprints (NextSessionPlanSchema),
        due spaced repetition items, active lag tickets (< current_level),
        parent-reported milestone probes, RAG vector memory, and AAP daily dosage limits.
        """
        now = reference_time or datetime.now(timezone.utc)
        date_str = now.strftime("%Y%m%d")
        rand_suffix = uuid.uuid4().hex[:4].upper()
        session_id = f"SES_{date_str}_{rand_suffix}"

        # 1. Fetch patient state
        patient_state = await self.patient_repo.get_by_id(patient_id)
        if not patient_state:
            default_level = 2 if patient_id in ("PAT_001", "PAT_002") else 1
            patient_state = await self.patient_repo.create_or_init(
                patient_id=patient_id, current_level=default_level
            )
            await self.session.flush()

        level = patient_state.current_level
        daily_limit = self.DOSAGE_DURATIONS.get(level, 720)

        used_today = 0
        try:
            used_today = await self.telemetry_repo.get_daily_accumulated_seconds(
                patient_id=patient_id, reference_date=now.date()
            )
        except Exception:
            used_today = 0

        remaining_today = max(0, daily_limit - used_today)
        effective_max_duration = daily_limit if used_today == 0 else remaining_today

        # Load recent history and latest LLM plan if not explicitly supplied
        stored_plan, recently_seen_atom_ids, _recent_words = await self._load_recent_patient_plan_and_history(
            patient_id=patient_id, current_level=level
        )
        recent_words_lower = {str(w).strip().lower() for w in (_recent_words or []) if w}
        effective_llm_plan = llm_plan or stored_plan

        activities: List[ActivityItem] = []
        seen_atom_ids: Set[str] = set()
        seen_target_words: Set[str] = set()
        covered_lag_phonemes: Set[str] = set()

        def _atom_recency_key(atom: ResourceAtom) -> tuple[int, int]:
            aid = str(getattr(atom, "atom_id", "") or "")
            cfg = getattr(atom, "config", None) or {}
            tw = str(cfg.get("target_word") or "").strip().lower()
            return (
                1 if aid in recently_seen_atom_ids else 0,
                1 if (tw and tw in recent_words_lower) else 0,
            )

        def _append_atom(
            atom: ResourceAtom,
            is_lag: bool = False,
            is_probe: bool = False,
        ) -> bool:
            if not self._is_valid_regular_atom(atom):
                return False
            if atom.atom_id in seen_atom_ids:
                return False
            seen_atom_ids.add(atom.atom_id)
            enriched_cfg = ensure_vm_fallback_options(atom.config, atom.hardware)
            tw = str(enriched_cfg.get("target_word") or "").strip().lower()
            if tw:
                seen_target_words.add(tw)
            activities.append(
                ActivityItem(
                    activity_id=f"ACT_{len(activities) + 1:02d}",
                    atom_id=atom.atom_id,
                    suggested_level=atom.suggested_level,
                    template=atom.template,
                    hardware=atom.hardware,
                    target_metric=atom.target_metric,
                    is_lag_ticket_remediation=is_lag,
                    is_milestone_probe=is_probe,
                    config=enriched_cfg,
                )
            )
            return True

        # 2. Vector RAG query for longitudinal continuity
        rag_focus_phoneme: Optional[str] = None
        try:
            active_lags_preview = list(patient_state.active_lag_tickets or [])
            query_context = (
                f"Paciente Nivel {level}. Rezago activo: {active_lags_preview}. "
                f"Notas: {getattr(patient_state, 'diagnosis_notes', '') or ''}."
            )
            query_vec = await EmbeddingService().agenerate_embedding(query_context)
            similar_memories = await self.memory_repo.search_similar_memories(
                patient_id=patient_id, query_embedding=query_vec, limit=2
            )
            for mem_obj, _dist in similar_memories:
                summary_txt = getattr(mem_obj, "rag_summary", "") or ""
                inferred = self._infer_phoneme_from_text(summary_txt)
                if inferred:
                    rag_focus_phoneme = inferred
                    break
        except Exception:
            rag_focus_phoneme = None

        # 3. Check due Spaced Repetition items (Review Atoms)
        due_items = await self.srs_repo.get_due_items(patient_id=patient_id, reference_time=now, limit=2)
        for srs_item in due_items or []:
            atom = await self.dict_repo.get_by_id(srs_item.atom_id)
            if not self._is_valid_regular_atom(atom) and srs_item.target_phoneme:
                atoms_by_ph = await self.dict_repo.list_atoms(
                    target_phoneme=srs_item.target_phoneme,
                    exclude_minigames=True,
                    limit=2,
                )
                atom = next((a for a in atoms_by_ph if a.atom_id not in seen_atom_ids), None)
            if atom:
                _append_atom(atom, is_lag=False)

        # 4. Check active Lag Tickets (Remedial Atoms from levels < current_level)
        active_lags = list(patient_state.active_lag_tickets or [])
        for lag_phoneme in active_lags[:2]:
            remedial_atoms = await self.dict_repo.list_atoms(
                target_phoneme=str(lag_phoneme),
                max_suggested_level=max(1, level - 1),
                exclude_minigames=True,
                limit=3,
            )
            if not remedial_atoms:
                remedial_atoms = await self.dict_repo.list_atoms(
                    target_phoneme=str(lag_phoneme),
                    exclude_minigames=True,
                    limit=3,
                )
            # Prioritize remedial atoms not recently seen (atom_id and word)
            remedial_sorted = sorted(remedial_atoms or [], key=_atom_recency_key)
            added_lag = False
            for cand_atom in remedial_sorted:
                if _append_atom(cand_atom, is_lag=True):
                    added_lag = True
                    covered_lag_phonemes.add(str(lag_phoneme).strip().lower())
                    break
            if not added_lag and effective_llm_plan:
                # Check if LLM plan prescribed a remediation blueprint for this lag phoneme
                for bp in effective_llm_plan.prescribed_activities:
                    if bp.is_lag_remediation and bp.target_phoneme == str(lag_phoneme):
                        synth_atom = await self._compile_blueprint_to_atom(bp, max(1, level - 1))
                        if _append_atom(synth_atom, is_lag=True):
                            covered_lag_phonemes.add(str(lag_phoneme).strip().lower())
                            break

        # 5. Check Parent-Reported Milestone Probes (pending_milestones)
        pending_milestones = list(getattr(patient_state, "pending_milestones", None) or [])
        if pending_milestones:
            probe_phoneme = self._infer_phoneme_from_text(" ".join(str(m) for m in pending_milestones))
            probe_candidates: List[ResourceAtom] = []
            if probe_phoneme:
                probe_candidates = await self.dict_repo.list_atoms(
                    target_phoneme=probe_phoneme,
                    exclude_minigames=True,
                    limit=3,
                )
            if not probe_candidates:
                probe_level = min(5, level + 1)
                probe_candidates = await self.dict_repo.list_atoms(
                    suggested_level=probe_level,
                    exclude_minigames=True,
                    limit=3,
                )
            for probe_atom in sorted(probe_candidates or [], key=_atom_recency_key):
                if _append_atom(probe_atom, is_probe=True):
                    break

        target_total = 5 if level >= 3 else 4

        # 6. Materialize LLM-Prescribed Activities (from Diagnostic Post-Test or Daily Session Post-Test)
        if effective_llm_plan and effective_llm_plan.prescribed_activities:
            for bp in effective_llm_plan.prescribed_activities:
                if len(activities) >= target_total:
                    break
                if (
                    bp.is_lag_remediation
                    and bp.target_phoneme
                    and bp.target_phoneme.strip().lower() in covered_lag_phonemes
                ):
                    continue
                # Avoid duplicate target word or recent-session repetition
                if bp.target_word:
                    tw_norm = bp.target_word.strip().lower()
                    if tw_norm in seen_target_words:
                        continue
                    if not bp.is_lag_remediation and not bp.is_milestone_probe and tw_norm in recent_words_lower:
                        continue
                synth_atom = await self._compile_blueprint_to_atom(bp, level)
                _append_atom(
                    synth_atom,
                    is_lag=bp.is_lag_remediation,
                    is_probe=bp.is_milestone_probe,
                )

        # 7. Optional RAG continuity atom if relevant phoneme detected
        if rag_focus_phoneme and len(activities) < target_total:
            rag_atoms = await self.dict_repo.list_atoms(
                suggested_level=level,
                target_phoneme=rag_focus_phoneme,
                exclude_minigames=True,
                limit=2,
            )
            for rag_atom in sorted(rag_atoms or [], key=_atom_recency_key):
                if _append_atom(rag_atom):
                    break

        # 8. Fill remaining activities from current level in Dictionary (rotated to avoid repetition & keep coherence)
        if len(activities) < target_total:
            needed_count = max(target_total - len(activities), 2)
            level_atoms = await self.dict_repo.list_atoms(
                suggested_level=level,
                exclude_minigames=True,
                limit=needed_count + len(seen_atom_ids) + 12,
            )

            if not level_atoms:
                level_atoms = await self.dict_repo.list_atoms(
                    exclude_minigames=True,
                    limit=needed_count + len(seen_atom_ids) + 12,
                )

            # Determine active semantic categories from already-selected activities, or level defaults
            from collections import Counter
            cat_counts = Counter(
                _normalize_concept_key(str(getattr(a, "semantic_category", "") or ""))
                for a in (level_atoms or [])
                if a.atom_id in seen_atom_ids and getattr(a, "semantic_category", None)
            )
            for act in activities:
                tw = str((act.config or {}).get("target_word") or "").strip()
                if tw:
                    c_info = CLINICAL_CONCEPT_BANK.get(_normalize_concept_key(tw))
                    if c_info:
                        cat_counts[c_info["semantic_category"]] += 1

            preferred_cats: Set[str] = set()
            if cat_counts:
                top_cat, _ = cat_counts.most_common(1)[0]
                if top_cat:
                    preferred_cats.add(top_cat)
            if not preferred_cats:
                preferred_cats = self.LEVEL_PREFERRED_CATEGORIES.get(level, set())

            def _coherent_recency_key(atom: ResourceAtom) -> tuple:
                atom_cat = _normalize_concept_key(str(getattr(atom, "semantic_category", "") or ""))
                cat_penalty = 0 if (not preferred_cats or atom_cat in preferred_cats) else 1
                rec = _atom_recency_key(atom)
                return (rec[0], cat_penalty, rec[1])

            # Prioritize atoms not seen in recent sessions and coherent with the active theme
            rotated_level_atoms = sorted(level_atoms or [], key=_coherent_recency_key)

            added_from_level = 0
            for atom in rotated_level_atoms:
                if _append_atom(atom):
                    added_from_level += 1
                    if len(activities) >= target_total and added_from_level >= 1:
                        break

        # Safety fallback if database dictionary is unseeded or mocked empty
        if not activities:
            activities.append(
                ActivityItem(
                    activity_id="ACT_01",
                    atom_id="ATOM_L2_01",
                    suggested_level=level,
                    template="El_Nombrador",
                    hardware="V-M",
                    target_metric="IPF",
                    is_lag_ticket_remediation=False,
                    config=ensure_vm_fallback_options(
                        {
                            "timeout_sec": 7.0,
                            "display_image_url": "assets/img/casa.png",
                            "target_word": "Casa",
                            "expected_phonemes": ["k", "a", "s", "a"],
                            "target_phoneme": "k",
                            "min_ipf_threshold": 80.0,
                        },
                        "V-M",
                    ),
                )
            )

        # 9. Personalized Narrative intro/outro (LLM-curated theme, or coherent category/level fallback)
        first_name = (getattr(patient_state, "first_name", None) or "").strip()
        name_token = f" {first_name}" if first_name else " pequeno explorador" if level == 1 else ""
        theme_info = self.THEMES_BY_LEVEL.get(level, self.THEMES_BY_LEVEL[2])
        llm_theme = (getattr(effective_llm_plan, "narrative_theme", None) or "").strip()
        llm_intro = (getattr(effective_llm_plan, "narrative_intro_tts", None) or "").strip()
        llm_outro = (getattr(effective_llm_plan, "narrative_outro_tts", None) or "").strip()

        if not llm_theme and len(activities) >= 3:
            from collections import Counter
            final_cat_counts: Counter = Counter()
            for act in activities:
                tw = str((act.config or {}).get("target_word") or "").strip()
                if tw:
                    c_info = CLINICAL_CONCEPT_BANK.get(_normalize_concept_key(tw))
                    if c_info and c_info["semantic_category"] in self.THEMES_BY_CATEGORY:
                        final_cat_counts[c_info["semantic_category"]] += 1
            if final_cat_counts:
                dominant_cat, dominant_cnt = final_cat_counts.most_common(1)[0]
                level_cats = self.LEVEL_PREFERRED_CATEGORIES.get(level, set())
                if dominant_cnt >= 2 and (dominant_cat not in level_cats or dominant_cnt >= 3):
                    theme_info = self.THEMES_BY_CATEGORY.get(dominant_cat, theme_info)

        narrative = NarrativeConfig(
            theme=llm_theme or theme_info["theme"],
            avatar_intro_tts=llm_intro or theme_info["intro"].format(name=name_token),
            avatar_outro_tts=llm_outro or theme_info["outro"].format(
                name=f", {first_name}" if first_name else ""
            ),
        )

        # 9. Level-appropriate Contingency Minigame
        if level == 1:
            contingency = ContingencyMinigame(
                template="Memorama_Auditivo",
                hardware="T-S",
                trigger_rule="2_CONSECUTIVE_ERRORS_OR_TIMEOUTS",
                config={
                    "pairs_count": 3,
                    "pairs": [
                        {"pair_id": "PAIR_1", "label": "Vaca", "sound_hint": "Muuu", "audio_url": "assets/audio/hints/hace_muuu.mp3", "image_url": "assets/img/vaca.png"},
                        {"pair_id": "PAIR_2", "label": "Gato", "sound_hint": "Miau", "audio_url": "assets/audio/hints/hace_miau.mp3", "image_url": "assets/img/gato.png"},
                        {"pair_id": "PAIR_3", "label": "Pato", "sound_hint": "Cuac", "audio_url": "assets/audio/hints/dice_cuac.mp3", "image_url": "assets/img/pato.png"},
                    ],
                },
            )
        elif level == 3:
            contingency = ContingencyMinigame(
                template="Cazador_Burbujas_Foneticas",
                hardware="V-M",
                trigger_rule="2_CONSECUTIVE_ERRORS_OR_TIMEOUTS",
                config={"target_phonemes": ["p", "t", "k"], "bubbles_count": 5},
            )
        else:
            contingency = ContingencyMinigame(
                template="Rescate_del_Avatar",
                hardware="T-A",
                trigger_rule="2_CONSECUTIVE_ERRORS_OR_TIMEOUTS",
                config={"category": "animales", "items_count": 3},
            )

        diagnostic_rules = None
        if mode == SessionMode.DIAGNOSTIC:
            diagnostic_rules = DiagnosticRules(
                basal_consecutive_success_required=3,
                ceiling_consecutive_failures_required=3,
                max_interactions=15,
            )

        recipe = SessionRecipeSchema(
            session_id=session_id,
            patient_id=patient_id,
            mode=mode,
            assigned_level=level,
            max_duration_sec=effective_max_duration,
            daily_dosage_limit_sec=daily_limit,
            daily_dosage_used_sec=used_today,
            daily_dosage_remaining_sec=remaining_today,
            narrative=narrative if mode != SessionMode.DIAGNOSTIC else None,
            diagnostic_rules=diagnostic_rules,
            activities=activities,
            contingency_minigame=contingency if mode != SessionMode.DIAGNOSTIC else None,
        )

        # 10. Persist compiled recipe in database
        await self.recipe_repo.save_recipe(
            session_id=session_id,
            patient_id=patient_id,
            mode=mode.value,
            recipe=recipe.model_dump(),
        )

        logger.info("Compiled and persisted recipe %s for patient %s (Level %d)", session_id, patient_id, level)
        return recipe
