"""
Envoi de VRAIS SMS via "SMS Gateway for Android" (app open source, gratuite),
en mode Cloud -- ton telephone (avec sa carte SIM normale, ex: MTN/Orange
Cameroun) devient la passerelle d'envoi, sans les limitations du sandbox
WhatsApp Twilio (pas de "join" requis, n'importe quel numero peut ecrire).

C'est aussi exactement la meme methode prevue pour le vrai pilote avec le
centre de sante : leur telephone dedie tournera avec la meme app.

Installation (5 minutes) :
    1. Installe l'app "SMS Gateway for Android" sur un telephone Android
       avec une carte SIM active (ex: ton telephone).
       https://sms-gate.app/  (ou recherche "SMS Gateway for Android" sur le Play Store)
    2. Dans l'app, active le mode "Cloud Server" (pas "Local Server").
    3. Note le nom d'utilisateur et le mot de passe generes dans l'app.

Configuration requise (variables d'environnement) :
    SMSGATE_USERNAME   -> identifiant affiche dans l'app
    SMSGATE_PASSWORD   -> mot de passe affiche dans l'app

Exemple (PowerShell) :
    $env:SMSGATE_USERNAME="xxxxxxxx"
    $env:SMSGATE_PASSWORD="xxxxxxxx"
"""
import os
from datetime import datetime
from pathlib import Path

LOG_PATH = Path(__file__).parent.parent / "sms_log.txt"
API_URL = "https://api.sms-gate.app/3rdparty/v1/messages"


def envoyer_sms(destinataire: str, message: str, type_sms: str = "info") -> bool:
    """
    Meme signature que sms_simulator.envoyer_sms() et sms_twilio.envoyer_sms(),
    pour pouvoir remplacer l'un par l'autre sans changer le reste du code.
    """
    import requests

    username = os.environ.get("SMSGATE_USERNAME")
    password = os.environ.get("SMSGATE_PASSWORD")

    if not all([username, password]):
        raise RuntimeError(
            "Variables SMS Gateway manquantes. Definis SMSGATE_USERNAME et "
            "SMSGATE_PASSWORD (voir app SMS Gateway for Android) avant de lancer le script."
        )

    horodatage = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        r = requests.post(
            API_URL,
            auth=(username, password),
            json={"textMessage": {"text": message}, "phoneNumbers": [destinataire]},
            timeout=10,
        )
        succes = r.status_code in (200, 201, 202)
        statut = "ENVOYE" if succes else f"ECHEC (HTTP {r.status_code}: {r.text[:200]})"
    except requests.RequestException as e:
        succes = False
        statut = f"ECHEC ({e})"

    ligne = f"[{horodatage}] [{type_sms.upper()}] [{statut}] -> {destinataire} : {message}"
    print(ligne)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(ligne + "\n")

    return succes
