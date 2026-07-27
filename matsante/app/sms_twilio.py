"""
Envoi de VRAIS SMS via Twilio (compte d'essai gratuit).

Contrairement a sms_simulator.py, ce module envoie reellement le SMS sur un
telephone. En compte d'essai Twilio, cela ne fonctionne que vers un numero
que tu as toi-meme verifie dans la console Twilio -- ideal pour tester avec
ton propre numero avant de brancher la vraie passerelle du centre.

Configuration requise (variables d'environnement, jamais en dur dans le code) :
    TWILIO_ACCOUNT_SID     -> depuis la console Twilio
    TWILIO_AUTH_TOKEN      -> depuis la console Twilio
    TWILIO_FROM_NUMBER     -> le numero Twilio gratuit qu'on t'attribue a l'essai (SMS classique)
    TWILIO_WHATSAPP_FROM   -> optionnel, le numero du Sandbox WhatsApp (ex: +14155238886),
                              utilise automatiquement quand le destinataire commence par "whatsapp:"

Exemple (Linux/Mac) :
    export TWILIO_ACCOUNT_SID="ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
    export TWILIO_AUTH_TOKEN="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
    export TWILIO_FROM_NUMBER="+1xxxxxxxxxx"
    export TWILIO_WHATSAPP_FROM="+14155238886"

Exemple (Windows PowerShell) :
    $env:TWILIO_ACCOUNT_SID="ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
    $env:TWILIO_AUTH_TOKEN="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
    $env:TWILIO_FROM_NUMBER="+1xxxxxxxxxx"
    $env:TWILIO_WHATSAPP_FROM="+14155238886"
"""
import os
from datetime import datetime
from pathlib import Path

LOG_PATH = Path(__file__).parent.parent / "sms_log.txt"


def envoyer_sms(destinataire: str, message: str, type_sms: str = "info") -> bool:
    """
    Meme signature que sms_simulator.envoyer_sms(), pour pouvoir remplacer
    l'un par l'autre sans changer le reste du code (main.py, demo.py).

    Si destinataire commence par "whatsapp:", le message part via le Sandbox
    WhatsApp de Twilio plutot que par SMS classique.
    """
    from twilio.rest import Client
    from twilio.base.exceptions import TwilioRestException

    account_sid = os.environ.get("TWILIO_ACCOUNT_SID")
    auth_token = os.environ.get("TWILIO_AUTH_TOKEN")

    via_whatsapp = destinataire.startswith("whatsapp:")
    if via_whatsapp:
        numero_whatsapp = os.environ.get("TWILIO_WHATSAPP_FROM", "+14155238886")
        from_number = f"whatsapp:{numero_whatsapp}"
    else:
        from_number = os.environ.get("TWILIO_FROM_NUMBER")

    if not all([account_sid, auth_token, from_number]):
        raise RuntimeError(
            "Variables Twilio manquantes. Definis TWILIO_ACCOUNT_SID, "
            "TWILIO_AUTH_TOKEN et TWILIO_FROM_NUMBER (ou TWILIO_WHATSAPP_FROM) "
            "avant de lancer le script."
        )

    horodatage = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    client = Client(account_sid, auth_token)

    try:
        client.messages.create(body=message, from_=from_number, to=destinataire)
        succes = True
        statut = "ENVOYE"
    except TwilioRestException as e:
        succes = False
        statut = f"ECHEC ({e.msg})"

    ligne = f"[{horodatage}] [{type_sms.upper()}] [{statut}] -> {destinataire} : {message}"
    print(ligne)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(ligne + "\n")

    return succes
