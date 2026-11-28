from datetime import datetime
import json
from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from database.models import Corretor, Imovel, Interacao, Lead, Pontuacao, Usuario
from services.auth_service import registrar_auditoria
from services.scoring_service import calcular_score_explicavel


def _resolver_usuario_e_dados(db: Session, arg2, arg3=None):
    """
    Suporta chamadas tanto como:
      criar_lead(db, usuario, dados)
    quanto como:
      criar_lead(db, dados, usuario_id)
    """
    dados = {}
    usuario_ref = None

    if isinstance(arg2, dict):
        dados = arg2
        usuario_ref = arg3
    elif isinstance(arg3, dict):
        usuario_ref = arg2
        dados = arg3
    else:
        usuario_ref = arg2

    user_obj = None
    usuario_id = None

    if isinstance(usuario_ref, Usuario):
        user_obj = usuario_ref
        usuario_id = usuario_ref.id
    elif isinstance(usuario_ref, int):
        usuario_id = usuario_ref
        user_obj = db.query(Usuario).filter(Usuario.id == usuario_ref).first()

    return user_obj, usuario_id, dados


def _garantir_permissao_escrita(db: Session, arg2, arg3=None):
    """Bloqueia qualquer operação de escrita para contas VISITANTE."""
    user_obj, usuario_id, _ = _resolver_usuario_e_dados(db, arg2, arg3)
    if not user_obj and isinstance(usuario_id, int):
        user_obj = db.query(Usuario).filter(Usuario.id == usuario_id).first()
    if user_obj and getattr(user_obj, "perfil", None) == "VISITANTE":
        raise PermissionError("Perfil Visitante possui acesso somente leitura e não pode alterar registros.")


def listar_leads_visiveis(db: Session, usuario) -> List[Lead]:
    """
    Retorna os leads conforme o perfil de acesso (RBAC):
    - ADMINISTRADOR, GESTOR e VISITANTE (somente leitura): visualizam toda a carteira.
    - CORRETOR: visualiza apenas os leads atribuídos a ele.
    """
    user_obj = usuario if isinstance(usuario, Usuario) else (
        db.query(Usuario).filter(Usuario.id == usuario).first() if isinstance(usuario, int) else None
    )
    if not user_obj:
        return []

    if user_obj.perfil in ["ADMINISTRADOR", "GESTOR", "VISITANTE"]:
        return db.query(Lead).order_by(Lead.criado_em.desc()).all()

    corretor = db.query(Corretor).filter(Corretor.usuario_id == user_obj.id).first()
    if not corretor:
        return []
    return db.query(Lead).filter(Lead.corretor_id == corretor.id).order_by(Lead.criado_em.desc()).all()


def obter_lead_por_id(db: Session, lead_id: int) -> Optional[Lead]:
    return db.query(Lead).filter(Lead.id == lead_id).first()


def verificar_duplicados(db: Session, email: Optional[str], telefone: Optional[str]) -> Optional[Lead]:
    """Verifica se já existe lead cadastrado com o mesmo e-mail ou telefone."""
    email_limpo = (email or "").strip().lower()
    tel_limpo = "".join(ch for ch in (telefone or "") if ch.isdigit())

    if email_limpo:
        existente = db.query(Lead).filter(Lead.email == email_limpo).first()
        if existente:
            return existente

    if len(tel_limpo) >= 8:
        candidatos = db.query(Lead).filter(Lead.telefone.isnot(None)).all()
        for c in candidatos:
            tel_c = "".join(ch for ch in (c.telefone or "") if ch.isdigit())
            if tel_c and tel_c == tel_limpo:
                return c

    return None


def _payload_para_scoring(lead: Lead) -> Dict:
    dias_funil = getattr(lead, "dias_no_funil", None)
    if dias_funil is None:
        dias_funil = getattr(lead, "dias_no_estagio", None)
    if dias_funil is None and getattr(lead, "criado_em", None):
        dias_funil = max(1, (datetime.utcnow() - lead.criado_em).days + 1)
    if dias_funil is None:
        dias_funil = 1

    return {
        "canal_origem": getattr(lead, "canal_origem", None) or "Site Próprio",
        "finalidade": getattr(lead, "finalidade", None) or "Compra - Moradia",
        "tipo_imovel": getattr(lead, "tipo_imovel", None) or "Apartamento",
        "renda_mensal": float(getattr(lead, "renda_mensal", 8000.0) or 8000.0),
        "valor_orcamento": float(getattr(lead, "valor_orcamento", 400000.0) or 400000.0),
        "forma_pagamento": getattr(lead, "forma_pagamento", None) or "Financiamento Bancário",
        "tempo_resposta_min": int(getattr(lead, "tempo_resposta_min", 30) or 30),
        "mensagens_trocadas": int(getattr(lead, "mensagens_trocadas", 1) or 1),
        "dias_no_funil": int(dias_funil),
        "urgencia": getattr(lead, "urgencia", None) or "Média",
        "visita_realizada": bool(getattr(lead, "visita_realizada", False)),
        "simulacao_credito": bool(getattr(lead, "simulacao_credito", False)),
    }


def _serializar_lista_fatores(valor) -> str:
    if isinstance(valor, list):
        return json.dumps(valor, ensure_ascii=False)
    if isinstance(valor, str) and valor.strip():
        return valor
    return json.dumps([], ensure_ascii=False)


def recalcular_e_salvar_score(db: Session, lead: Lead, usuario_id: Optional[int] = None) -> Dict:
    """Calcula a pontuação via ML, atualiza o lead e grava histórico completo na tabela Pontuacao."""
    resultado = calcular_score_explicavel(_payload_para_scoring(lead))
    score_val = float(resultado.get("score", 0.0))
    prob_ml = round(min(max(score_val / 100.0, 0.0), 1.0), 4)

    lead.score_atual = score_val
    lead.classificacao_atual = resultado.get("classificacao", "LEAD FRIO")
    if hasattr(lead, "atualizado_em"):
        lead.atualizado_em = datetime.utcnow()

    campos_pontuacao = {c.name for c in Pontuacao.__table__.columns}
    atributos_pontuacao = {
        "lead_id": lead.id,
        "score": score_val,
        "probabilidade_ml": prob_ml,
        "classificacao": resultado.get("classificacao", "LEAD FRIO"),
        "justificativa": resultado.get("justificativa", "Avaliação automática gerada pelo modelo."),
        "fatores_positivos": _serializar_lista_fatores(resultado.get("fatores_positivos")),
        "fatores_negativos": _serializar_lista_fatores(resultado.get("fatores_negativos")),
        "recomendacao": resultado.get("proxima_acao", "Realizar contato de acompanhamento."),
        "calculado_em": datetime.utcnow(),
    }
    registro = Pontuacao(**{k: v for k, v in atributos_pontuacao.items() if k in campos_pontuacao})
    db.add(registro)
    db.commit()
    db.refresh(lead)

    if usuario_id:
        registrar_auditoria(
            db,
            usuario_id,
            "RECALCULAR_SCORE",
            "Lead",
            lead.id,
            f"Score={score_val} ({resultado.get('classificacao')})",
        )
    return resultado


def criar_lead(db: Session, arg2, arg3=None) -> Lead:
    """Cadastra um novo lead, calcula o Score IA inicial e registra auditoria."""
    _garantir_permissao_escrita(db, arg2, arg3)
    user_obj, usuario_id, dados = _resolver_usuario_e_dados(db, arg2, arg3)
    perfil_usuario = getattr(user_obj, "perfil", None)

    corretor_id = dados.get("corretor_id")
    if not corretor_id and perfil_usuario == "CORRETOR" and usuario_id:
        corr = db.query(Corretor).filter(Corretor.usuario_id == usuario_id).first()
        if corr:
            corretor_id = corr.id

    telefone_limpo = (dados.get("telefone") or "").strip() or "Não informado"
    regiao = (dados.get("regiao_interesse") or dados.get("bairro_interesse") or "").strip() or None

    campos_validos = {c.name for c in Lead.__table__.columns}
    atributos = {
        "nome_completo": str(dados.get("nome_completo", "")).strip() or "Lead Sem Nome",
        "telefone": telefone_limpo,
        "email": (dados.get("email") or "").strip().lower() or None,
        "cidade": (dados.get("cidade") or "").strip() or None,
        "regiao_interesse": regiao,
        "tipo_imovel": dados.get("tipo_imovel", "Apartamento"),
        "finalidade": dados.get("finalidade", "Compra - Moradia"),
        "renda_mensal": float(dados.get("renda_mensal", 8000.0) or 8000.0),
        "valor_orcamento": float(dados.get("valor_orcamento", 400000.0) or 400000.0),
        "forma_pagamento": dados.get("forma_pagamento", "Financiamento Bancário"),
        "interesse_financiamento": bool(dados.get("interesse_financiamento", True)),
        "simulacao_credito": bool(dados.get("simulacao_credito", False)),
        "quartos_desejados": int(dados.get("quartos_desejados", 2) or 2),
        "urgencia": dados.get("urgencia", "Média"),
        "canal_origem": dados.get("canal_origem", "Portal Imobiliário"),
        "corretor_id": corretor_id,
        "etapa_funil": dados.get("etapa_funil", "1. Novo lead"),
        "status_comercial": dados.get("status_comercial", "Ativo"),
        "tempo_resposta_min": float(dados.get("tempo_resposta_min", 30.0) or 30.0),
        "mensagens_trocadas": int(dados.get("mensagens_trocadas", 1) or 1),
        "visita_realizada": bool(dados.get("visita_realizada", False)),
        "disponibilidade_visita": dados.get("disponibilidade_visita", "Fins de semana"),
        "consentimento_lgpd": bool(dados.get("consentimento_lgpd", True)),
        "observacoes": (dados.get("observacoes") or "").strip() or None,
    }
    atributos_filtrados = {k: v for k, v in atributos.items() if k in campos_validos}

    novo_lead = Lead(**atributos_filtrados)
    db.add(novo_lead)
    db.flush()

    resultado_ia = recalcular_e_salvar_score(db, novo_lead)
    if usuario_id:
        registrar_auditoria(
            db,
            usuario_id,
            "CRIAR_LEAD",
            "Lead",
            novo_lead.id,
            f"Score inicial={resultado_ia['score']} ({resultado_ia['classificacao']})",
        )
    return novo_lead


def registrar_nova_interacao(
    db: Session,
    usuario,
    lead_id: int,
    tipo_contato: str,
    resumo: str,
    incrementar_mensagens: int = 1,
    marcar_visita: bool = False,
    marcar_credito: bool = False,
    nova_etapa: Optional[str] = None,
    novo_status: Optional[str] = None,
) -> Optional[Lead]:
    """Registra nova interação comercial, atualiza métricas do lead e recalcula o Score IA."""
    _garantir_permissao_escrita(db, usuario, None)
    user_obj = usuario if isinstance(usuario, Usuario) else (
        db.query(Usuario).filter(Usuario.id == usuario).first() if isinstance(usuario, int) else None
    )
    usuario_id = user_obj.id if user_obj else (usuario if isinstance(usuario, int) else None)

    lead = obter_lead_por_id(db, lead_id)
    if not lead:
        return None

    campos_interacao = {c.name for c in Interacao.__table__.columns}
    dados_interacao = {
        "lead_id": lead.id,
        "usuario_id": usuario_id,
        "tipo": tipo_contato,
        "canal": tipo_contato,
        "descricao": resumo.strip(),
        "resumo": resumo.strip(),
    }
    interacao = Interacao(**{k: v for k, v in dados_interacao.items() if k in campos_interacao})
    db.add(interacao)

    lead.mensagens_trocadas = int(lead.mensagens_trocadas or 0) + max(0, int(incrementar_mensagens))
    if marcar_visita:
        lead.visita_realizada = True
    if marcar_credito:
        lead.simulacao_credito = True
    if nova_etapa and hasattr(lead, "etapa_funil"):
        lead.etapa_funil = nova_etapa
    if novo_status and hasattr(lead, "status_comercial"):
        lead.status_comercial = novo_status
    if hasattr(lead, "ultimo_contato_em"):
        lead.ultimo_contato_em = datetime.utcnow()

    resultado_ia = recalcular_e_salvar_score(db, lead)
    if usuario_id:
        registrar_auditoria(
            db,
            usuario_id,
            "INTERACAO_LEAD",
            "Lead",
            lead.id,
            f"{tipo_contato} · Novo score={resultado_ia['score']}",
        )
    return lead


def buscar_imoveis_compativeis(db: Session, lead: Lead, limite: int = 5) -> List[Imovel]:
    """Retorna imóveis disponíveis compatíveis com tipo, finalidade e orçamento (+15%)."""
    query = db.query(Imovel)
    if hasattr(Imovel, "status"):
        query = query.filter(Imovel.status == "Disponível")

    if getattr(lead, "finalidade", None) and hasattr(Imovel, "finalidade"):
        if "Locação" in lead.finalidade:
            query = query.filter(Imovel.finalidade == "Locação")
        else:
            query = query.filter(Imovel.finalidade == "Venda")

    if getattr(lead, "tipo_imovel", None) and hasattr(Imovel, "tipo_imovel"):
        query = query.filter(Imovel.tipo_imovel == lead.tipo_imovel)

    if getattr(lead, "valor_orcamento", None) and lead.valor_orcamento > 0 and hasattr(Imovel, "valor"):
        teto = float(lead.valor_orcamento) * 1.15
        query = query.filter(Imovel.valor <= teto)

    if hasattr(Imovel, "valor"):
        query = query.order_by(Imovel.valor.desc())

    return query.limit(limite).all()