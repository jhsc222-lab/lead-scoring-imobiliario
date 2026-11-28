from datetime import datetime
import joblib
import pandas as pd
import streamlit as st
from treinar_modelo import FeatureEngineer  # noqa: F401 - necessário para desserializar o pipeline


@st.cache_resource
def carregar_pipeline_ml():
    return joblib.load("modelo_lead_scoring.joblib")


def calcular_score_explicavel(dados: dict) -> dict:
    """
    Combina a probabilidade real do GradientBoostingClassifier treinado com regras
    explicáveis auditáveis baseadas exclusivamente nos dados efetivos do lead.
    """
    modelo = carregar_pipeline_ml()

    renda = max(float(dados.get("renda_mensal", 1.0)), 1.0)
    valor_imovel = float(dados.get("valor_orcamento", dados.get("valor_imovel", 0.0)))
    tempo_resp = float(dados.get("tempo_resposta_min", 60.0))
    mensagens = int(dados.get("mensagens_trocadas", 0))
    visita = int(bool(dados.get("visita_realizada", False)))
    credito = int(bool(dados.get("simulacao_credito", False)))
    urgencia = dados.get("urgencia", "Média")
    forma_pgto = dados.get("forma_pagamento", "Financiamento Bancário")
    imoveis_compativeis = int(dados.get("imoveis_compativeis_count", 0))

    criado_em = dados.get("criado_em") or datetime.utcnow()
    ultimo_contato = dados.get("ultimo_contato_em") or datetime.utcnow()
    dias_funil = max(int((datetime.utcnow() - criado_em).days), int(dados.get("dias_no_funil", 1)))
    dias_sem_contato = max(int((datetime.utcnow() - ultimo_contato).days), 0)

    # 1. Inferência no modelo ML original preservado
    entrada_ml = pd.DataFrame([{
        "canal_origem": dados.get("canal_origem", "Portal Imobiliário"),
        "finalidade": dados.get("finalidade", "Compra - Moradia"),
        "tipo_imovel": dados.get("tipo_imovel", "Apartamento"),
        "renda_mensal": renda,
        "valor_imovel": valor_imovel,
        "tempo_resposta_min": tempo_resp,
        "mensagens_trocadas": mensagens,
        "visita_realizada": visita,
        "simulacao_credito": credito,
        "dias_no_funil": dias_funil,
    }])

    prob_ml = float(modelo.predict_proba(entrada_ml)[0][1])
    score_base = prob_ml * 100.0

    # 2. Ajustes determinísticos transparentes pelos novos atributos do CRM
    ajuste = 0.0
    positivos = []
    negativos = []

    # Capacidade financeira
    razao_renda = valor_imovel / renda
    is_locacao = dados.get("finalidade") == "Locação"
    if (not is_locacao and razao_renda <= 60) or (is_locacao and razao_renda <= 0.30):
        positivos.append(f"Capacidade financeira aderente ao imóvel (razão valor/renda de {razao_renda:.1f}x).")
    elif (not is_locacao and razao_renda > 85) or (is_locacao and razao_renda > 0.42):
        ajuste -= 8.0
        negativos.append(f"Orçamento esticado em relação à renda declarada (razão de {razao_renda:.1f}x).")

    # Velocidade de atendimento
    if tempo_resp <= 15:
        positivos.append(f"Atendimento rápido dentro do SLA ideal ({tempo_resp:.0f} min).")
    elif tempo_resp > 60:
        negativos.append(f"Tempo de primeira resposta elevado ({tempo_resp:.0f} min).")

    # Engajamento e etapas de fundo de funil
    if visita == 1:
        positivos.append("Visita ao imóvel já realizada (forte sinal de intenção).")
    else:
        negativos.append("Ainda não realizou visita presencial ou virtual.")

    if credito == 1:
        positivos.append("Simulação de crédito ou proposta já iniciada.")

    if mensagens >= 8:
        positivos.append(f"Alto engajamento na conversa ({mensagens} interações registradas).")
    elif mensagens <= 1:
        negativos.append("Baixo volume de mensagens trocadas até o momento.")

    # Urgência declarada
    if "Imediata" in urgencia:
        ajuste += 6.0
        positivos.append("Urgência de fechamento imediata (até 30 dias).")
    elif "Baixa" in urgencia:
        ajuste -= 5.0
        negativos.append("Horizonte de decisão de longo prazo (+3 meses).")

    # Forma de pagamento
    if "À vista" in forma_pgto:
        ajuste += 7.0
        positivos.append("Pagamento à vista (elimina risco de reprovação bancária).")

    # Compatibilidade de carteira
    if imoveis_compativeis > 0:
        ajuste += 3.0
        positivos.append(f"{imoveis_compativeis} imóvel(is) compatível(is) disponível(is) na carteira.")

    # Tempo sem contato (esfriamento)
    if dias_sem_contato >= 5:
        penalidade_inatividade = min(dias_sem_contato * 1.5, 15.0)
        ajuste -= penalidade_inatividade
        negativos.append(f"Lead sem interação há {dias_sem_contato} dia(s) (risco de esfriamento).")

    score_final = round(min(max(score_base + ajuste, 0.0), 100.0), 1)

    if score_final >= 65.0:
        classificacao = "LEAD QUENTE"
        proxima_acao = "Prioridade imediata: acionar corretor para envio de proposta formal ou agendamento de fechamento hoje."
    elif score_final >= 35.0:
        classificacao = "LEAD MORNO"
        proxima_acao = "Manter cadência ativa de follow-up, enviar opções compatíveis da carteira e convidar para visita."
    else:
        classificacao = "LEAD FRIO"
        proxima_acao = "Inserir em régua de nutrição, validar faixa de orçamento real e confirmar prazo de decisão."

    justificativa = (
        f"Probabilidade base do modelo Gradient Boosting: {prob_ml*100:.1f}%. "
        f"Ajuste contextual de CRM: {ajuste:+.1f} pts, resultando no score final de {score_final}/100."
    )

    return {
        "score": score_final,
        "probabilidade_ml": round(prob_ml * 100, 1),
        "classificacao": classificacao,
        "justificativa": justificativa,
        "fatores_positivos": positivos if positivos else ["Nenhum fator de destaque positivo registrado ainda."],
        "fatores_negativos": negativos if negativos else ["Nenhum fator crítico de penalização identificado."],
        "proxima_acao": proxima_acao,
    }