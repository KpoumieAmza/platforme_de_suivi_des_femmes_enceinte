"""
Test rapide : envoie UN vrai SMS a ton numero pour verifier que Twilio est
bien configure, avant de lancer une demo complete.

Lancer avec :
    python test_sms_reel.py +237600000000

(remplace par ton numero au format international, ex: +237... / +33... / +1...)
"""
import sys
from app.sms_twilio import envoyer_sms

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage : python test_sms_reel.py +numero_international")
        sys.exit(1)

    numero = sys.argv[1]
    ok = envoyer_sms(
        numero,
        "Test du systeme d'alerte sante maternelle. Si tu recois ce message, tout fonctionne !",
        type_sms="info",
    )
    print("Envoi reussi !" if ok else "Echec de l'envoi -- verifie tes identifiants Twilio et que le numero est bien verifie dans la console.")
