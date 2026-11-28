from datetime import datetime
import re
from sqlalchemy import or_
from sqlalchemy.orm import Session
from database.models import Corretor, Imovel, Interacao, Lead, Pontuacao
from services.auth_service import registrar_auditoria
from services.scoring_service import calcular_score_explicavel


def normalizar_telefone(telefone: str) -> str:
    return re.sub(r"\D", "", telefone or "")


def verificar_duplicados(db: Session, telefone: str, email: str | None = None, excluir_lead_id: int | None = None) -> list[Lead]:
    """Identifica leads duplicados pelo telefone normalizado ou e-mail exato."""
    tel_limpo = normalizar_telefone(telefone)
    email_limpo = (email or "").strip().lower()

    condicoes = []
    if tel_limpo:
        condicoes.append(Lead.telefone.contains(tel_limpo[-8:]))  # Compara os últimos 8 dígitos para pegar variações com/sem DDD/9
    if email_limpo:
        condicoes.append(Lead.email == email_limpo)

    if not condicoes:
        return []

    query = db.query(Lead).filter(or_(*condicoes))
    if excluir_lead_id:
        query = query.filter(Lead.id != excluir_lead_id)

    resultados = []
    for candidato in query.all():
        tel_cand = normalizar_telefone(candidato.telefone)
        if (tel_limpo and tel_cand and tel_limpo[-8:] == tel_cand[-8:]) or (email_limpo and candidato.email == email_limpo):
            resultados.append(candidato)
    return resultados


def buscar_imoveis_compativeis(db: Session, lead: Lead) -> list[Imovel]:
    """Sugere imóveis disponíveis compatíveis com finalidade, tipo e orçamento (+15% de margem)."""
    teto_orcamento = lead.valor_orcamento * 1.15
    piso_orcamento = lead.valor_orcamento * 0.50

    imoveis = (
        db.query(Imovel)
        .filter(
            Imovel.status == "DISPONIVEL",
            Imovel.finalidade == lead.finalidade,
            Imovel.tipo_imovel == lead.tipo_imovel,
            Imovel.valor >= piso_orcamento,
            Imovel.valor <= teto_orcamento,
            Imovel.quartos >= max(1, (lead.quartos_desejados or 1) - 1),
        )
        .order_by(Imovel.valor.asc())
        .all()
    )
    return imoveis


def recalcular_e_salvar_score(db: Session, lead: Lead) -> dict:
    """Executa o motor de IA explicável com os dados reais do lead e salva no histórico de pontuações."""
    compativeis = buscar_imoveis_compativeis(db, lead)

    resultado = calcular_score_explicavel({
        "canal_origem": lead.canal_origem,
        "finalidade": lead.finalidade,
        "tipo_imovel": lead.tipo_imovel,
        "renda_mensal": lead.renda_mensal,
        "valor_orcamento": lead.valor_orcamento,
        "forma_pagamento": lead.forma_pagamento,
        "tempo_resposta_min": lead.tempo_resposta_min,
        "mensagens_trocadas": lead.mensagens_trocadas,
        "visita_realizada": lead.visita_realizada,
        "simulacao_credito": lead.simulacao_credito,
        "urgencia": lead.urgencia,
        "imoveis_compativeis_count": len(compativeis),
        "criado_em": lead.criado_em,
        "ultimo_contato_em": lead.ultimo_contato_em,
    })

    lead.score_atual = resultado["score"]
    lead.classificacao_atual = resultado["classificacao"]

    registro_score = Pontuacao(
        lead_id=lead.id,
        score=resultado["score"],
        probabilidade_ml=resultado["probabilidade_ml"],
        classificacao=resultado["classificacao"],
        justificativa=resultado["justificativa"],
        fatores_positivos=" | ".join(resultado["fatores_positivos"]),
        fatores_negativos=" | ".join(resultado["fatores_negativos"]),
        recomendacao=resultado["proxima_acao"],
    )
    db.add(registro_score)
    db.commit()
    return resultado


def criar_lead(db: Session, dados: dict, usuario_id: int) -> Lead:
    novo_lead = Lead(
        nome_completo=dados["nome_completo"].strip(),
        telefone=dados["telefone"].strip(),
        email=(dados.get("email") or "").strip().lower() or None,
        cidade=(dados.get("cidade") or "").strip(),
        regiao_interesse=(dados.get("regiao_interesse") or "").strip(),
        tipo_imovel=dados["tipo_imovel"],
        finalidade=dados["finalidade"],
        renda_mensal=float(dados["renda_mensal"]),
        valor_orcamento=float(dados["valor_orcamento"]),
        forma_pagamento=dados["forma_pagamento"],
        interesse_financiamento=bool(dados.get("interesse_financiamento", True)),
        simulacao_credito=bool(dados.get("simulacao_credito", False)),
        quartos_desejados=int(dados.get("quartos_desejados", 2)),
        urgencia=dados.get("urgencia", "Média (1 a 3 meses)"),
        canal_origem=dados["canal_origem"],
        corretor_id=dados.get("corretor_id"),
        etapa_funil=dados.get("etapa_funil", "1. Novo lead"),
        status_comercial=dados.get("status_comercial", "Ativo"),
        tempo_resposta_min=float(dados.get("tempo_resposta_min", 15.0)),
        mensagens_trocadas=int(dados.get("mensagens_trocadas", 1)),
        visita_realizada=bool(dados.get("visita_realizada", False)),
        disponibilidade_visita=dados.get("disponibilidade_visita", "Fins de semana"),
        consentimento_lgpd=bool(dados.get("consentimento_lgpd", True)),
        observacoes=(dados.get("observacoes") or "").strip(),
    )
    db.add(novo_lead)
    db.flush()

    interacao_inicial = Interacao(
        lead_id=novo_lead.id,
        usuario_id=usuario_id,
        tipo="Cadastro",
        descricao=f"Lead cadastrado no sistema via {novo_lead.canal_origem}.",
        nova_etapa=novo_lead.etapa_funil,
    )
    db.add(interacao_inicial)
    db.commit()

    recalcular_e_salvar_score(db, novo_lead)
    registrar_auditoria(db, usuario_id, "CRIAR_LEAD", "Lead", novo_lead.id, f"Lead: {novo_lead.nome_completo}")
    return novo_lead


def registrar_nova_interacao(db: Session, lead: Lead, usuario_id: int, tipo: str, descricao: str):
    interacao = Interacao(
        lead_id=lead.id,
        usuario_id=usuario_id,
        tipo=tipo,
        descricao=descricao.strip(),
    )
    db.add(interacao)
    lead.mensagens_trocadas = (lead.mensagens_trocadas or 0) + 1
    lead.ultimo_contato_em = datetime.utcnow()
    if tipo == "Visita":
        lead.visita_realizada = True
    db.commit()

    recalcular_e_salvar_score(db, lead)
    registrar_auditoria(db, usuario_id, "INTERACAO_LEAD", "Lead", lead.id, f"Tipo={tipo}")


def listar_leads_visiveis(db: Session, usuario) -> list[Lead]:
    """Respeita a regra de visibilidade: Corretor vê apenas seus leads; Gestor/Admin veem todos."""
    query = db.query(Lead)
    if usuario.perfil == "CORRETOR":
        corretor = db.query(Corretor).filter(Corretor.usuario_id == usuario.id).first()
        if corretor:
            query = query.filter(Lead.corretor_id == corretor.id)
        else:
            return []
    return query.order_by(Lead.favorito.desc(), Lead.score_atual.desc(), Lead.criado_em.desc()).all()