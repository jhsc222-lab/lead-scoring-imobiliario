from datetime import datetime
from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from database.models import Corretor, Imovel, Interacao, Lead, PontuacaoLead, Usuario
from services.auth_service import registrar_auditoria
from services.scoring_service import calcular_score_explicavel


def _garantir_permissao_escrita(usuario: Usuario):
    """Bloqueia qualquer operação de criação, edição ou exclusão para contas VISITANTE."""
    if usuario.perfil == "VISITANTE":
        raise PermissionError("Perfil Visitante possui acesso somente leitura e não pode alterar registros.")


def listar_leads_visiveis(db: Session, usuario: Usuario) -> List[Lead]:
    """
    Retorna os leads conforme o perfil de acesso (RBAC):
    - ADMINISTRADOR, GESTOR e VISITANTE (leitura): visualizam toda a carteira.
    - CORRETOR: visualiza apenas os leads atribuídos a ele.
    """
    if usuario.perfil in ["ADMINISTRADOR", "GESTOR", "VISITANTE"]:
        return db.query(Lead).order_by(Lead.criado_em.desc()).all()

    corretor = db.query(Corretor).filter(Corretor.usuario_id == usuario.id).first()
    if not corretor:
        return []
    return db.query(Lead).filter(Lead.corretor_id == corretor.id).order_by(Lead.criado_em.desc()).all()


def obter_lead_por_id(db: Session, lead_id: int) -> Optional[Lead]:
    return db.query(Lead).filter(Lead.id == lead_id).first()


def _payload_para_scoring(lead: Lead) -> Dict:
    return {
        "canal_origem": lead.canal_origem or "Site Próprio",
        "finalidade": lead.finalidade or "Compra - Moradia",
        "tipo_imovel": lead.tipo_imovel or "Apartamento",
        "renda_mensal": float(lead.renda_mensal or 0.0),
        "valor_orcamento": float(lead.valor_orcamento or 0.0),
        "forma_pagamento": lead.forma_pagamento or "Financiamento Bancário",
        "tempo_resposta_min": int(lead.tempo_resposta_min or 15),
        "mensagens_trocadas": int(lead.mensagens_trocadas or 1),
        "dias_no_funil": int(lead.dias_no_funil or 1),
        "urgencia": lead.urgencia or "Média (1 a 3 meses)",
        "visita_realizada": bool(lead.visita_realizada),
        "simulacao_credito": bool(lead.simulacao_credito),
    }


def _aplicar_e_registrar_score(db: Session, lead: Lead) -> Dict:
    resultado = calcular_score_explicavel(_payload_para_scoring(lead))
    lead.score_atual = float(resultado["score"])
    lead.classificacao_atual = resultado["classificacao"]
    lead.atualizado_em = datetime.utcnow()

    registro_pontuacao = PontuacaoLead(
        lead_id=lead.id,
        score=float(resultado["score"]),
        classificacao=resultado["classificacao"],
        justificativa=resultado["justificativa"],
        recomendacao=resultado["proxima_acao"],
    )
    db.add(registro_pontuacao)
    return resultado


def criar_lead(db: Session, usuario: Usuario, dados: Dict) -> Lead:
    """Cadastra um novo lead, calcula o Score IA inicial e registra trilha de auditoria."""
    _garantir_permissao_escrita(usuario)

    corretor_id = dados.get("corretor_id")
    if not corretor_id and usuario.perfil == "CORRETOR":
        corr = db.query(Corretor).filter(Corretor.usuario_id == usuario.id).first()
        if corr:
            corretor_id = corr.id

    novo_lead = Lead(
        nome_completo=dados["nome_completo"].strip(),
        email=(dados.get("email") or "").strip().lower() or None,
        telefone=(dados.get("telefone") or "").strip() or None,
        canal_origem=dados.get("canal_origem", "Site Próprio"),
        finalidade=dados.get("finalidade", "Compra - Moradia"),
        tipo_imovel=dados.get("tipo_imovel", "Apartamento"),
        bairro_interesse=(dados.get("bairro_interesse") or "").strip() or None,
        renda_mensal=float(dados.get("renda_mensal", 0.0)),
        valor_orcamento=float(dados.get("valor_orcamento", 0.0)),
        forma_pagamento=dados.get("forma_pagamento", "Financiamento Bancário"),
        tempo_resposta_min=int(dados.get("tempo_resposta_min", 15)),
        mensagens_trocadas=int(dados.get("mensagens_trocadas", 1)),
        dias_no_funil=int(dados.get("dias_no_funil", 1)),
        urgencia=dados.get("urgencia", "Média (1 a 3 meses)"),
        visita_realizada=bool(dados.get("visita_realizada", False)),
        simulacao_credito=bool(dados.get("simulacao_credito", False)),
        etapa_funil=dados.get("etapa_funil", "Novo Lead"),
        status_comercial=dados.get("status_comercial", "Ativo"),
        consentimento_lgpd=bool(dados.get("consentimento_lgpd", True)),
        observacoes=(dados.get("observacoes") or "").strip() or None,
        corretor_id=corretor_id,
    )
    db.add(novo_lead)
    db.flush()

    resultado_ia = _aplicar_e_registrar_score(db, novo_lead)
    db.commit()
    db.refresh(novo_lead)

    registrar_auditoria(
        db,
        usuario.id,
        "CRIAR_LEAD",
        "Lead",
        novo_lead.id,
        f"Score inicial={resultado_ia['score']} ({resultado_ia['classificacao']})",
    )
    return novo_lead


def atualizar_lead(db: Session, usuario: Usuario, lead_id: int, dados: Dict) -> Optional[Lead]:
    """Atualiza dados do lead e recalcula automaticamente a pontuação e recomendação de IA."""
    _garantir_permissao_escrita(usuario)

    lead = obter_lead_por_id(db, lead_id)
    if not lead:
        return None

    campos_editaveis = [
        "nome_completo",
        "email",
        "telefone",
        "canal_origem",
        "finalidade",
        "tipo_imovel",
        "bairro_interesse",
        "renda_mensal",
        "valor_orcamento",
        "forma_pagamento",
        "tempo_resposta_min",
        "mensagens_trocadas",
        "dias_no_funil",
        "urgencia",
        "visita_realizada",
        "simulacao_credito",
        "etapa_funil",
        "status_comercial",
        "observacoes",
        "corretor_id",
    ]
    for campo in campos_editaveis:
        if campo in dados and dados[campo] is not None:
            setattr(lead, campo, dados[campo])

    resultado_ia = _aplicar_e_registrar_score(db, lead)
    db.commit()
    db.refresh(lead)

    registrar_auditoria(
        db,
        usuario.id,
        "ATUALIZAR_LEAD",
        "Lead",
        lead.id,
        f"Score recalculado={resultado_ia['score']} ({resultado_ia['classificacao']})",
    )
    return lead


def atualizar_etapa_funil(
    db: Session,
    usuario: Usuario,
    lead_id: int,
    nova_etapa: str,
    novo_status: Optional[str] = None,
) -> Optional[Lead]:
    """Move o lead no funil comercial (Kanban) e sincroniza o status comercial."""
    _garantir_permissao_escrita(usuario)

    lead = obter_lead_por_id(db, lead_id)
    if not lead:
        return None

    lead.etapa_funil = nova_etapa
    if novo_status:
        lead.status_comercial = novo_status
    elif nova_etapa == "Fechado / Ganho":
        lead.status_comercial = "Convertido"
    elif nova_etapa == "Perdido":
        lead.status_comercial = "Perdido"

    lead.atualizado_em = datetime.utcnow()
    db.commit()
    db.refresh(lead)

    registrar_auditoria(
        db,
        usuario.id,
        "MOVER_FUNIL_LEAD",
        "Lead",
        lead.id,
        f"Etapa={nova_etapa} | Status={lead.status_comercial}",
    )
    return lead


def registrar_interacao_lead(
    db: Session,
    usuario: Usuario,
    lead_id: int,
    tipo_contato: str,
    resumo: str,
    incrementar_mensagens: int = 1,
    marcar_visita: bool = False,
    marcar_credito: bool = False,
) -> Optional[Lead]:
    """Registra atendimento comercial, atualiza engajamento e recalcula o Score IA."""
    _garantir_permissao_escrita(usuario)

    lead = obter_lead_por_id(db, lead_id)
    if not lead:
        return None

    interacao = Interacao(
        lead_id=lead.id,
        usuario_id=usuario.id,
        tipo=tipo_contato,
        descricao=resumo.strip(),
    )
    db.add(interacao)

    lead.mensagens_trocadas = int(lead.mensagens_trocadas or 0) + max(0, int(incrementar_mensagens))
    if marcar_visita:
        lead.visita_realizada = True
    if marcar_credito:
        lead.simulacao_credito = True

    resultado_ia = _aplicar_e_registrar_score(db, lead)
    db.commit()
    db.refresh(lead)

    registrar_auditoria(
        db,
        usuario.id,
        "INTERACAO_LEAD",
        "Lead",
        lead.id,
        f"{tipo_contato} · Novo score={resultado_ia['score']}",
    )
    return lead


def excluir_lead(db: Session, usuario: Usuario, lead_id: int) -> bool:
    """Exclui um lead (restrito a Administradores e Gestores)."""
    _garantir_permissao_escrita(usuario)
    if usuario.perfil not in ["ADMINISTRADOR", "GESTOR"]:
        raise PermissionError("Apenas Administradores ou Gestores podem excluir leads.")

    lead = obter_lead_por_id(db, lead_id)
    if not lead:
        return False

    nome_ref = lead.nome_completo
    db.delete(lead)
    db.commit()

    registrar_auditoria(
        db,
        usuario.id,
        "EXCLUIR_LEAD",
        "Lead",
        lead_id,
        f"Registro removido ({nome_ref})",
    )
    return True


def recomendar_imoveis_para_lead(db: Session, lead: Lead, limite: int = 5) -> List[Imovel]:
    """Sugere imóveis disponíveis compatíveis com tipo, finalidade e faixa de orçamento (+15%)."""
    query = db.query(Imovel).filter(Imovel.status == "Disponível")

    if lead.finalidade:
        if "Locação" in lead.finalidade:
            query = query.filter(Imovel.finalidade == "Locação")
        else:
            query = query.filter(Imovel.finalidade == "Venda")

    if lead.tipo_imovel:
        query = query.filter(Imovel.tipo_imovel == lead.tipo_imovel)

    if lead.valor_orcamento and lead.valor_orcamento > 0:
        teto = float(lead.valor_orcamento) * 1.15
        query = query.filter(Imovel.valor <= teto)

    return query.order_by(Imovel.valor.desc()).limit(limite).all()