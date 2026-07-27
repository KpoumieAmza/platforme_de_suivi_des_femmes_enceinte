"""
Script de demonstration : rejoue les scenarios cles du systeme sans avoir besoin
de lancer le serveur API. Utile pour tester rapidement ou presenter le fonctionnement
au centre de sante partenaire.

Lancer avec : python demo.py
"""
from datetime import date, timedelta

import os

from app.database import init_db, SessionLocal
from app.models import Patiente, SymptomeDeclare, Alerte
from app.rules_engine import MoteurRegles

# Bascule entre SMS simule (par defaut), vrai SMS via Twilio, ou via le
# telephone Android (SMS Gateway for Android).
_SMS_MODE = os.environ.get("SMS_MODE")
if _SMS_MODE == "reel":
    from app.sms_twilio import envoyer_sms
    print(">>> Mode SMS REEL active (Twilio)\n")
elif _SMS_MODE == "android":
    from app.sms_android_gateway import envoyer_sms
    print(">>> Mode SMS REEL active (SMS Gateway for Android)\n")
else:
    from app.sms_simulator import envoyer_sms
    print(">>> Mode SMS SIMULE (console uniquement). Pour du vrai SMS : export SMS_MODE=reel\n")

# En mode reel, Twilio (compte d'essai) n'autorise l'envoi que vers UN numero
# verifie. Utilise donc TON numero pour les deux roles (patiente ET centre) :
# tu recevras les deux types de message sur ton propre telephone.
NUMERO_CENTRE_SANTE = os.environ.get("NUMERO_CENTRE_SANTE", "+000000000")
NUMERO_PATIENTE_TEST = os.environ.get("NUMERO_PATIENTE_TEST", "+237600000001")


def titre(texte):
    print("\n" + "#" * 70)
    print("#  " + texte)
    print("#" * 70)


def traiter_symptome(db, moteur, patiente, message_symptome):
    evaluation = moteur.evaluer(message_symptome)

    symptome = SymptomeDeclare(
        patiente_id=patiente.id,
        texte_original=message_symptome,
        regle_id=evaluation.regle_id,
        niveau_risque=evaluation.niveau_risque,
    )
    db.add(symptome)
    db.commit()
    db.refresh(symptome)

    envoyer_sms(patiente.numero_telephone, evaluation.message_patiente, type_sms="info")

    if evaluation.alerte_centre:
        contenu_alerte = (
            f"ALERTE - {evaluation.libelle}\n"
            f"Patiente: {patiente.nom} ({patiente.numero_telephone})\n"
            f"Semaines de grossesse: {patiente.semaines_grossesse()}\n"
            f"Symptome declare: \"{message_symptome}\""
        )
        envoyer_sms(NUMERO_CENTRE_SANTE, contenu_alerte, type_sms="alerte")
        db.add(Alerte(
            patiente_id=patiente.id, symptome_id=symptome.id,
            libelle=evaluation.libelle, envoyee_avec_succes=True,
            contenu_sms=contenu_alerte,
        ))
        db.commit()

    print(f">>> Niveau de risque detecte : {evaluation.niveau_risque.upper()}")


def main():
    init_db()
    db = SessionLocal()
    moteur = MoteurRegles()

    # Nettoyage pour rejouer la demo proprement a chaque execution
    db.query(Alerte).delete()
    db.query(SymptomeDeclare).delete()
    db.query(Patiente).delete()
    db.commit()

    titre("SCENARIO 1 - Inscription d'une nouvelle patiente")
    patiente = Patiente(
        nom="Amina T.",
        numero_telephone=NUMERO_PATIENTE_TEST,
        date_dernieres_regles=date.today() - timedelta(weeks=30),
    )
    db.add(patiente)
    db.commit()
    db.refresh(patiente)
    envoyer_sms(
        patiente.numero_telephone,
        f"Bienvenue {patiente.nom}. Vous etes inscrite au suivi de grossesse.",
        type_sms="info",
    )
    print(f">>> Semaines de grossesse calculees : {patiente.semaines_grossesse()}")

    titre("SCENARIO 2 - Symptome grave -> alerte immediate au centre")
    traiter_symptome(db, moteur, patiente, "Bonjour, je saigne depuis ce matin j'ai peur")

    titre("SCENARIO 3 - Symptome moyen -> conseil + relance prevue")
    traiter_symptome(db, moteur, patiente, "J'ai un peu de fievre depuis hier")

    titre("SCENARIO 4 - Symptome leger -> conseil simple, pas d'alerte")
    traiter_symptome(db, moteur, patiente, "J'ai mal au ventre mais ca tire un peu seulement")

    titre("SCENARIO 5 - Message non reconnu -> reponse prudente par defaut")
    traiter_symptome(db, moteur, patiente, "Je ne me sens pas bien je sais pas pourquoi")

    titre("SCENARIO 6 - Rappel automatique de consultation prenatale")
    calendrier = moteur.calendrier_consultations()
    semaine_actuelle = patiente.semaines_grossesse()
    if semaine_actuelle in calendrier:
        envoyer_sms(
            patiente.numero_telephone,
            f"Vous etes a {semaine_actuelle} semaines. C'est le moment de votre consultation prenatale.",
            type_sms="info",
        )
    else:
        print(f">>> Semaine {semaine_actuelle} : pas d'echeance de consultation aujourd'hui "
              f"(prochaines echeances : {calendrier})")

    titre("RESUME")
    nb_alertes = db.query(Alerte).count()
    nb_symptomes = db.query(SymptomeDeclare).count()
    print(f">>> {nb_symptomes} symptomes traites, {nb_alertes} alerte(s) envoyee(s) au centre.")
    print(">>> Journal complet des SMS (simules) disponible dans sms_log.txt")

    db.close()


if __name__ == "__main__":
    main()
