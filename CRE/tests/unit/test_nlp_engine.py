import pytest
from src.services.nlp_engine import NLPEngine


@pytest.fixture(scope="module")
def nlp_engine():
    return NLPEngine()


def test_nlp_empty_utterances(nlp_engine):
    assert nlp_engine.calculate_lme([]) == 0.0
    assert nlp_engine.calculate_rtl([]) == 0.0
    assert nlp_engine.calculate_lme(["", "   "]) == 0.0
    assert nlp_engine.calculate_rtl(["", "   "]) == 0.0


def test_nlp_single_word_utterances(nlp_engine):
    utterances = ["pato", "casa"]
    lme = nlp_engine.calculate_lme(utterances)
    rtl = nlp_engine.calculate_rtl(utterances)
    assert lme == 1.0
    assert rtl == 1.0


def test_nlp_telegraphic_level_2_utterances(nlp_engine):
    utterances = [
        "el pato amarillo",
        "la vaca come pasto",
    ]
    # Utterance 1: 3 tokens (el, pato, amarillo)
    # Utterance 2: 4 tokens (la, vaca, come, pasto)
    # Total tokens = 7 / 2 utterances = 3.5
    lme = nlp_engine.calculate_lme(utterances)
    assert lme == 3.5

    rtl = nlp_engine.calculate_rtl(utterances)
    # In Spanish, definite article "la" shares the canonical lemma "el"
    # Unique lemmas: {'el', 'pato', 'amarillo', 'vaca', 'comer', 'pasto'} (6 types / 7 tokens = 0.86)
    assert rtl == 0.86


def test_nlp_completely_distinct_lemmas_max_rtl(nlp_engine):
    # Utterances where each token has a distinct lemma
    utterances = [
        "un pato amarillo",
        "la vaca come pasto",
    ]
    rtl = nlp_engine.calculate_rtl(utterances)
    # 7 unique lemmas: uno, pato, amarillo, el, vaca, comer, pasto (7/7 = 1.0)
    assert rtl == 1.0


def test_nlp_repetitive_tokens_low_rtl(nlp_engine):
    # Same word repeated multiple times should decrease Type-Token Ratio
    utterances = ["perro perro perro perro"]
    lme = nlp_engine.calculate_lme(utterances)
    rtl = nlp_engine.calculate_rtl(utterances)

    assert lme == 4.0
    # 1 unique lemma / 4 tokens = 0.25
    assert rtl == 0.25


def test_nlp_ignores_punctuation_and_symbols(nlp_engine):
    utterances = ["¡Hola, Mateo! ¿Qué tal?"]
    analysis = nlp_engine.analyze_speech(utterances)
    assert analysis["total_utterances"] == 1
    assert analysis["lme"] == 4.0  # hola, mateo, qué, tal
    assert analysis["rtl"] == 1.0
