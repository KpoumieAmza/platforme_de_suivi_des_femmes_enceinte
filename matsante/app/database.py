"""
Connexion a la base de donnees.
Par defaut : SQLite local (fichier unique, zero configuration, ideal pour developper
et pour un premier pilote a tres petite echelle).

Pour passer sur Supabase (PostgreSQL gratuit) plus tard, il suffira de remplacer
DATABASE_URL par l'URL de connexion Supabase, ex:
    postgresql://user:password@host:5432/postgres
Aucun autre fichier n'a besoin de changer.
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./matsante.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def init_db():
    from . import models  # noqa: F401 - assure que les modeles sont enregistres
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
