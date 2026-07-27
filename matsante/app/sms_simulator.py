"""
Simulateur de passerelle SMS.

Pour l'instant, "envoyer un SMS" = afficher le message dans la console
(et le logger dans sms_log.txt). Cela permet de developper et tester tout
le parcours patiente SANS avoir encore le smartphone Android + SIM Gateway
du centre partenaire.

Plus tard, il suffira de remplacer le contenu de la fonction envoyer_sms()
par un appel HTTP vers l'API du SMS Gateway for Android, sans rien changer
au reste de l'application (rules_engine, models, main.py restent identiques).
"""
from datetime import datetime
from pathlib import Path

LOG_PATH = Path(__file__).parent.parent / "sms_log.txt"


def envoyer_sms(destinataire: str, message: str, type_sms: str = "info") -> bool:
    """
    Simule l'envoi d'un SMS. Retourne True si "l'envoi" a reussi.
    type_sms: 'info' (reponse a la patiente) ou 'alerte' (vers le centre de sante)
    """
    horodatage = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ligne = f"[{horodatage}] [{type_sms.upper()}] -> {destinataire} : {message}"

    print("\n" + "=" * 70)
    print(ligne)
    print("=" * 70)

    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(ligne + "\n")

    return True
