"""
API principale du systeme d'alerte et d'orientation sante maternelle.

Deux points d'entree cles :
  - POST /patientes         : inscrire une nouvelle patiente
  - POST /sms/entrant       : simule la reception d'un SMS de symptome
                               (c'est ce endpoint que la passerelle SMS reelle
                               appellera plus tard, sans rien changer ici)

Lancer avec : uvicorn app.main:app --reload
Documentation interactive auto-generee : http://127.0.0.1:8000/docs
"""
from datetime import date, datetime, timedelta

import os

from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .database import init_db, get_db
from .models import Patiente, SymptomeDeclare, Alerte, EtatConversation
from .rules_engine import MoteurRegles
from . import onboarding

# Bascule entre SMS simule (par defaut), vrai SMS via Twilio, ou vrai SMS via
# le telephone Android (SMS Gateway for Android).
# export SMS_MODE=reel     -> Twilio
# export SMS_MODE=android  -> SMS Gateway for Android (ton telephone / celui du centre)
_SMS_MODE = os.environ.get("SMS_MODE")
if _SMS_MODE == "reel":
    from .sms_twilio import envoyer_sms
elif _SMS_MODE == "android":
    from .sms_android_gateway import envoyer_sms
else:
    from .sms_simulator import envoyer_sms

NUMERO_CENTRE_SANTE = os.environ.get("NUMERO_CENTRE_SANTE", "+000000000")

app = FastAPI(title="Systeme d'Alerte Sante Maternelle")

# Autorise le tableau de bord (ouvert en fichier local ou sur un autre port)
# a interroger l'API depuis le navigateur.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent.parent / "static"
if STATIC_DIR.exists():
    app.mount("/dashboard", StaticFiles(directory=STATIC_DIR, html=True), name="dashboard")

moteur = MoteurRegles()


@app.on_event("startup")
def on_startup():
    init_db()


# ---------- Schemas d'entree/sortie ----------

class InscriptionPatiente(BaseModel):
    nom: str
    numero_telephone: str
    date_dernieres_regles: date
    contact_confiance: str | None = None


class SmsEntrant(BaseModel):
    numero_telephone: str
    message: str


# ---------- Inscription ----------

@app.post("/patientes")
def inscrire_patiente(payload: InscriptionPatiente, db: Session = Depends(get_db)):
    existante = db.query(Patiente).filter_by(numero_telephone=payload.numero_telephone).first()
    if existante:
        raise HTTPException(status_code=400, detail="Cette patiente est deja inscrite.")

    patiente = Patiente(
        nom=payload.nom,
        numero_telephone=payload.numero_telephone,
        date_dernieres_regles=payload.date_dernieres_regles,
        contact_confiance=payload.contact_confiance,
    )
    db.add(patiente)
    db.commit()
    db.refresh(patiente)

    message = (
        f"Bienvenue {patiente.nom}. Vous etes inscrite au suivi de grossesse. "
        f"Vous recevrez des rappels de consultation et pouvez nous signaler "
        f"tout symptome a tout moment par SMS."
    )
    envoyer_sms(patiente.numero_telephone, message, type_sms="info")

    return {
        "id": patiente.id,
        "nom": patiente.nom,
        "semaines_grossesse": patiente.semaines_grossesse(),
    }


# ---------- Webhook Twilio : reception ET reponse automatique (bidirectionnel) ----------

@app.post("/sms/twilio-webhook")
async def webhook_twilio(request: Request, db: Session = Depends(get_db)):
    """
    URL a coller dans la console Twilio (Phone Numbers -> ton numero ->
    Messaging -> "A message comes in"). Twilio appelle CETTE url automatiquement
    des qu'une patiente envoie un SMS -- pas besoin d'appeler /sms/entrant a la main.

    Twilio envoie les donnees en formulaire (pas en JSON), avec au minimum
    les champs "From" (numero de l'expediteur) et "Body" (texte du message).

    La reponse renvoyee ici (au format TwiML/XML) est envoyee automatiquement
    par Twilio a la patiente -- c'est ce qui rend l'echange bidirectionnel.
    """
    from twilio.twiml.messaging_response import MessagingResponse

    form = await request.form()
    numero_brut = form.get("From", "")
    # Twilio ajoute le prefixe "whatsapp:" devant le numero quand ca vient de
    # WhatsApp (ex: "whatsapp:+237692670571"). On l'enleve pour retrouver la
    # patiente, qui est enregistree avec son numero "normal" dans la base.
    numero = numero_brut.replace("whatsapp:", "").strip()
    message_texte = form.get("Body", "")

    # On repond sur le meme canal que celui utilise par la patiente (SMS ou WhatsApp)
    prefixe_reponse = "whatsapp:" if numero_brut.startswith("whatsapp:") else ""

    reponse = MessagingResponse()
    patiente = db.query(Patiente).filter_by(numero_telephone=numero).first()

    if not patiente:
        etat = db.query(EtatConversation).filter_by(numero_telephone=numero).first()

        # Raccourci : si le message contient deja tout (nom + date, avec ou
        # sans mot-cle "INSCRIPTION"), on inscrit directement sans passer par
        # les questions une par une -- utile pour ceux qui connaissent deja le format.
        if onboarding.est_tentative_inscription(message_texte) and "/" in message_texte:
            try:
                donnees = onboarding.parser_inscription(message_texte)
                nouvelle_patiente = Patiente(
                    nom=donnees.nom, numero_telephone=numero,
                    date_dernieres_regles=donnees.date_dernieres_regles,
                )
                db.add(nouvelle_patiente)
                if etat:
                    db.delete(etat)
                db.commit()
                db.refresh(nouvelle_patiente)
                reponse.message(onboarding.message_bienvenue(nouvelle_patiente.nom))
                return Response(content=str(reponse), media_type="application/xml")
            except ValueError:
                pass  # on retombe sur la conversation etape par etape ci-dessous

        if etat is None:
            # Tout premier contact : on demande le nom.
            db.add(EtatConversation(numero_telephone=numero, etape="attente_nom"))
            db.commit()
            reponse.message(onboarding.MESSAGE_PREMIER_CONTACT)
            return Response(content=str(reponse), media_type="application/xml")

        if etat.etape == "attente_nom":
            nom = onboarding.nettoyer_nom(message_texte)
            if not nom:
                reponse.message(onboarding.MESSAGE_PREMIER_CONTACT)
                return Response(content=str(reponse), media_type="application/xml")

            etat.nom_temporaire = nom
            etat.etape = "attente_date"
            etat.date_maj = datetime.utcnow()
            db.commit()

            prenom = nom.split(" ")[0]
            reponse.message(onboarding.MESSAGE_DEMANDE_DATE.format(prenom=prenom))
            return Response(content=str(reponse), media_type="application/xml")

        if etat.etape == "attente_date":
            try:
                date_regles = onboarding.parser_date_seule(message_texte)
            except ValueError:
                reponse.message(onboarding.MESSAGE_DATE_INVALIDE)
                return Response(content=str(reponse), media_type="application/xml")

            etat.date_regles_temporaire = date_regles
            etat.etape = "attente_contact"
            etat.date_maj = datetime.utcnow()
            db.commit()

            reponse.message(onboarding.MESSAGE_DEMANDE_CONTACT)
            return Response(content=str(reponse), media_type="application/xml")

        if etat.etape == "attente_contact":
            contact = None
            if not onboarding.est_reponse_negative(message_texte):
                contact = onboarding.extraire_numero_contact(message_texte)
                # Si elle a repondu autre chose qu'un numero ou "NON", on ne bloque
                # pas l'inscription pour autant -- on continue simplement sans contact.

            nouvelle_patiente = Patiente(
                nom=etat.nom_temporaire, numero_telephone=numero,
                date_dernieres_regles=etat.date_regles_temporaire,
                contact_confiance=contact,
            )
            db.add(nouvelle_patiente)
            db.delete(etat)
            db.commit()
            db.refresh(nouvelle_patiente)
            # -> visible immediatement sur /dashboard-data/patientes et donc sur le tableau de bord

            reponse.message(onboarding.message_bienvenue(nouvelle_patiente.nom, contact_enregistre=bool(contact)))
            return Response(content=str(reponse), media_type="application/xml")

    # Une patiente deja connue qui dit juste "bonjour" merite un accueil,
    # pas le message "symptome non compris".
    if onboarding.est_salutation(message_texte):
        reponse.message(onboarding.message_retour(patiente.nom))
        return Response(content=str(reponse), media_type="application/xml")

    evaluation = moteur.evaluer(message_texte)

    symptome = SymptomeDeclare(
        patiente_id=patiente.id,
        texte_original=message_texte,
        regle_id=evaluation.regle_id,
        niveau_risque=evaluation.niveau_risque,
    )
    db.add(symptome)
    db.commit()
    db.refresh(symptome)

    # La reponse a la patiente part via TwiML (automatique, gere par Twilio)
    reponse.message(evaluation.message_patiente)

    # L'alerte au centre part elle via un appel API separe (destinataire different)
    if evaluation.alerte_centre:
        contenu_alerte = (
            f"ALERTE - {evaluation.libelle}\n"
            f"Patiente: {patiente.nom} ({patiente.numero_telephone})\n"
            f"Semaines de grossesse: {patiente.semaines_grossesse()}\n"
            f"Symptome declare: \"{message_texte}\""
        )
        # Meme canal que la patiente pour l'alerte (utile en mode test avec le sandbox WhatsApp)
        destinataire_centre = f"{prefixe_reponse}{NUMERO_CENTRE_SANTE}"
        alerte_envoyee = envoyer_sms(destinataire_centre, contenu_alerte, type_sms="alerte")
        db.add(Alerte(
            patiente_id=patiente.id, symptome_id=symptome.id,
            libelle=evaluation.libelle, envoyee_avec_succes=alerte_envoyee,
            contenu_sms=contenu_alerte,
        ))
        db.commit()

        # Le proche de confiance, s'il y en a un, est prevenu en meme temps que le centre
        if patiente.contact_confiance:
            contenu_contact = (
                f"Bonjour, {patiente.nom} a signale un probleme de sante "
                f"({evaluation.libelle}) via le service de suivi de grossesse. "
                f"Le centre de sante a ete alerte. Merci de la contacter ou de "
                f"l'aider a s'y rendre si possible."
            )
            envoyer_sms(f"{prefixe_reponse}{patiente.contact_confiance}", contenu_contact, type_sms="alerte")

    return Response(content=str(reponse), media_type="application/xml")


# ---------- Reception d'un symptome via API directe (pour tests manuels / demo.py) ----------

@app.post("/sms/entrant")
def recevoir_sms(payload: SmsEntrant, db: Session = Depends(get_db)):
    patiente = db.query(Patiente).filter_by(numero_telephone=payload.numero_telephone).first()
    if not patiente:
        envoyer_sms(
            payload.numero_telephone,
            "Numero non reconnu. Contactez le centre de sante pour vous inscrire au suivi.",
            type_sms="info",
        )
        raise HTTPException(status_code=404, detail="Patiente non trouvee.")

    evaluation = moteur.evaluer(payload.message)

    symptome = SymptomeDeclare(
        patiente_id=patiente.id,
        texte_original=payload.message,
        regle_id=evaluation.regle_id,
        niveau_risque=evaluation.niveau_risque,
    )
    db.add(symptome)
    db.commit()
    db.refresh(symptome)

    # Reponse a la patiente, dans tous les cas
    envoyer_sms(patiente.numero_telephone, evaluation.message_patiente, type_sms="info")

    alerte_envoyee = False
    if evaluation.alerte_centre:
        contenu_alerte = (
            f"ALERTE - {evaluation.libelle}\n"
            f"Patiente: {patiente.nom} ({patiente.numero_telephone})\n"
            f"Semaines de grossesse: {patiente.semaines_grossesse()}\n"
            f"Symptome declare: \"{payload.message}\""
        )
        alerte_envoyee = envoyer_sms(NUMERO_CENTRE_SANTE, contenu_alerte, type_sms="alerte")

        alerte = Alerte(
            patiente_id=patiente.id,
            symptome_id=symptome.id,
            libelle=evaluation.libelle,
            envoyee_avec_succes=alerte_envoyee,
            contenu_sms=contenu_alerte,
        )
        db.add(alerte)
        db.commit()

    return {
        "niveau_risque": evaluation.niveau_risque,
        "libelle": evaluation.libelle,
        "alerte_envoyee_au_centre": alerte_envoyee,
    }


# ---------- Rappels de consultations (a appeler par une tache planifiee quotidienne) ----------

@app.post("/rappels/verifier")
def verifier_rappels(db: Session = Depends(get_db)):
    """
    A appeler une fois par jour (cron). Envoie un rappel aux patientes dont
    la semaine de grossesse actuelle correspond a une echeance du calendrier
    de consultations prenatales.
    """
    calendrier = moteur.calendrier_consultations()
    patientes = db.query(Patiente).all()
    rappels_envoyes = []

    for patiente in patientes:
        semaine_actuelle = patiente.semaines_grossesse()
        if semaine_actuelle in calendrier:
            message = (
                f"Bonjour {patiente.nom}, vous etes a {semaine_actuelle} semaines de grossesse. "
                f"C'est le moment de votre consultation prenatale. "
                f"Merci de vous rendre au centre de sante prochainement."
            )
            envoyer_sms(patiente.numero_telephone, message, type_sms="info")
            rappels_envoyes.append(patiente.numero_telephone)

    return {"rappels_envoyes": rappels_envoyes}


@app.get("/patientes/{patiente_id}/historique")
def historique_patiente(patiente_id: int, db: Session = Depends(get_db)):
    patiente = db.query(Patiente).get(patiente_id)
    if not patiente:
        raise HTTPException(status_code=404, detail="Patiente non trouvee.")

    return {
        "nom": patiente.nom,
        "semaines_grossesse": patiente.semaines_grossesse(),
        "symptomes": [
            {"texte": s.texte_original, "niveau_risque": s.niveau_risque, "date": s.date_declaration}
            for s in patiente.symptomes
        ],
        "alertes": [
            {"libelle": a.libelle, "date": a.date_envoi} for a in patiente.alertes
        ],
    }


# ---------- Donnees pour le tableau de bord du centre de sante ----------

@app.get("/dashboard-data/patientes")
def liste_patientes(db: Session = Depends(get_db)):
    """Toutes les patientes suivies, avec leur dernier niveau de risque connu."""
    patientes = db.query(Patiente).order_by(Patiente.date_inscription.desc()).all()
    resultat = []
    for p in patientes:
        dernier_symptome = (
            db.query(SymptomeDeclare)
            .filter_by(patiente_id=p.id)
            .order_by(SymptomeDeclare.date_declaration.desc())
            .first()
        )
        resultat.append({
            "id": p.id,
            "nom": p.nom,
            "numero_telephone": p.numero_telephone,
            "semaines_grossesse": p.semaines_grossesse(),
            "date_inscription": p.date_inscription,
            "contact_confiance": p.contact_confiance,
            "dernier_niveau_risque": dernier_symptome.niveau_risque if dernier_symptome else "aucun",
            "dernier_symptome_date": dernier_symptome.date_declaration if dernier_symptome else None,
        })
    return resultat


@app.get("/dashboard-data/alertes")
def liste_alertes(db: Session = Depends(get_db)):
    """Toutes les alertes envoyees, les plus recentes en premier."""
    alertes = db.query(Alerte).order_by(Alerte.date_envoi.desc()).all()
    return [
        {
            "id": a.id,
            "libelle": a.libelle,
            "date_envoi": a.date_envoi,
            "envoyee_avec_succes": a.envoyee_avec_succes,
            "patiente_nom": a.patiente.nom,
            "patiente_telephone": a.patiente.numero_telephone,
            "patiente_semaines_grossesse": a.patiente.semaines_grossesse(),
        }
        for a in alertes
    ]


@app.get("/dashboard-data/resume")
def resume_dashboard(db: Session = Depends(get_db)):
    """Chiffres cles affiches en haut du tableau de bord."""
    total_patientes = db.query(Patiente).count()
    total_alertes = db.query(Alerte).count()

    aujourdhui = datetime.utcnow().date()
    alertes_aujourdhui = (
        db.query(Alerte)
        .filter(Alerte.date_envoi >= datetime(aujourdhui.year, aujourdhui.month, aujourdhui.day))
        .count()
    )

    return {
        "total_patientes": total_patientes,
        "total_alertes": total_alertes,
        "alertes_aujourdhui": alertes_aujourdhui,
    }
