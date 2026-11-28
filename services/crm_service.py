from datetime import datetime
from sqlalchemy.orm import Session
from database.models import Corretor, Interacao, Lead, Negociacao
from services.auth_service import registrar_auditoria
from services.lead_service import recalcular_e_salvar_score

ETAPAS_FUNIL = [
    "1. Novo lead",
    "2. Primeiro contato",
    "3. Em atendimento",
    "4. Lead qualificado",
    "5. Visita agendada",
    "6. Visita realizada",
    "7. Proposta enviada",
    "8. Em negociação",
    "9. Venda concluída",
    "10. Perdido",
]

MOTIVOS_PERDA = [
    "Orçamento incompatível com o mercado",
    "Crédito / Financiamento reprovado",
    "Desistiu da compra/locação no momento",
    "Fechou negócio com concorrente",
    "Sem resposta após tentativas de contato",
    "Localização / Imóvel não atendeu expectativas",
    "Outro motivo",
]


def mover_lead_etapa(
    db: Session,
    lead: Lead,
    nova_etapa: str,
    usuario_id: int,
    observacoes: str = "",
    motivo_perda: str | None = None,
) -> bool:
    """Move o lead entre as 10 etapas, grava auditoria completa e recalcula o Score IA."""
    if nova_etapa not in ETAPAS_FUNIL:
        return False

    etapa_anterior = lead.etapa_funil
    if etapa_anterior == nova_etapa and not observacoes.strip():
        return False

    lead.etapa_funil = nova_etapa
    lead.ultimo_contato_em = datetime.utcnow()

    # Regras automáticas de status comercial e indicadores de funil
    if nova_etapa == "4. Lead qualificado":
        if lead.status_comercial == "Ativo":
            lead.status_comercial = "Qualificado"
    elif nova_etapa == "6. Visita realizada":
        lead.visita_realizada = True
    elif nova_etapa in ["7. Proposta enviada", "8. Em negociação"]:
        lead.simulacao_credito = True
    elif nova_etapa == "9. Venda concluída":
        lead.status_comercial = "Convertido"
        lead.motivo_perda = None
    elif nova_etapa == "10. Perdido":
        lead.status_comercial = "Perdido"
        lead.motivo_perda = motivo_perda or "Não especificado"
    else:
        if lead.status_comercial in ["Convertido", "Perdido"]:
            lead.status_comercial = "Ativo"
            lead.motivo_perda = None

    detalhe_obs = f" | Obs: {observacoes.strip()}" if observacoes.strip() else ""
    detalhe_perda = f" | Motivo: {lead.motivo_perda}" if nova_etapa == "10. Perdido" else ""

    interacao = Interacao(
        lead_id=lead.id,
        usuario_id=usuario_id,
        tipo="Mudança de Etapa",
        descricao=f"Movido de '{etapa_anterior}' para '{nova_etapa}'{detalhe_perda}{detalhe_obs}",
        etapa_anterior=etapa_anterior,
        nova_etapa=nova_etapa,
    )
    db.add(interacao)
    db.commit()

    recalcular_e_salvar_score(db, lead)
    registrar_auditoria(
        db,
        usuario_id,
        "MOVER_ETAPA_FUNIL",
        "Lead",
        lead.id,
        f"{etapa_anterior} -> {nova_etapa}",
    )
    return True


def distribuir_leads_inteligente(db: Session, usuario_id: int) -> list[dict]:
    """
    Distribui automaticamente leads sem corretor atribuído:
    1. Prioriza corretores ativos disponíveis com especialidade na região de interesse do lead.
    2. Desempata pela menor carga atual de leads ativos (balanceamento justo).
    """
    leads_sem_dono = (
        db.query(Lead)
        .filter(Lead.corretor_id.is_(None), Lead.status_comercial.notin_(["Convertido", "Perdido"]))
        .order_by(Lead.score_atual.desc())
        .all()
    )

    corretores_ativos = [
        c for c in db.query(Corretor).filter(Corretor.disponivel_distribuicao == True).all()
        if c.usuario and c.usuario.ativo
    ]

    if not leads_sem_dono or not corretores_ativos:
        return []

    atribuicoes = []
    for lead in leads_sem_dono:
        regiao_lead = (lead.regiao_interesse or "").strip().lower()

        def pontuar_corretor(c: Corretor):
            carga_ativa = (
                db.query(Lead)
                .filter(Lead.corretor_id == c.id, Lead.status_comercial.notin_(["Convertido", "Perdido"]))
                .count()
            )
            esp = (c.especialidade_regiao or "").strip().lower()
            match_regiao = 1 if (regiao_lead and esp and (regiao_lead in esp or esp in regiao_lead or "todas" in esp)) else 0
            # Queremos maximizar match_regiao (por isso -match_regiao) e minimizar carga_ativa
            return (-match_regiao, carga_ativa, c.id)

        melhor_corretor = sorted(corretores_ativos, key=pontuar_corretor)[0]
        lead.corretor_id = melhor_corretor.id

        interacao = Interacao(
            lead_id=lead.id,
            usuario_id=usuario_id,
            tipo="Distribuição Inteligente",
            descricao=f"Lead atribuído automaticamente ao corretor {melhor_corretor.usuario.nome}.",
        )
        db.add(interacao)
        db.commit()

        registrar_auditoria(
            db,
            usuario_id,
            "DISTRIBUIR_LEAD",
            "Lead",
            lead.id,
            f"CorretorID={melhor_corretor.id} ({melhor_corretor.usuario.nome})",
        )
        atribuicoes.append({
            "lead": lead.nome_completo,
            "corretor": melhor_corretor.usuario.nome,
            "score": lead.score_atual,
        })

    return atribuicoes


def registrar_proposta_negociacao(
    db: Session,
    lead: Lead,
    corretor_id: int,
    imovel_id: int | None,
    valor_proposta: float,
    condicoes: str,
    usuario_id: int,
):
    neg = Negociacao(
        lead_id=lead.id,
        imovel_id=imovel_id,
        corretor_id=corretor_id,
        valor_proposta=float(valor_proposta),
        condicoes=condicoes.strip(),
        status="Em Análise",
    )
    db.add(neg)
    db.commit()

    mover_lead_etapa(
        db,
        lead,
        "7. Proposta enviada",
        usuario_id,
        observacoes=f"Proposta registrada no valor de R$ {valor_proposta:,.2f}.",
    )
    registrar_auditoria(db, usuario_id, "NOVA_PROPOSTA", "Negociacao", neg.id, f"LeadID={lead.id} Valor={valor_proposta}")
    return neg