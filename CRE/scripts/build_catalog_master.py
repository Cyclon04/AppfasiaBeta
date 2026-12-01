#!/usr/bin/env python3
"""
Builds CRE/scripts/catalog_master.json (100 clinical atoms: 20 per level L1-L5 + 6 minigames)
and regenerates CRE/scripts/seed_data.sql idempotently without any emojis.
"""

import json
from pathlib import Path
from typing import Any, Dict, List

SCRIPTS_DIR = Path(__file__).resolve().parent
ASSETS_DIR = SCRIPTS_DIR.parent / "assets"
PROMPTS_AUDIO_DIR = ASSETS_DIR / "audio" / "prompts"
HINTS_AUDIO_DIR = ASSETS_DIR / "audio" / "hints"
CATALOG_PATH = SCRIPTS_DIR / "catalog_master.json"
SEED_SQL_PATH = SCRIPTS_DIR / "seed_data.sql"


def _existing_prompt_audio(filename: str) -> str | None:
    if (PROMPTS_AUDIO_DIR / filename).exists():
        return f"assets/audio/prompts/{filename}"
    return None


def _existing_hint_audio(filename: str) -> str | None:
    if (HINTS_AUDIO_DIR / filename).exists():
        return f"assets/audio/hints/{filename}"
    return None


def _slug(word: str) -> str:
    repl = {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ñ": "n"}
    s = word.strip().lower()
    for k, v in repl.items():
        s = s.replace(k, v)
    return s.replace(" ", "_")


def _vm_atom(
    atom_id: str,
    level: int,
    word: str,
    phoneme: str,
    expected_phonemes: List[str],
    category: str,
    hint_slug: str,
    hint_text: str,
    distractors: List[str],
) -> Dict[str, Any]:
    w_slug = _slug(word)
    fallback_opts = [
        {"option_id": "OPT_1", "image_url": f"assets/img/{w_slug}.png", "text": word, "is_correct": True},
    ]
    for idx, d in enumerate(distractors[:2], 2):
        fallback_opts.append(
            {"option_id": f"OPT_{idx}", "image_url": f"assets/img/{_slug(d)}.png", "text": d, "is_correct": False}
        )
    config: Dict[str, Any] = {
        "timeout_sec": 7.0,
        "display_image_url": f"assets/img/{w_slug}.png",
        "target_word": word,
        "target_phoneme": phoneme,
        "expected_phonemes": expected_phonemes,
        "min_ipf_threshold": 80.0,
        "prompt_text": f"Di {word.lower()}",
        "audio_stimulus_url": "assets/audio/prompts/repite_palabra.mp3",
        "scaffolding_text": hint_text,
        "fallback_ts_options": fallback_opts,
    }
    hint_audio = _existing_hint_audio(f"{hint_slug}.mp3")
    if hint_audio:
        config["scaffolding_audio_url"] = hint_audio

    return {
        "atom_id": atom_id,
        "suggested_level": level,
        "template": "El_Nombrador",
        "hardware": "V-M",
        "target_metric": "IPF",
        "semantic_category": category,
        "target_phoneme": phoneme,
        "config": config,
    }


def _ts_atom(
    atom_id: str,
    level: int,
    word: str,
    phoneme: str,
    category: str,
    distractors: List[str],
    prompt_text: str | None = None,
    pragmatic_question: str | None = None,
    pragmatic_options: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    if pragmatic_question and pragmatic_options:
        return {
            "atom_id": atom_id,
            "suggested_level": level,
            "template": "El_Identificador",
            "hardware": "T-S",
            "target_metric": "IAC",
            "semantic_category": category,
            "target_phoneme": phoneme,
            "config": {
                "timeout_sec": 9.0,
                "prompt_text": pragmatic_question,
                "audio_stimulus_url": f"assets/audio/prompts/{_slug(atom_id)}.mp3",
                "options": pragmatic_options,
            },
        }

    w_slug = _slug(word)
    opts = [
        {"option_id": "OPT_1", "image_url": f"assets/img/{w_slug}.png", "text": word, "is_correct": True}
    ]
    for idx, d in enumerate(distractors[:2], 2):
        opts.append(
            {"option_id": f"OPT_{idx}", "image_url": f"assets/img/{_slug(d)}.png", "text": d, "is_correct": False}
        )
    ts_config: Dict[str, Any] = {
        "timeout_sec": 7.0,
        "prompt_text": prompt_text or f"Busca {word.lower()}",
        "options": opts,
    }
    prompt_audio = _existing_prompt_audio(f"busca_{w_slug}.mp3")
    if prompt_audio:
        ts_config["audio_stimulus_url"] = prompt_audio

    return {
        "atom_id": atom_id,
        "suggested_level": level,
        "template": "El_Identificador",
        "hardware": "T-S",
        "target_metric": "ICR",
        "semantic_category": category,
        "target_phoneme": phoneme,
        "config": ts_config,
    }


def _ta_syntax_atom(
    atom_id: str,
    level: int,
    words: List[str],
    category: str,
) -> Dict[str, Any]:
    return {
        "atom_id": atom_id,
        "suggested_level": level,
        "template": "El_Constructor",
        "hardware": "T-A",
        "target_metric": "ICG",
        "semantic_category": category,
        "target_phoneme": "sintaxis",
        "config": {
            "timeout_sec": 12.0,
            "prompt_text": "Ordena las palabras para formar la oración",
            "audio_stimulus_url": "assets/audio/prompts/ordena_frase.mp3",
            "draggable_blocks": [
                {"block_id": f"B{i+1}", "text": w, "correct_position": i}
                for i, w in enumerate(words)
            ],
        },
    }


def _ta_cat_atom(
    atom_id: str,
    level: int,
    cat_a: str,
    cat_b: str,
    items_a: List[str],
    items_b: List[str],
) -> Dict[str, Any]:
    items = []
    idx = 1
    for w in items_a:
        items.append({"item_id": f"IT_{idx}", "text": w, "image_url": f"assets/img/{_slug(w)}.png", "correct_category_id": "CAT_A"})
        idx += 1
    for w in items_b:
        items.append({"item_id": f"IT_{idx}", "text": w, "image_url": f"assets/img/{_slug(w)}.png", "correct_category_id": "CAT_B"})
        idx += 1
    return {
        "atom_id": atom_id,
        "suggested_level": level,
        "template": "El_Constructor",
        "hardware": "T-A",
        "target_metric": "ICG",
        "semantic_category": cat_a,
        "target_phoneme": "categorizacion",
        "config": {
            "timeout_sec": 14.0,
            "prompt_text": f"Clasifica {cat_a.lower()} y {cat_b.lower()}",
            "audio_stimulus_url": "assets/audio/prompts/clasifica_animales_y_juguetes.mp3",
            "categories": [
                {"category_id": "CAT_A", "label": cat_a},
                {"category_id": "CAT_B", "label": cat_b},
            ],
            "items_to_categorize": items,
        },
    }


def build_atoms() -> List[Dict[str, Any]]:
    atoms: List[Dict[str, Any]] = []

    # LEVEL 1 (25 atoms: 13 V-M, 10 T-S, 2 T-A)
    l1_vm = [
        ("ATOM_L1_01", "Mamá", "m", ["m", "a", "m", "a"], "Familia", "empieza_con_ma", "Empieza con ma", ["Papá", "Casa"]),
        ("ATOM_L1_02", "Papá", "p", ["p", "a", "p", "a"], "Familia", "empieza_con_pa", "Empieza con pa", ["Mamá", "Casa"]),
        ("ATOM_L1_03", "Pato", "p", ["p", "a", "t", "o"], "Animales", "dice_cuac", "Hace cuac cuac", ["Gato", "Vaca"]),
        ("ATOM_L1_04", "Vaca", "b", ["b", "a", "k", "a"], "Animales", "hace_muuu", "Hace muuu", ["Pato", "Gato"]),
        ("ATOM_L1_05", "Gato", "g", ["g", "a", "t", "o"], "Animales", "hace_miau", "Hace miau", ["Perro", "Pato"]),
        ("ATOM_L1_06", "Boca", "b", ["b", "o", "k", "a"], "Cuerpo", "para_comer", "Sirve para hablar y comer", ["Mano", "Pie"]),
        ("ATOM_L1_07", "Taza", "t", ["t", "a", "s", "a"], "Hogar", "para_tomar_leche", "Sirve para tomar leche", ["Vaso", "Plato"]),
        ("ATOM_L1_08", "Pelota", "p", ["p", "e", "l", "o", "t", "a"], "Juguetes", "rebota_alto", "Es redonda y rebota", ["Cubo", "Dado"]),
        ("ATOM_L1_09", "Mano", "m", ["m", "a", "n", "o"], "Cuerpo", "cinco_dedos", "Tiene cinco dedos", ["Boca", "Pie"]),
        ("ATOM_L1_10", "Mesa", "m", ["m", "e", "s", "a"], "Hogar", "tiene_patas", "Tiene cuatro patas", ["Silla", "Cama"]),
        ("ATOM_L1_21", "Agua", "g", ["a", "g", "w", "a"], "Alimentos", "para_tomar", "Se toma cuando tienes sed", ["Leche", "Jugo"]),
        ("ATOM_L1_22", "Pan", "p", ["p", "a", "n"], "Alimentos", "alimento_suave", "Se come en el desayuno", ["Sopa", "Manzana"]),
        ("ATOM_L1_23", "Pie", "p", ["p", "j", "e"], "Cuerpo", "para_caminar", "Sirve para caminar y saltar", ["Mano", "Brazo"]),
    ]
    for row in l1_vm:
        atoms.append(_vm_atom(row[0], 1, *row[1:]))

    l1_ts = [
        ("ATOM_L1_11", "Pelota", "p", "Juguetes", ["Cubo", "Dado"]),
        ("ATOM_L1_12", "Gato", "g", "Animales", ["Vaca", "Pato"]),
        ("ATOM_L1_13", "Vaca", "b", "Animales", ["Pato", "Perro"]),
        ("ATOM_L1_14", "Mamá", "m", "Familia", ["Papá", "Casa"]),
        ("ATOM_L1_15", "Papá", "p", "Familia", ["Mamá", "Casa"]),
        ("ATOM_L1_16", "Taza", "t", "Hogar", ["Mesa", "Cama"]),
        ("ATOM_L1_17", "Zapato", "s", "Ropa", ["Gorra", "Camisa"]),
        ("ATOM_L1_18", "Agua", "g", "Alimentos", ["Leche", "Pan"]),
        ("ATOM_L1_24", "Mano", "m", "Cuerpo", ["Boca", "Pie"]),
        ("ATOM_L1_25", "Boca", "b", "Cuerpo", ["Mano", "Brazo"]),
    ]
    for aid, word, ph, cat, dist in l1_ts:
        atoms.append(_ts_atom(aid, 1, word, ph, cat, dist))

    atoms.append(_ta_cat_atom("ATOM_L1_19", 1, "Animales", "Juguetes", ["Gato", "Pato"], ["Pelota", "Cubo"]))
    atoms.append(_ta_cat_atom("ATOM_L1_20", 1, "Familia", "Hogar", ["Mamá", "Papá"], ["Mesa", "Cama"]))

    # LEVEL 2 (25 atoms: 12 V-M, 8 T-S, 5 T-A)
    l2_vm = [
        ("ATOM_L2_01", "Casa", "k", ["k", "a", "s", "a"], "Hogar", "donde_vivimos", "Es el lugar donde vivimos", ["Mesa", "Silla"]),
        ("ATOM_L2_02", "Sapo", "s", ["s", "a", "p", "o"], "Animales", "empieza_con_sa", "Salta cerca del agua", ["Rana", "Pato"]),
        ("ATOM_L2_03", "Luna", "l", ["l", "u", "n", "a"], "Naturaleza", "brilla_de_noche", "Brilla en el cielo de noche", ["Sol", "Nube"]),
        ("ATOM_L2_04", "Sol", "s", ["s", "o", "l"], "Naturaleza", "ilumina_el_dia", "Ilumina el cielo de día", ["Luna", "Estrella"]),
        ("ATOM_L2_05", "Fuego", "f", ["f", "u", "e", "g", "o"], "Naturaleza", "quema_y_calienta", "Calienta y tiene llamas", ["Sol", "Agua"]),
        ("ATOM_L2_06", "Cubo", "k", ["k", "u", "b", "o"], "Juguetes", "juguete_cuadrado", "Es un bloque cuadrado", ["Pelota", "Dado"]),
        ("ATOM_L2_07", "Pera", "r", ["p", "e", "r", "a"], "Alimentos", "fruta_verde_dulce", "Es una fruta verde", ["Manzana", "Uva"]),
        ("ATOM_L2_08", "Sopa", "s", ["s", "o", "p", "a"], "Alimentos", "comida_caliente", "Se toma caliente con cuchara", ["Pan", "Leche"]),
        ("ATOM_L2_09", "Dado", "d", ["d", "a", "d", "o"], "Juguetes", "tiene_puntos", "Tiene puntos para jugar", ["Cubo", "Pelota"]),
        ("ATOM_L2_10", "Oso", "s", ["o", "s", "o"], "Animales", "animal_peludo", "Es un animal grande y peludo", ["Gato", "Perro"]),
        ("ATOM_L2_21", "Vaso", "b", ["b", "a", "s", "o"], "Hogar", "para_tomar", "Sirve para beber agua o jugo", ["Taza", "Plato"]),
        ("ATOM_L2_22", "Leche", "l", ["l", "e", "ch", "e"], "Alimentos", "bebida_blanca", "Es blanca y nutritiva", ["Agua", "Jugo"]),
    ]
    for row in l2_vm:
        atoms.append(_vm_atom(row[0], 2, *row[1:]))

    l2_ts = [
        ("ATOM_L2_11", "Casa", "k", "Hogar", ["Cama", "Mesa"]),
        ("ATOM_L2_12", "Coche", "ch", "Transporte", ["Barco", "Tren"]),
        ("ATOM_L2_13", "Manzana", "m", "Alimentos", ["Pera", "Plátano"]),
        ("ATOM_L2_14", "Sol", "s", "Naturaleza", ["Luna", "Nube"]),
        ("ATOM_L2_15", "Sopa", "s", "Alimentos", ["Pan", "Leche"]),
        ("ATOM_L2_16", "Leche", "l", "Alimentos", ["Agua", "Jugo"]),
        ("ATOM_L2_23", "Pan", "p", "Alimentos", ["Sopa", "Manzana"]),
        ("ATOM_L2_24", "Mesa", "m", "Hogar", ["Silla", "Cama"]),
    ]
    for aid, word, ph, cat, dist in l2_ts:
        atoms.append(_ts_atom(aid, 2, word, ph, cat, dist))

    atoms.append(_ta_syntax_atom("ATOM_L2_17", 2, ["El", "gato", "duerme"], "Animales"))
    atoms.append(_ta_syntax_atom("ATOM_L2_18", 2, ["La", "vaca", "come"], "Animales"))
    atoms.append(_ta_syntax_atom("ATOM_L2_25", 2, ["El", "oso", "toma", "agua"], "Animales"))
    atoms.append(_ta_cat_atom("ATOM_L2_19", 2, "Alimentos", "Transporte", ["Manzana", "Sopa"], ["Coche", "Barco"]))
    atoms.append(_ta_cat_atom("ATOM_L2_20", 2, "Naturaleza", "Hogar", ["Sol", "Luna"], ["Casa", "Silla"]))

    # LEVEL 3 (25 atoms: 13 V-M, 6 T-S, 6 T-A)
    l3_vm = [
        ("ATOM_L3_01", "Perro", "rr", ["p", "e", "rr", "o"], "Animales", "hace_guau", "Hace guau guau", ["Gato", "Rana"]),
        ("ATOM_L3_02", "Carro", "rr", ["k", "a", "rr", "o"], "Transporte", "vibra_la_lengua", "Tiene cuatro ruedas", ["Tren", "Barco"]),
        ("ATOM_L3_03", "Rana", "r", ["r", "a", "n", "a"], "Animales", "salta_verde", "Es verde y salta mucho", ["Sapo", "Pato"]),
        ("ATOM_L3_04", "Tren", "tr", ["t", "r", "e", "n"], "Transporte", "va_por_las_vias", "Va por las vías", ["Avión", "Barco"]),
        ("ATOM_L3_05", "Barco", "b", ["b", "a", "r", "k", "o"], "Transporte", "flota_en_el_mar", "Flota en el mar", ["Tren", "Auto"]),
        ("ATOM_L3_06", "Flor", "fl", ["f", "l", "o", "r"], "Naturaleza", "huele_bien", "Crece en el jardín", ["Árbol", "Hoja"]),
        ("ATOM_L3_07", "Nube", "n", ["n", "u", "b", "e"], "Naturaleza", "flota_en_cielo", "Está blanca en el cielo", ["Sol", "Lluvia"]),
        ("ATOM_L3_08", "Silla", "s", ["s", "i", "ll", "a"], "Hogar", "para_sentarse", "Sirve para sentarse", ["Mesa", "Cama"]),
        ("ATOM_L3_09", "Cama", "k", ["k", "a", "m", "a"], "Hogar", "para_dormir", "Sirve para dormir", ["Mesa", "Silla"]),
        ("ATOM_L3_10", "Gorra", "rr", ["g", "o", "rr", "a"], "Ropa", "en_la_cabeza", "Se pone en la cabeza", ["Zapato", "Camisa"]),
        ("ATOM_L3_21", "Árbol", "r", ["a", "r", "b", "o", "l"], "Naturaleza", "tiene_hojas", "Tiene tronco y hojas verdes", ["Flor", "Hoja"]),
        ("ATOM_L3_22", "Lluvia", "ll", ["ll", "u", "b", "j", "a"], "Naturaleza", "cae_del_cielo", "Gotas de agua que caen del cielo", ["Nube", "Río"]),
        ("ATOM_L3_23", "Camisa", "s", ["k", "a", "m", "i", "s", "a"], "Ropa", "prenda_torso", "Prenda con botones para vestir", ["Abrigo", "Gorra"]),
    ]
    for row in l3_vm:
        atoms.append(_vm_atom(row[0], 3, *row[1:]))

    l3_ts = [
        ("ATOM_L3_11", "Perro", "rr", "Animales", ["Gato", "Oso"]),
        ("ATOM_L3_12", "Tren", "tr", "Transporte", ["Barco", "Avión"]),
        ("ATOM_L3_13", "Flor", "fl", "Naturaleza", ["Árbol", "Sol"]),
        ("ATOM_L3_14", "Silla", "s", "Hogar", ["Mesa", "Cama"]),
        ("ATOM_L3_15", "Gorra", "rr", "Ropa", ["Zapato", "Abrigo"]),
        ("ATOM_L3_24", "Río", "rr", "Naturaleza", ["Montaña", "Lluvia"]),
    ]
    for aid, word, ph, cat, dist in l3_ts:
        atoms.append(_ts_atom(aid, 3, word, ph, cat, dist))

    atoms.append(_ta_syntax_atom("ATOM_L3_16", 3, ["El", "perro", "corre", "rápido"], "Animales"))
    atoms.append(_ta_syntax_atom("ATOM_L3_17", 3, ["El", "tren", "azul", "avanza"], "Transporte"))
    atoms.append(_ta_syntax_atom("ATOM_L3_18", 3, ["La", "rana", "salta", "alto"], "Animales"))
    atoms.append(_ta_syntax_atom("ATOM_L3_25", 3, ["El", "barco", "navega", "lejos"], "Transporte"))
    atoms.append(_ta_cat_atom("ATOM_L3_19", 3, "Ropa", "Hogar", ["Gorra", "Zapato"], ["Silla", "Cama"]))
    atoms.append(_ta_cat_atom("ATOM_L3_20", 3, "Transporte", "Naturaleza", ["Tren", "Barco"], ["Flor", "Nube"]))

    # LEVEL 4 (25 atoms: 11 V-M, 7 T-S, 7 T-A)
    l4_vm = [
        ("ATOM_L4_01", "Plátano", "pl", ["p", "l", "a", "t", "a", "n", "o"], "Alimentos", "fruta_amarilla", "Es una fruta amarilla", ["Manzana", "Pera"]),
        ("ATOM_L4_02", "Avión", "b", ["a", "b", "i", "o", "n"], "Transporte", "vuela_alto", "Vuela por las nubes", ["Tren", "Barco"]),
        ("ATOM_L4_03", "Granja", "gr", ["g", "r", "a", "n", "j", "a"], "Lugares", "viven_animales", "Viven vacas y patos", ["Parque", "Escuela"]),
        ("ATOM_L4_04", "Fruta", "fr", ["f", "r", "u", "t", "a"], "Alimentos", "dulce_y_sana", "Es dulce y saludable", ["Manzana", "Uva"]),
        ("ATOM_L4_05", "Globo", "gl", ["g", "l", "o", "b", "o"], "Juguetes", "flota_aire", "Flota lleno de aire", ["Pelota", "Cubo"]),
        ("ATOM_L4_06", "Brazo", "br", ["b", "r", "a", "s", "o"], "Cuerpo", "parte_cuerpo", "Une el hombro con la mano", ["Mano", "Pie"]),
        ("ATOM_L4_07", "Plato", "pl", ["p", "l", "a", "t", "o"], "Hogar", "para_servir", "Donde se sirve la comida", ["Taza", "Vaso"]),
        ("ATOM_L4_08", "Estrella", "tr", ["e", "s", "t", "r", "e", "ll", "a"], "Naturaleza", "brilla_cielo", "Brilla de noche en el cielo", ["Luna", "Sol"]),
        ("ATOM_L4_21", "Abrigo", "br", ["a", "b", "r", "i", "g", "o"], "Ropa", "para_el_frio", "Se usa cuando hace mucho frío", ["Camisa", "Gorra"]),
        ("ATOM_L4_22", "Hoja", "j", ["o", "j", "a"], "Naturaleza", "de_los_arboles", "Crece en las ramas de los árboles", ["Árbol", "Flor"]),
        ("ATOM_L4_23", "Libro", "br", ["l", "i", "b", "r", "o"], "Escuela", "tiene_cuentos", "Tiene páginas para leer cuentos", ["Biblioteca", "Escuela"]),
    ]
    for row in l4_vm:
        atoms.append(_vm_atom(row[0], 4, *row[1:]))

    l4_ts = [
        ("ATOM_L4_09", "Plátano", "pl", "Alimentos", ["Manzana", "Pera"]),
        ("ATOM_L4_10", "Avión", "b", "Transporte", ["Barco", "Tren"]),
        ("ATOM_L4_11", "Granja", "gr", "Lugares", ["Escuela", "Parque"]),
        ("ATOM_L4_12", "Globo", "gl", "Juguetes", ["Pelota", "Dado"]),
        ("ATOM_L4_24", "Jugo", "j", "Alimentos", ["Leche", "Agua"]),
    ]
    for aid, word, ph, cat, dist in l4_ts:
        atoms.append(_ts_atom(aid, 4, word, ph, cat, dist))

    atoms.append(
        _ts_atom(
            "ATOM_L4_13", 4, "Paraguas", "pragmatica", "Pragmática", [],
            pragmatic_question="Juan lleva paraguas antes de salir. ¿Por qué?",
            pragmatic_options=[
                {"option_id": "OPT_1", "text": "Porque va a llover", "is_correct": True},
                {"option_id": "OPT_2", "text": "Porque hace mucho calor", "is_correct": False},
                {"option_id": "OPT_3", "text": "Porque quiere dormir", "is_correct": False},
            ],
        )
    )
    atoms.append(
        _ts_atom(
            "ATOM_L4_14", 4, "Abrigo", "pragmatica", "Pragmática", [],
            pragmatic_question="Si está nevando afuera, ¿qué debes ponerte?",
            pragmatic_options=[
                {"option_id": "OPT_1", "text": "Un abrigo grueso", "is_correct": True},
                {"option_id": "OPT_2", "text": "Un traje de baño", "is_correct": False},
                {"option_id": "OPT_3", "text": "Sandalias de playa", "is_correct": False},
            ],
        )
    )

    atoms.append(_ta_syntax_atom("ATOM_L4_15", 4, ["La", "niña", "come", "una", "manzana"], "Alimentos"))
    atoms.append(_ta_syntax_atom("ATOM_L4_16", 4, ["Ayer", "fuimos", "al", "parque", "grande"], "Lugares"))
    atoms.append(_ta_syntax_atom("ATOM_L4_17", 4, ["El", "avión", "vuela", "entre", "nubes"], "Transporte"))
    atoms.append(_ta_syntax_atom("ATOM_L4_18", 4, ["Mi", "hermano", "lee", "un", "libro"], "Escuela"))
    atoms.append(_ta_syntax_atom("ATOM_L4_25", 4, ["Los", "niños", "comen", "fruta", "fresca"], "Alimentos"))
    atoms.append(_ta_cat_atom("ATOM_L4_19", 4, "Alimentos", "Juguetes", ["Plátano", "Fruta"], ["Globo", "Pelota"]))
    atoms.append(_ta_cat_atom("ATOM_L4_20", 4, "Lugares", "Naturaleza", ["Granja", "Parque"], ["Estrella", "Nube"]))

    # LEVEL 5 (25 atoms: 9 V-M, 8 T-S, 8 T-A)
    l5_vm = [
        ("ATOM_L5_01", "Bicicleta", "kl", ["b", "i", "s", "i", "k", "l", "e", "t", "a"], "Transporte", "dos_ruedas", "Tiene dos ruedas y pedales", ["Tren", "Auto"]),
        ("ATOM_L5_02", "Mariposa", "r", ["m", "a", "r", "i", "p", "o", "s", "a"], "Animales", "alas_colores", "Tiene alas de colores", ["Rana", "Pato"]),
        ("ATOM_L5_03", "Biblioteca", "bl", ["b", "i", "b", "l", "i", "o", "t", "e", "k", "a"], "Lugares", "muchos_libros", "Donde hay muchos libros", ["Escuela", "Granja"]),
        ("ATOM_L5_04", "Montaña", "t", ["m", "o", "n", "t", "a", "n", "a"], "Naturaleza", "muy_alta", "Es muy alta y rocosa", ["Nube", "Río"]),
        ("ATOM_L5_05", "Elefante", "f", ["e", "l", "e", "f", "a", "n", "t", "e"], "Animales", "tiene_trompa", "Tiene trompa larga", ["Oso", "Perro"]),
        ("ATOM_L5_06", "Instrumento", "tr", ["i", "n", "s", "t", "r", "u", "m", "e", "n", "t", "o"], "Música", "hace_musica", "Sirve para hacer música", ["Pelota", "Globo"]),
        ("ATOM_L5_07", "Refrigerador", "fr", ["rr", "e", "f", "r", "i", "g", "e", "r", "a", "d", "o", "r"], "Hogar", "mantiene_frio", "Mantiene fría la comida", ["Mesa", "Estufa"]),
        ("ATOM_L5_21", "Reloj", "r", ["rr", "e", "l", "o", "j"], "Hogar", "dice_la_hora", "Marca las horas del día", ["Mesa", "Silla"]),
        ("ATOM_L5_22", "Estufa", "f", ["e", "s", "t", "u", "f", "a"], "Hogar", "para_cocinar", "Sirve para cocinar alimentos", ["Refrigerador", "Mesa"]),
    ]
    for row in l5_vm:
        atoms.append(_vm_atom(row[0], 5, *row[1:]))

    l5_ts = [
        ("ATOM_L5_08", "Bicicleta", "kl", "Transporte", ["Tren", "Avión"]),
        ("ATOM_L5_09", "Mariposa", "r", "Animales", ["Elefante", "Rana"]),
        ("ATOM_L5_10", "Biblioteca", "bl", "Lugares", ["Granja", "Parque"]),
        ("ATOM_L5_23", "Parque", "p", "Lugares", ["Escuela", "Biblioteca"]),
        ("ATOM_L5_24", "Escuela", "k", "Lugares", ["Biblioteca", "Parque"]),
    ]
    for aid, word, ph, cat, dist in l5_ts:
        atoms.append(_ts_atom(aid, 5, word, ph, cat, dist))

    atoms.append(
        _ts_atom(
            "ATOM_L5_11", 5, "Nubes", "pragmatica", "Pragmática", [],
            pragmatic_question="¿Qué significa estar en las nubes?",
            pragmatic_options=[
                {"option_id": "OPT_1", "text": "Estar distraído pensando en otra cosa", "is_correct": True},
                {"option_id": "OPT_2", "text": "Volar arriba de un avión", "is_correct": False},
                {"option_id": "OPT_3", "text": "Tener mucho sueño", "is_correct": False},
            ],
        )
    )
    atoms.append(
        _ts_atom(
            "ATOM_L5_12", 5, "Corazón", "pragmatica", "Pragmática", [],
            pragmatic_question="¿Qué significa tener un corazón de oro?",
            pragmatic_options=[
                {"option_id": "OPT_1", "text": "Ser una persona muy amable", "is_correct": True},
                {"option_id": "OPT_2", "text": "Tener una moneda brillante", "is_correct": False},
                {"option_id": "OPT_3", "text": "Correr muy rápido", "is_correct": False},
            ],
        )
    )
    atoms.append(
        _ts_atom(
            "ATOM_L5_13", 5, "Manos", "pragmatica", "Pragmática", [],
            pragmatic_question="¿Qué significa echar una mano a un amigo?",
            pragmatic_options=[
                {"option_id": "OPT_1", "text": "Ayudarle con una tarea", "is_correct": True},
                {"option_id": "OPT_2", "text": "Aplaudir muy fuerte", "is_correct": False},
                {"option_id": "OPT_3", "text": "Lanzar una pelota", "is_correct": False},
            ],
        )
    )

    atoms.append(_ta_syntax_atom("ATOM_L5_14", 5, ["Cuando", "llega", "el", "invierno", "llueve"], "Naturaleza"))
    atoms.append(_ta_syntax_atom("ATOM_L5_15", 5, ["Aunque", "hacía", "frío", "salimos", "juntos"], "Lugares"))
    atoms.append(_ta_syntax_atom("ATOM_L5_16", 5, ["Los", "niños", "leyeron", "cuentos", "nuevos"], "Escuela"))
    atoms.append(_ta_syntax_atom("ATOM_L5_17", 5, ["Porque", "estudió", "mucho", "aprendió", "pronto"], "Escuela"))
    atoms.append(_ta_syntax_atom("ATOM_L5_18", 5, ["Mientras", "mamá", "cocina", "yo", "ordeno"], "Hogar"))
    atoms.append(_ta_syntax_atom("ATOM_L5_25", 5, ["El", "elefante", "camina", "por", "la", "montaña"], "Animales"))
    atoms.append(_ta_cat_atom("ATOM_L5_19", 5, "Animales", "Lugares", ["Elefante", "Mariposa"], ["Biblioteca", "Granja"]))
    atoms.append(_ta_cat_atom("ATOM_L5_20", 5, "Transporte", "Naturaleza", ["Bicicleta", "Avión"], ["Montaña", "Estrella"]))

    return atoms


def build_minigames() -> List[Dict[str, Any]]:
    return [
        {
            "atom_id": "ATOM_MINI_01",
            "suggested_level": 1,
            "template": "Memorama_Auditivo",
            "hardware": "T-S",
            "target_metric": "ICR",
            "semantic_category": "Minijuegos",
            "target_phoneme": "memoria",
            "config": {
                "pairs_count": 3,
                "pairs": [
                    {"pair_id": "PAIR_1", "label": "Vaca", "sound_hint": "Muuu", "audio_url": "assets/audio/hints/hace_muuu.mp3", "image_url": "assets/img/vaca.png"},
                    {"pair_id": "PAIR_2", "label": "Gato", "sound_hint": "Miau", "audio_url": "assets/audio/hints/hace_miau.mp3", "image_url": "assets/img/gato.png"},
                    {"pair_id": "PAIR_3", "label": "Pato", "sound_hint": "Cuac", "audio_url": "assets/audio/hints/dice_cuac.mp3", "image_url": "assets/img/pato.png"},
                ],
            },
        },
        {
            "atom_id": "ATOM_MINI_02",
            "suggested_level": 2,
            "template": "Memorama_Auditivo",
            "hardware": "T-S",
            "target_metric": "ICR",
            "semantic_category": "Minijuegos",
            "target_phoneme": "memoria",
            "config": {
                "pairs_count": 3,
                "pairs": [
                    {"pair_id": "PAIR_1", "label": "Perro", "sound_hint": "Guau", "audio_url": "assets/audio/hints/hace_guau.mp3", "image_url": "assets/img/perro.png"},
                    {"pair_id": "PAIR_2", "label": "Sol", "sound_hint": "Dia", "audio_url": "assets/audio/hints/ilumina_el_dia.mp3", "image_url": "assets/img/sol.png"},
                    {"pair_id": "PAIR_3", "label": "Luna", "sound_hint": "Noche", "audio_url": "assets/audio/hints/brilla_de_noche.mp3", "image_url": "assets/img/luna.png"},
                ],
            },
        },
        {
            "atom_id": "ATOM_MINI_03",
            "suggested_level": 3,
            "template": "Cazador_Burbujas_Foneticas",
            "hardware": "V-M",
            "target_metric": "IPF",
            "semantic_category": "Minijuegos",
            "target_phoneme": "p",
            "config": {"target_phonemes": ["p", "t", "k"], "bubbles_count": 5},
        },
        {
            "atom_id": "ATOM_MINI_04",
            "suggested_level": 4,
            "template": "Cazador_Burbujas_Foneticas",
            "hardware": "V-M",
            "target_metric": "IPF",
            "semantic_category": "Minijuegos",
            "target_phoneme": "s",
            "config": {"target_phonemes": ["s", "l", "r"], "bubbles_count": 6},
        },
        {
            "atom_id": "ATOM_MINI_05",
            "suggested_level": 2,
            "template": "Rescate_del_Avatar",
            "hardware": "T-A",
            "target_metric": "ICG",
            "semantic_category": "Minijuegos",
            "target_phoneme": "categorizacion",
            "config": {"category": "animales", "items_count": 3},
        },
        {
            "atom_id": "ATOM_MINI_06",
            "suggested_level": 5,
            "template": "Rescate_del_Avatar",
            "hardware": "T-A",
            "target_metric": "ICG",
            "semantic_category": "Minijuegos",
            "target_phoneme": "categorizacion",
            "config": {"category": "transporte", "items_count": 4},
        },
    ]


def write_seed_sql(records: List[Dict[str, Any]]) -> None:
    lines = [
        "-- Auto-generated by CRE/scripts/build_catalog_master.py",
        "-- 125 clinical atoms (25 per level L1-L5) + 6 contingency minigames",
        "",
    ]
    for r in records:
        cfg_json = json.dumps(r["config"], ensure_ascii=False).replace("'", "''")
        cat = r["semantic_category"].replace("'", "''")
        ph = r["target_phoneme"].replace("'", "''")
        lvl = int(r["suggested_level"])
        diff = r.get("articulation_difficulty") or ("BAJA" if lvl <= 1 else ("MEDIA" if lvl <= 3 else "ALTA"))
        lines.append(
            "INSERT INTO resources_dictionary "
            "(atom_id, suggested_level, template, hardware, target_metric, semantic_category, articulation_difficulty, target_phoneme, config) "
            f"VALUES ('{r['atom_id']}', {lvl}, '{r['template']}', '{r['hardware']}', "
            f"'{r['target_metric']}', '{cat}', '{diff}', '{ph}', '{cfg_json}'::jsonb) "
            "ON CONFLICT (atom_id) DO UPDATE SET "
            "suggested_level = EXCLUDED.suggested_level, "
            "template = EXCLUDED.template, "
            "hardware = EXCLUDED.hardware, "
            "target_metric = EXCLUDED.target_metric, "
            "semantic_category = EXCLUDED.semantic_category, "
            "articulation_difficulty = EXCLUDED.articulation_difficulty, "
            "target_phoneme = EXCLUDED.target_phoneme, "
            "config = EXCLUDED.config;"
        )
    SEED_SQL_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    atoms = build_atoms()
    minigames = build_minigames()
    all_records = atoms + minigames
    CATALOG_PATH.write_text(
        json.dumps({"atoms": atoms, "minigames": minigames}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    write_seed_sql(all_records)
    print(f"Generated {len(atoms)} clinical atoms + {len(minigames)} minigames.")


if __name__ == "__main__":
    main()
