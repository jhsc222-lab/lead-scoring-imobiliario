import joblib
import pandas as pd
import streamlit as st
from treinar_modelo import FeatureEngineer

st.set_page_config(
    page_title="LeadScore AI — Inteligência Imobiliária",
    page_icon="🏢",
    layout="wide"
)

@st.cache_resource
def carregar_modelo():
    return joblib.load('modelo_lead_scoring.joblib')

modelo = carregar_modelo()

st.title("🏢 LeadScore AI — Preditor de Conversão Imobiliária")
st.markdown(
    "Insira os dados de atendimento e perfil do cliente para calcular a **probabilidade de fechamento** "
    "e receber a recomendação comercial em tempo real."
)
st.divider()

col1, col2 = st.columns(2)

with col1:
    st.subheader("📋 Perfil do Lead e Imóvel")
    canal_origem = st.selectbox(
        "Canal de Origem do Lead",
        ['Portal Imobiliário', 'Instagram/Facebook Ads', 'Google Search', 'Indicação', 'Site Próprio']
    )
    finalidade = st.selectbox(
        "Finalidade",
        ['Compra - Moradia', 'Compra - Investimento', 'Locação']
    )
    tipo_imovel = st.selectbox(
        "Tipo de Imóvel",
        ['Apartamento', 'Casa em Condomínio', 'Studio/Kitnet', 'Comercial']
    )
    renda_mensal = st.number_input(
        "Renda Mensal Declarada (R$)",
        min_value=1500.0, max_value=150000.0, value=9500.0, step=500.0
    )
    valor_imovel = st.number_input(
        "Valor do Imóvel de Interesse (R$)",
        min_value=1000.0, max_value=5000000.0, value=480000.0, step=10000.0
    )

with col2:
    st.subheader("⚡ Métricas de Atendimento e Funil")
    tempo_resposta_min = st.slider(
        "Tempo de Primeira Resposta do Corretor (minutos)",
        min_value=1, max_value=360, value=12
    )
    mensagens_trocadas = st.slider(
        "Quantidade de Mensagens Trocadas",
        min_value=0, max_value=40, value=8
    )
    dias_no_funil = st.slider(
        "Dias no Funil de Vendas",
        min_value=1, max_value=60, value=7
    )
    visita_realizada = st.toggle("Já realizou visita presencial/virtual?", value=True)
    simulacao_credito = st.toggle("Já realizou simulação de crédito/proposta?", value=False)

st.divider()

if st.button("🚀 Calcular Score do Lead", type="primary", use_container_width=True):
    entrada = pd.DataFrame([{
        'canal_origem': canal_origem,
        'finalidade': finalidade,
        'tipo_imovel': tipo_imovel,
        'renda_mensal': float(renda_mensal),
        'valor_imovel': float(valor_imovel),
        'tempo_resposta_min': float(tempo_resposta_min),
        'mensagens_trocadas': int(mensagens_trocadas),
        'visita_realizada': int(visita_realizada),
        'simulacao_credito': int(simulacao_credito),
        'dias_no_funil': int(dias_no_funil)
    }])

    probabilidade = modelo.predict_proba(entrada)[0][1]
    percentual = probabilidade * 100

    if percentual >= 65:
        status = "🔥 LEAD QUENTE (Alta Probabilidade)"
        acao = "Prioridade máxima! Acionar corretor sênior imediatamente para envio de proposta formal e fechamento."
    elif percentual >= 35:
        status = "🌤️ LEAD MORNO (Potencial Moderado)"
        acao = "Manter cadência de follow-up consultivo, oferecer opções similares e incentivar agendamento de visita."
    else:
        status = "❄️ LEAD FRIO (Baixa Probabilidade)"
        acao = "Mover para fluxo de nutrição automatizada (e-mail/WhatsApp) e revisar adequação de orçamento."

    res1, res2 = st.columns([1, 2])
    with res1:
        st.metric(label="Probabilidade de Fechamento", value=f"{percentual:.1f}%")
    with res2:
        st.subheader(status)
        st.info(f"**Ação Recomendada:** {acao}")

    razao = valor_imovel / renda_mensal
    st.caption(
        f"📊 Diagnóstico Técnico: Razão Valor/Renda = {razao:.1f}x | "
        f"SLA de Atendimento = {'Rápido (≤15m)' if tempo_resposta_min <= 15 else 'Lento (>15m)'}"
    )