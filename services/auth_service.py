import hashlib
import hmac
import os
import secrets
from typing import Optional, Tuple
import streamlit as st
from sqlalchemy.orm import Session
from database.models import Corretor, HistoricoAtividade, Usuario
from utils.theme import mascarar_email


def gerar_hash_senha(senha: str) -> str:
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), bytes.fromhex(salt), 120_000)
    return f"{salt}${dk.hex()}"


def verificar_senha(senha: str, senha_hash: str) -> bool:
    try:
        salt, hash_armazenado = senha_hash.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), bytes.fromhex(salt), 120_000)
        return hmac.compare_digest(dk.hex(), hash_armazenado)
    except Exception:
        return False


def registrar_auditoria(
    db: Session,
    usuario_id: Optional[int],
    acao: str,
    entidade: str,
    entidade_id: Optional[int] = None,
    detalhes: str = "",
):
    log = HistoricoAtividade(
        usuario_id=usuario_id,
        acao=acao,
        entidade=entidade,
        entidade_id=entidade_id,
        detalhes=detalhes,
    )
    db.add(log)
    db.commit()


def _obter_credenciais_admin() -> Tuple[str, str]:
    email_env = os.environ.get("ADMIN_EMAIL", "")
    senha_env = os.environ.get("ADMIN_PASSWORD", "")
    if not email_env or not senha_env:
        try:
            email_env = st.secrets.get("ADMIN_EMAIL", "admin@imobiliaria.com")
            senha_env = st.secrets.get("ADMIN_PASSWORD", "Admin@123")
        except Exception:
            email_env = "admin@imobiliaria.com"
            senha_env = "Admin@123"
    return email_env.strip().lower(), senha_env


def inicializar_admin_padrao(db: Session):
    existe_admin = db.query(Usuario).first()
    if not existe_admin:
        email_admin, senha_admin = _obter_credenciais_admin()
        admin = Usuario(
            nome="João Henrique (Admin)",
            email=email_admin,
            senha_hash=gerar_hash_senha(senha_admin),
            perfil="ADMINISTRADOR",
            ativo=True,
        )
        db.add(admin)
        db.flush()

        corretor_perfil = Corretor(
            usuario_id=admin.id,
            creci="00000-F",
            especialidade_regiao="Todas as Regiões",
            especialidade_tipo="Geral",
            meta_mensal_vendas=5,
        )
        db.add(corretor_perfil)
        db.commit()
        registrar_auditoria(db, admin.id, "INIT_SISTEMA", "Usuario", admin.id, "Conta administrativa inicializada.")


def cadastrar_primeiro_acesso(db: Session, nome: str, email: str, senha: str) -> Tuple[bool, str]:
    """Cria uma conta pública restrita (perfil VISITANTE - somente leitura)."""
    nome_limpo = nome.strip()
    email_limpo = email.strip().lower()

    if len(nome_limpo) < 3:
        return False, "Informe seu nome completo (mínimo 3 caracteres)."
    if "@" not in email_limpo or "." not in email_limpo:
        return False, "Informe um endereço de e-mail válido."
    if len(senha) < 6:
        return False, "A senha deve conter no mínimo 6 caracteres."

    existe = db.query(Usuario).filter(Usuario.email == email_limpo).first()
    if existe:
        return False, "Este e-mail já está cadastrado. Utilize a aba 'Acesso ao Sistema'."

    novo_usuario = Usuario(
        nome=nome_limpo,
        email=email_limpo,
        senha_hash=gerar_hash_senha(senha),
        perfil="VISITANTE",
        ativo=True,
    )
    db.add(novo_usuario)
    db.commit()
    db.refresh(novo_usuario)

    registrar_auditoria(
        db,
        novo_usuario.id,
        "AUTO_CADASTRO_VISITANTE",
        "Usuario",
        novo_usuario.id,
        f"Primeiro acesso criado ({mascarar_email(email_limpo, forcar=True)})",
    )
    return True, "Conta criada com sucesso! Faça login na aba 'Acesso ao Sistema'."


def autenticar_usuario(db: Session, email: str, senha: str) -> Optional[Usuario]:
    email_limpo = email.strip().lower()
    user = db.query(Usuario).filter(Usuario.email == email_limpo, Usuario.ativo == True).first()
    if user and verificar_senha(senha, user.senha_hash):
        registrar_auditoria(
            db,
            user.id,
            "LOGIN",
            "Usuario",
            user.id,
            f"Acesso autenticado ({mascarar_email(user.email, forcar=True)})",
        )
        return user
    return None


def gerar_token_recuperacao(db: Session, email: str) -> Optional[str]:
    user = db.query(Usuario).filter(Usuario.email == email.strip().lower(), Usuario.ativo == True).first()
    if not user:
        return None
    token = secrets.token_hex(4).upper()
    user.token_recuperacao = token
    db.commit()
    registrar_auditoria(db, user.id, "SOLICITACAO_RECUPERACAO_SENHA", "Usuario", user.id, "Token criptográfico gerado.")
    return token


def redefinir_senha_com_token(db: Session, email: str, token: str, nova_senha: str) -> bool:
    user = db.query(Usuario).filter(
        Usuario.email == email.strip().lower(),
        Usuario.token_recuperacao == token.strip().upper(),
        Usuario.ativo == True,
    ).first()
    if not user:
        return False
    user.senha_hash = gerar_hash_senha(nova_senha)
    user.token_recuperacao = None
    db.commit()
    registrar_auditoria(db, user.id, "SENHA_REDEFINIDA", "Usuario", user.id, "Senha atualizada com hash PBKDF2.")
    return True