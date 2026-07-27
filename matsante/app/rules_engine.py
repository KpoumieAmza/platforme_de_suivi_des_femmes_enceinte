"""
Moteur de regles cliniques.

Principe volontairement simple et transparent (pas de "boite noire" NLP) :
on cherche des mots-cles/expressions dans le message de la patiente et on les
fait correspondre a des regles definies dans decision_tree.json.

Ce choix est deliberer : un professionnel de sante doit pouvoir lire, comprendre
et modifier l'arbre de decision sans toucher au code Python.
"""
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

TREE_PATH = Path(__file__).parent / "decision_tree.json"


def _normaliser(texte: str) -> str:
    """Minuscule + suppression des accents, pour matcher 'fievre' et 'fièvre'."""
    texte = texte.lower().strip()
    texte = unicodedata.normalize("NFKD", texte)
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return texte


@dataclass
class Evaluation:
    regle_id: str | None
    libelle: str
    niveau_risque: str
    message_patiente: str
    alerte_centre: bool
    relance_heures: int | None = None


class MoteurRegles:
    def __init__(self, chemin_arbre: Path = TREE_PATH):
        with open(chemin_arbre, "r", encoding="utf-8") as f:
            self.arbre = json.load(f)

        # Pre-normalise les mots-cles pour un matching rapide et fiable
        self._regles_normalisees = []
        for regle in self.arbre["regles"]:
            mots_cles_norm = [_normaliser(m) for m in regle["mots_cles"]]
            self._regles_normalisees.append((regle, mots_cles_norm))

    def evaluer(self, texte_symptome: str) -> Evaluation:
        texte_norm = _normaliser(texte_symptome)

        for regle, mots_cles_norm in self._regles_normalisees:
            for mot_cle in mots_cles_norm:
                if mot_cle in texte_norm:
                    return Evaluation(
                        regle_id=regle["id"],
                        libelle=regle["libelle"],
                        niveau_risque=regle["niveau_risque"],
                        message_patiente=regle["message_patiente"],
                        alerte_centre=regle["alerte_centre"],
                        relance_heures=regle.get("relance_heures"),
                    )

        # Aucune regle ne correspond -> reponse par defaut, jamais d'alerte silencieuse
        defaut = self.arbre["reponse_par_defaut"]
        return Evaluation(
            regle_id=None,
            libelle="Symptome non reconnu",
            niveau_risque=defaut["niveau_risque"],
            message_patiente=defaut["message_patiente"],
            alerte_centre=defaut["alerte_centre"],
        )

    def calendrier_consultations(self) -> list[int]:
        return self.arbre["calendrier_consultations_semaines"]
