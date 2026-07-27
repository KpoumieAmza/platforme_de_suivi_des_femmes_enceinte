"""
Modeles de donnees du systeme.
Utilise SQLAlchemy avec SQLite pour le developpement local (zero configuration).
En production/pilote, la meme base peut pointer vers Supabase (PostgreSQL gratuit)
en changeant simplement l'URL de connexion dans database.py.
"""
from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Date, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from .database import Base


class Patiente(Base):
    __tablename__ = "patientes"

    id = Column(Integer, primary_key=True, index=True)
    nom = Column(String, nullable=False)
    numero_telephone = Column(String, unique=True, nullable=False, index=True)
    date_dernieres_regles = Column(Date, nullable=False)
    date_inscription = Column(DateTime, default=datetime.utcnow)
    centre_id = Column(String, default="centre_pilote")
    contact_confiance = Column(String, nullable=True)  # numero d'un proche a alerter en cas d'urgence

    symptomes = relationship("SymptomeDeclare", back_populates="patiente")
    alertes = relationship("Alerte", back_populates="patiente")

    def semaines_grossesse(self, aujourdhui: date = None) -> int:
        """Calcule les semaines de grossesse a partir de la date des dernieres regles (DDR)."""
        aujourdhui = aujourdhui or date.today()
        jours = (aujourdhui - self.date_dernieres_regles).days
        return max(jours // 7, 0)


class SymptomeDeclare(Base):
    __tablename__ = "symptomes_declares"

    id = Column(Integer, primary_key=True, index=True)
    patiente_id = Column(Integer, ForeignKey("patientes.id"), nullable=False)
    texte_original = Column(String, nullable=False)
    regle_id = Column(String, nullable=True)       # id de la regle declenchee, ou None si non reconnu
    niveau_risque = Column(String, nullable=False)  # eleve / moyen / faible / indetermine / routine
    date_declaration = Column(DateTime, default=datetime.utcnow)

    patiente = relationship("Patiente", back_populates="symptomes")


class Alerte(Base):
    __tablename__ = "alertes"

    id = Column(Integer, primary_key=True, index=True)
    patiente_id = Column(Integer, ForeignKey("patientes.id"), nullable=False)
    symptome_id = Column(Integer, ForeignKey("symptomes_declares.id"), nullable=True)
    libelle = Column(String, nullable=False)
    date_envoi = Column(DateTime, default=datetime.utcnow)
    envoyee_avec_succes = Column(Boolean, default=False)
    contenu_sms = Column(String, nullable=False)

    patiente = relationship("Patiente", back_populates="alertes")


class EtatConversation(Base):
    """
    Suivi d'une inscription en cours, etape par etape, pour un numero pas
    encore enregistre comme patiente. Permet une conversation naturelle
    (une question a la fois) plutot que d'exiger un message tout-en-un.
    Supprime automatiquement une fois l'inscription terminee.
    """
    __tablename__ = "etats_conversation"

    numero_telephone = Column(String, primary_key=True)
    etape = Column(String, nullable=False)          # "attente_nom", "attente_date" ou "attente_contact"
    nom_temporaire = Column(String, nullable=True)
    date_regles_temporaire = Column(Date, nullable=True)
    date_maj = Column(DateTime, default=datetime.utcnow)
