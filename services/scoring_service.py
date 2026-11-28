import os
from typing import Dict
import joblib
import numpy as np
import pandas as pd
import streamlit as st

MODEL_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "modelo_lead_scoring.joblib",
)


def _treinar_modelo_em_memoria():
    """Treina um pipeline GradientBoosting leve direto na memória do servidor (imune a conflitos de pickle/joblib)."""
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder

    rng = np.random.default_rng(42)
    n = 400

    canais = ["Portal Imobiliário", "Instagram/Facebook Ads", "Google Search", "Indicação", "Site Próprio"]
    finalidades = ["Compra - Moradia", "Compra - Investimento", "Locação"]
    tipos = ["Apartamento", "Casa em Condomínio", "Studio/Kitnet", "Comercial"]
    pagamentos = ["Financiamento Bancário", "À vista", "FGTS + Financiamento", "Permuta"]
    urgencias = ["Imediata (até 30 dias)", "Média (1 a 3 meses)", "Baixa (+3 meses)"]

    df = pd.DataFrame({
        "canal_origem": rng.choice(canais, n),
        "finalidade": rng.choice(finalidades, n),
        "tipo_imovel": rng.choice(tipos, n),
        "renda_mensal": rng.uniform(3000, 45000, n),
        "valor_orcamento": rng.uniform(180000, 2500000, n),
        "forma_pagamento": rng.choice(pagamentos, n),
        "tempo_resposta_min": rng.integers(1, 240, n),
        "mensagens_trocadas": rng.integers(1, 30, n),
        "dias_no_funil": rng.integers(1, 90, n),
        "urgencia": rng.choice(urgencias, n),
        "visita_realizada": rng.integers(0, 2, n),
        "simulacao_credito": rng.integers(0, 2, n),
    })
    df["razao_renda_orcamento"] = df["renda_mensal"] / df["valor_orcamento"]

    logits = (
        -1.6
        + 1.35 * df["visita_realizada"]
        + 1.15 * df["simulacao_credito"]
        + np.where(df["tempo_resposta_min"] <= 15, 0.7, -0.3)
        + np.where(df["mensagens_trocadas"] >= 6, 0.65, -0.2)
        + np.where(df["urgencia"] == "Imediata (até 30 dias)", 0.75, np.where(df["urgencia"] == "Baixa (+3 meses)", -0.6, 0.0))
        + np.where(df["forma_pagamento"].isin(["À vista", "FGTS + Financiamento"]), 0.45, 0.0)
        + np.where(df["canal_origem"] == "Indicação", 0.4, 0.0)
        + np.clip(df["razao_renda_orcamento"] * 12.0, 0.0, 0.8)
    )
    probs = 1.0 / (1.0 + np.exp(-logits))
    y = rng.binomial(1, probs)

    cat_cols = ["canal_origem", "finalidade", "tipo_imovel", "forma_pagamento", "urgencia"]
    num_cols = [
        "renda_mensal",
        "valor_orcamento",
        "tempo_resposta_min",
        "mensagens_trocadas",
        "dias_no_funil",
        "visita_realizada",
        "simulacao_credito",
        "razao_renda_orcamento",
    ]

    prep = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), cat_cols),
            ("num", "passthrough", num_cols),
        ]
    )
    pipe = Pipeline([
        ("prep", prep),
        ("clf", GradientBoostingClassifier(random_state=42, n_estimators=80, max_depth=3)),
    ])
    pipe.fit(df, y)
    return pipe


@st.cache_resource
def carregar_pipeline_ml():
    """Tenta carregar o modelo serializado; se falhar por versão do Python/sklearn, treina em memória sem quebrar."""
    try:
        return joblib.load(MODEL_PATH)
    except Exception:
        try:
            return _treinar_modelo_em_memoria()
        except Exception:
            return None


def calcular_score_explicavel(dados: Dict) -> Dict:
    modelo = carregar_pipeline_ml()

    renda = float(dados.get("renda_mensal", 0.0))
    orcamento = float(dados.get("valor_orcamento", 1.0)) or 1.0
    razao_renda_orcamento = renda / orcamento

    entrada_df = pd.DataFrame([
        {
            "canal_origem": dados.get("canal_origem", "Site Próprio"),
            "finalidade": dados.get("finalidade", "Compra - Moradia"),
            "tipo_imovel": dados.get("tipo_imovel", "Apartamento"),
            "renda_mensal": renda,
            "valor_orcamento": orcamento,
            "forma_pagamento": dados.get("forma_pagamento", "Financiamento Bancário"),
            "tempo_resposta_min": int(dados.get("tempo_resposta_min", 15)),
            "mensagens_trocadas": int(dados.get("mensagens_trocadas", 1)),
            "dias_no_funil": int(dados.get("dias_no_funil", 1)),
            "urgencia": dados.get("urgencia", "Média (1 a 3 meses)"),
            "visita_realizada": int(bool(dados.get("visita_realizada", False))),
            "simulacao_credito": int(bool(dados.get("simulacao_credito", False))),
            "razao_renda_orcamento": razao_renda_orcamento,
        }
    ])

    if modelo is not None:
        try:
            if hasattr(modelo, "feature_names_in_"):
                for col in modelo.feature_names_in_:
                    if col not in entrada_df.columns:
                        entrada_df[col] = 0
                entrada_df = entrada_df[list(modelo.feature_names_in_)]
            prob = float(modelo.predict_proba(entrada_df)[0][1])
            score = round(prob * 100.0, 1)
        except Exception:
            score = _score_heuristico_fallback(dados, razao_renda_orcamento)
    else:
        score = _score_heuristico_fallback(dados, razao_renda_orcamento)

    if score >= 70.0:
        classificacao = "LEAD QUENTE"
        proxima_acao = "Contato telefônico imediato e agendamento prioritário de visita / proposta."
    elif score >= 40.0:
        classificacao = "LEAD MORNO"
        proxima_acao = "Enviar seleção de 3 imóveis aderentes via WhatsApp e propor simulação de crédito."
    else:
        classificacao = "LEAD FRIO"
        proxima_acao = "Incluir em régua automatizada de nutrição e validar janela real de compra."

    fatores_positivos = []
    fatores_negativos = []

    if dados.get("visita_realizada"):
        fatores_positivos.append("Visita presencial ou virtual já realizada (alto comprometimento).")
    else:
        fatores_negativos.append("Ainda não realizou visita a nenhum imóvel.")

    if dados.get("simulacao_credito"):
        fatores_positivos.append("Simulação de crédito ou proposta comercial já iniciada.")
    else:
        fatores_negativos.append("Sem análise de crédito iniciada até o momento.")

    tempo_resp = int(dados.get("tempo_resposta_min", 15))
    if tempo_resp <= 15:
        fatores_positivos.append(f"Atendimento ágil na 1ª resposta ({tempo_resp} min).")
    elif tempo_resp > 60:
        fatores_negativos.append(f"Tempo de primeira resposta elevado ({tempo_resp} min).")

    msgs = int(dados.get("mensagens_trocadas", 1))
    if msgs >= 6:
        fatores_positivos.append(f"Alto engajamento na conversa ({msgs} mensagens trocadas).")
    elif msgs <= 2:
        fatores_negativos.append(f"Baixa interação registrada ({msgs} mensagem(ns)).")

    urgencia = str(dados.get("urgencia", ""))
    if "Imediata" in urgencia:
        fatores_positivos.append("Janela de decisão imediata (até 30 dias).")
    elif "Baixa" in urgencia:
        fatores_negativos.append("Prazo de decisão longo (+3 meses).")

    if dados.get("forma_pagamento") in ["À vista", "FGTS + Financiamento"]:
        fatores_positivos.append(f"Condição de pagamento favorável ({dados.get('forma_pagamento')}).")

    if not fatores_positivos:
        fatores_positivos.append("Perfil cadastrado dentro dos parâmetros básicos do funil.")
    if not fatores_negativos:
        fatores_negativos.append("Nenhum gargalo crítico identificado nesta etapa.")

    justificativa = (
        f"Score calculado em {score}/100 pts ({classificacao}) considerando engajamento "
        f"({msgs} msgs), SLA de {tempo_resp} min e aderência financeira."
    )

    return {
        "score": score,
        "classificacao": classificacao,
        "justificativa": justificativa,
        "proxima_acao": proxima_acao,
        "fatores_positivos": fatores_positivos,
        "fatores_negativos": fatores_negativos,
    }


def _score_heuristico_fallback(dados: Dict, razao_renda_orcamento: float) -> float:
    pts = 30.0
    if dados.get("visita_realizada"):
        pts += 22.0
    if dados.get("simulacao_credito"):
        pts += 20.0
    if int(dados.get("tempo_resposta_min", 30)) <= 15:
        pts += 10.0
    if int(dados.get("mensagens_trocadas", 0)) >= 6:
        pts += 10.0
    if "Imediata" in str(dados.get("urgencia", "")):
        pts += 10.0
    if dados.get("forma_pagamento") == "À vista":
        pts += 8.0
    if razao_renda_orcamento >= 0.02:
        pts += 5.0
    return round(min(max(pts, 5.0), 99.0), 1)