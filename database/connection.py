import os
import streamlit as st
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

Base = declarative_base()

def get_database_url() -> str:
    # 1. Prioridade: variável de ambiente ou Streamlit Secrets (PostgreSQL persistente na nuvem)
    if "DATABASE_URL" in os.environ:
        url = os.environ["DATABASE_URL"]
    else:
        try:
            url = st.secrets.get("DATABASE_URL", "")
        except Exception:
            url = ""

    if url:
        # Ajuste padrão para URLs estilo postgres:// (Heroku/Supabase/Neon)
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        return url

    # 2. Fallback local: SQLite na pasta data/
    os.makedirs("data", exist_ok=True)
    return "sqlite:///data/crm_imobiliario.db"

DATABASE_URL = get_database_url()

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        return db
    except Exception:
        db.close()
        raise
    