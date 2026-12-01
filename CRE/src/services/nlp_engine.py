import logging
from typing import Any, Dict, List, Tuple
import spacy

logger = logging.getLogger("nlp_engine")


class NLPEngine:
    _nlp = None

    def __init__(self, model_name: str = "es_core_news_md"):
        self.model_name = model_name
        self.nlp = self._get_model(model_name)

    @classmethod
    def _get_model(cls, model_name: str):
        if cls._nlp is None:
            try:
                logger.info("Loading spaCy model: %s", model_name)
                cls._nlp = spacy.load(model_name)
            except Exception as e:
                logger.warning("Could not load %s (%s). Falling back to basic Spanish pipeline", model_name, str(e))
                try:
                    cls._nlp = spacy.load("es_core_news_sm")
                except Exception:
                    cls._nlp = spacy.blank("es")
        return cls._nlp

    def _extract_words_and_lemmas(self, utterances: List[str]) -> Tuple[List[str], int, List[str]]:
        valid_utterances = [u.strip() for u in utterances if u and u.strip()]
        if not valid_utterances:
            return [], 0, []

        total_words = 0
        all_lemmas: List[str] = []

        for text in valid_utterances:
            doc = self.nlp(text)
            for token in doc:
                if not token.is_punct and not token.is_space and token.pos_ != "SYM":
                    total_words += 1
                    lemma = (token.lemma_ or token.text).strip().lower()
                    if lemma:
                        all_lemmas.append(lemma)

        return valid_utterances, total_words, all_lemmas

    def calculate_lme(self, utterances: List[str]) -> float:
        """
        Calculates Longitud Media del Enunciado (LME / Mean Length of Utterance).
        Formula: Total valid words/morphemes / Total emitted utterances.
        """
        valid_utterances, total_words, _ = self._extract_words_and_lemmas(utterances)
        if not valid_utterances:
            return 0.0
        lme = total_words / len(valid_utterances)
        return round(float(lme), 2)

    def calculate_rtl(self, utterances: List[str]) -> float:
        """
        Calculates Riqueza / Diversidad Lexica (RTL / Type-Token Ratio).
        Formula: Unique lemmas (Types) / Total words (Tokens).
        Scale: 0.0 to 1.0.
        """
        _, total_tokens, all_lemmas = self._extract_words_and_lemmas(utterances)
        if total_tokens == 0 or not all_lemmas:
            return 0.0
        unique_types = len(set(all_lemmas))
        rtl = unique_types / total_tokens
        return round(float(rtl), 2)

    def analyze_speech(self, utterances: List[str]) -> Dict[str, Any]:
        """
        Single-pass structural linguistic evaluation of transcribed voice utterances.
        """
        valid_utterances, total_words, all_lemmas = self._extract_words_and_lemmas(utterances)
        if not valid_utterances:
            return {
                "lme": 0.0,
                "rtl": 0.0,
                "total_utterances": 0,
                "utterances": [],
            }

        lme = round(float(total_words / len(valid_utterances)), 2)
        rtl = (
            round(float(len(set(all_lemmas)) / total_words), 2)
            if total_words > 0 and all_lemmas
            else 0.0
        )

        return {
            "lme": lme,
            "rtl": rtl,
            "total_utterances": len(valid_utterances),
            "utterances": valid_utterances,
        }
