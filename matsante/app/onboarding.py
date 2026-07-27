"""
Gestion du premier contact / auto-inscription par SMS ou WhatsApp.

Principe : une patiente inconnue qui ecrit pour la premiere fois recoit un
modele exact a recopier pour s'inscrire elle-meme. Des qu'elle envoie un
message qui y ressemble -- meme incomplet ou mal orthographie -- elle est
enregistree automatiquement -- visible immediatement sur le tableau de bord
-- et recoit en retour le modele pour signaler un symptome plus tard.

La detection est volontairement tolerante : en usage reel, une patiente ne
tapera pas forcement "INSCRIPTION" a la lettre pres. On considere qu'un
message provenant d'un numero inconnu et contenant une date valide est tres
probablement une tentative d'inscription, meme sans le mot-cle.
"""
import re
import unicodedata
from datetime import date
from dataclasses import dataclass


# Variantes/fautes courantes du mot-cle, reconnues meme en debut de mot
MOTS_CLES_INSCRIPTION = [
    "inscription", "inscript", "inscrire", "inscris",
    "incription", "insciption", "inscripsion",
    "enregistrement", "enregistrer", "enregistre",
]

MESSAGE_PREMIER_CONTACT = (
    "Bienvenue au service de suivi de grossesse.\n"
    "Qu'est-ce qui vous amene ? Pour commencer, quel est votre nom complet ?"
)

MESSAGE_DEMANDE_DATE = (
    "Merci {prenom}. Quelle est la date de vos dernieres regles ?\n"
    "Repondez au format JJ/MM/AAAA (exemple : 01/12/2025)."
)

MESSAGE_DEMANDE_CONTACT = (
    "Merci. Avez-vous un proche de confiance a prevenir en cas d'urgence "
    "(mari, mere, soeur...) ?\n\n"
    "Si oui, envoyez son numero de telephone. Sinon, repondez NON."
)

MESSAGE_DATE_INVALIDE = (
    "Je n'ai pas reconnu de date valide. Merci d'envoyer uniquement la date "
    "de vos dernieres regles au format JJ/MM/AAAA (exemple : 01/12/2025)."
)

MESSAGE_FORMAT_INVALIDE = (
    "Il manque une information pour vous inscrire. Merci d'envoyer votre nom "
    "complet ET la date de vos dernieres regles (JJ/MM/AAAA) dans le meme message.\n\n"
    "Exemple : INSCRIPTION Amina Traore 01/12/2025"
)


def _normaliser(texte: str) -> str:
    texte = texte.lower().strip()
    texte = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in texte if not unicodedata.combining(c))


_REGEX_DATE = re.compile(r"(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{4})")
# Capture toute variante/prefixe du mot-cle (inscri..., enregistr...) pour la
# retirer du nom extrait, meme abregee ou mal orthographiee au milieu.
_REGEX_MOT_CLE = re.compile(r"\b\w*(?:inscri\w*|enregistr\w*)\b", flags=re.IGNORECASE)


def est_tentative_inscription(texte: str) -> bool:
    """
    Vrai si le message ressemble a une tentative d'inscription : soit il
    contient une date exploitable (signal fort, meme sans mot-cle), soit il
    commence par une variante reconnue du mot-cle (meme sans date, pour
    guider la patiente vers le bon format plutot que de la laisser bloquee).
    """
    texte_normalise = _normaliser(texte)
    contient_date = bool(_REGEX_DATE.search(texte))
    commence_par_mot_cle = any(
        texte_normalise.startswith(_normaliser(mc)) for mc in MOTS_CLES_INSCRIPTION
    )
    return contient_date or commence_par_mot_cle


@dataclass
class DonneesInscription:
    nom: str
    date_dernieres_regles: date


def parser_inscription(texte: str) -> DonneesInscription:
    """
    Extrait le nom et la date depuis un message d'inscription, avec ou sans
    le mot-cle, par exemple :
    'INSCRIPTION Amina Traore 01/12/2025'  ou  'Amina Traore 01/12/2025'
    Leve ValueError si le format n'est pas exploitable.
    """
    match_date = _REGEX_DATE.search(texte)
    if not match_date:
        raise ValueError("Date introuvable ou mal formatee.")

    jour, mois, annee = (int(x) for x in match_date.groups())
    try:
        date_regles = date(annee, mois, jour)
    except ValueError:
        raise ValueError("Date invalide (verifiez jour/mois/annee).")

    if date_regles > date.today():
        raise ValueError("La date des dernieres regles ne peut pas etre dans le futur.")

    # Le nom = tout le texte autour de la date, une fois le mot-cle retire
    reste = texte[:match_date.start()] + " " + texte[match_date.end():]
    nom = _REGEX_MOT_CLE.sub("", reste).strip()
    nom = re.sub(r"[^\w\séèêëàâäôöùûüïîç\-]", " ", nom, flags=re.UNICODE)
    nom = re.sub(r"\s+", " ", nom).strip()

    if not nom:
        raise ValueError("Nom introuvable.")

    return DonneesInscription(nom=nom.title(), date_dernieres_regles=date_regles)


def message_bienvenue(nom_patiente: str, contact_enregistre: bool = False) -> str:
    """Message envoye juste apres une inscription reussie."""
    prenom = nom_patiente.split(" ")[0]
    ligne_contact = (
        "\n\nVotre contact de confiance sera aussi prevenu en cas d'urgence."
        if contact_enregistre else ""
    )
    return (
        f"Bienvenue {prenom} ! Vous etes inscrite au suivi de grossesse."
        f"{ligne_contact}\n\n"
        f"Pour signaler un probleme a tout moment, ecrivez-le simplement en "
        f"un message, par exemple :\n"
        f"- \"je saigne\"\n"
        f"- \"j'ai mal a la tete et je vois flou\"\n"
        f"- \"le bebe ne bouge plus\"\n\n"
        f"Vous recevrez une reponse immediate, et le centre de sante sera "
        f"alerte automatiquement si necessaire."
    )


_REGEX_TELEPHONE = re.compile(r"(\+?\d[\d\s\-\.]{6,14}\d)")
_REPONSES_NEGATIVES = ["non", "no", "aucun", "aucune", "rien", "pas de contact", "nn", "n"]


def est_reponse_negative(texte: str) -> bool:
    """Vrai si la patiente indique ne pas vouloir donner de contact de confiance."""
    return _normaliser(texte).rstrip("!.? ") in _REPONSES_NEGATIVES


def extraire_numero_contact(texte: str) -> str | None:
    """Extrait un numero de telephone d'un message, ou None si aucun trouve."""
    match = _REGEX_TELEPHONE.search(texte)
    if not match:
        return None
    numero = re.sub(r"[\s\-\.]", "", match.group(1))
    return numero


def nettoyer_nom(texte: str) -> str:
    """
    Nettoie une reponse censee etre un nom (etape 'attente_nom' de la
    conversation) : retire la ponctuation superflue, met en forme.
    """
    nom = _REGEX_MOT_CLE.sub("", texte)
    nom = re.sub(r"[^\w\séèêëàâäôöùûüïîç\-]", " ", nom, flags=re.UNICODE)
    nom = re.sub(r"\s+", " ", nom).strip()
    return nom.title()


def parser_date_seule(texte: str) -> date:
    """
    Extrait uniquement une date depuis un message (etape 'attente_date' de
    la conversation, ou la patiente n'envoie normalement que la date).
    Leve ValueError si aucune date valide n'est trouvee.
    """
    match_date = _REGEX_DATE.search(texte)
    if not match_date:
        raise ValueError("Date introuvable ou mal formatee.")

    jour, mois, annee = (int(x) for x in match_date.groups())
    try:
        date_regles = date(annee, mois, jour)
    except ValueError:
        raise ValueError("Date invalide (verifiez jour/mois/annee).")

    if date_regles > date.today():
        raise ValueError("La date des dernieres regles ne peut pas etre dans le futur.")

    return date_regles


# Salutations courantes -- une patiente DEJA inscrite qui dit juste "bonjour"
# ne doit pas recevoir le message "symptome non compris", mais un accueil
# personnalise qui l'invite a decrire ce qui l'amene.
_SALUTATIONS = [
    "bonjour", "bonsoir", "salut", "coucou", "hello", "hi", "bjr", "bsr",
    "slt", "cc", "allo", "allô", "hey", "bonne nuit",
]


def est_salutation(texte: str) -> bool:
    """Vrai si le message est juste une salutation, sans autre contenu significatif."""
    texte_normalise = _normaliser(texte).rstrip("!.? ")
    return texte_normalise in [_normaliser(s) for s in _SALUTATIONS]


def message_retour(nom_patiente: str) -> str:
    """Accueil personnalise pour une patiente deja inscrite qui reprend contact."""
    prenom = nom_patiente.split(" ")[0]
    return (
        f"Vous etes de retour {prenom} ! Comment pouvons-nous vous aider "
        f"aujourd'hui ?\n\n"
        f"Decrivez simplement ce que vous ressentez (par exemple \"je saigne\" "
        f"ou \"j'ai mal a la tete\"), ou dites-nous si tout va bien."
    )
