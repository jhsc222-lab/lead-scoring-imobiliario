from datetime import datetime, timedelta
import pandas as pd
import plotly.express as px
import streamlit as st
from database.connection import Base, engine, get_db
from database.models import Corretor, HistoricoAtividade, Imovel, Lead, Usuario
from modules.imoveis_view import render_catalogo_imoveis
from modules.leads_view import render_gestao_leads
from services.auth_service import (
    autenticar_usuario,
    cadastrar_primeiro_acesso,
    gerar_hash_senha,
    gerar_token_recuperacao,
    inicializar_admin_padrao,
    redefinir_senha_com_token,
    registrar_auditoria,
)
from services.lead_service import listar_leads_visiveis
from services.scoring_service import calcular_score_explicavel
from utils.theme import (
    PALETTE,
    aplicar_tema_saas,
    badge_html,
    mascarar_email,
    mascarar_telefone,
    render_empty_state,
    render_kpi_card,
    render_page_header,
)

try:
    from modules.kanban_view import render_funil_kanban
    HAS_KANBAN = True
except Exception:
    HAS_KANBAN = False

try:
    from modules.agenda_view import render_agenda_followup
    HAS_AGENDA = True
except Exception:
    HAS_AGENDA = False

st.set_page_config(
    page_title="ImobiCore AI — Plataforma de Inteligência Comercial",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

Base.metadata.create_all(bind=engine)
db = get_db()
inicializar_admin_padrao(db)
aplicar_tema_saas()

if "modo_privacidade" not in st.session_state:
    st.session_state["modo_privacidade"] = True


def _iniciais_usuario(nome: str) -> str:
    partes = [p[0].upper() for p in (nome or "U").split() if p]
    return "".join(partes[:2]) if partes else "U"


def _alerta_saas(texto: str, tipo: str = "accent"):
    cores = {
        "accent": (PALETTE["accent"], PALETTE["accent_soft"]),
        "warning": (PALETTE["warning"], PALETTE["warning_bg"]),
        "danger": (PALETTE["danger"], PALETTE["danger_bg"]),
        "success": (PALETTE["success"], PALETTE["success_bg"]),
    }
    borda, fundo = cores.get(tipo, cores["accent"])
    st.markdown(
        f"""
        <div style="background:{fundo}; border:1px solid {borda}44; border-left:4px solid {borda};
                    color:{PALETTE['text_primary']}; padding:0.85rem 1rem; border-radius:8px;
                    font-size:0.9rem; line-height:1.45; margin-bottom:0.75rem;">
            {texto}
        </div>
        """,
        unsafe_allow_html=True,
    )


def tela_login():
    st.markdown("<div style='height: 3vh;'></div>", unsafe_allow_html=True)
    _, col_centro, _ = st.columns([1, 1.45, 1])

    with col_centro:
        st.markdown(
            f"""
            <div style="text-align:center; margin-bottom:1.5rem;">
                <div style="display:inline-flex; align-items:center; justify-content:center;
                            width:48px; height:48px; border-radius:12px;
                            background:linear-gradient(135deg, {PALETTE['accent']}, #4F46E5);
                            color:#FFF; font-weight:700; font-size:1.3rem; margin-bottom:0.8rem;">
                    ◈
                </div>
                <div style="font-size:1.65rem; font-weight:700; color:{PALETTE['text_primary']}; letter-spacing:-0.02em;">
                    ImobiCore AI
                </div>
                <div style="font-size:0.9rem; color:{PALETTE['text_secondary']}; margin-top:4px;">
                    Plataforma de Inteligência Comercial e Lead Scoring Imobiliário
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        aba_login, aba_cadastro, aba_recuperar = st.tabs([
            "Acesso ao Sistema",
            "Primeiro Acesso",
            "Recuperar Senha",
        ])

        with aba_login:
            with st.form("form_login"):
                email = st.text_input("E-mail corporativo", placeholder="Digite seu e-mail")
                senha = st.text_input("Senha", type="password", placeholder="Digite sua senha")
                st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
                entrar = st.form_submit_button("Entrar na Plataforma", type="primary", use_container_width=True)

                if entrar:
                    with st.spinner("Autenticando..."):
                        user = autenticar_usuario(db, email, senha)
                    if user:
                        st.session_state["usuario_id"] = user.id
                        st.session_state["usuario_nome"] = user.nome
                        st.session_state["usuario_perfil"] = user.perfil
                        st.rerun()
                    else:
                        st.error("Credenciais inválidas ou conta inativa.")

        with aba_cadastro:
            st.caption("Crie uma conta de demonstração (perfil Visitante — somente visualização e simulação).")
            with st.form("form_primeiro_acesso"):
                nome_novo = st.text_input("Nome completo", placeholder="Ex: Maria Silva")
                email_novo = st.text_input("Seu e-mail", placeholder="Ex: maria@email.com")
                c_s1, c_s2 = st.columns(2)
                senha_nova = c_s1.text_input("Crie uma senha (mín. 6 caracteres)", type="password")
                senha_conf = c_s2.text_input("Confirme a senha", type="password")
                st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)
                criar = st.form_submit_button("Criar Conta de Acesso", type="primary", use_container_width=True)

                if criar:
                    if senha_nova != senha_conf:
                        st.error("As senhas digitadas não conferem.")
                    else:
                        ok, msg = cadastrar_primeiro_acesso(db, nome_novo, email_novo, senha_nova)
                        if ok:
                            st.success(msg)
                        else:
                            st.error(msg)

        with aba_recuperar:
            st.markdown("Solicite um código de verificação para redefinição de senha.")
            email_rec = st.text_input("E-mail cadastrado", key="email_rec")
            if st.button("Solicitar Código", use_container_width=True):
                token = gerar_token_recuperacao(db, email_rec)
                if token:
                    st.success("Se o e-mail estiver ativo na base, um código de validação foi gerado pelo administrador.")
                else:
                    st.error("Não foi possível validar o e-mail informado.")

            st.divider()
            with st.form("form_redefinir"):
                token_in = st.text_input("Código de verificação")
                nova_senha = st.text_input("Nova senha (mínimo 6 caracteres)", type="password")
                confirmar = st.form_submit_button("Confirmar Nova Senha", type="primary", use_container_width=True)
                if confirmar:
                    if len(nova_senha) < 6:
                        st.warning("Utilize no mínimo 6 caracteres.")
                    elif redefinir_senha_com_token(db, email_rec, token_in, nova_senha):
                        st.success("Senha atualizada com sucesso.")
                    else:
                        st.error("Código inválido ou expirado.")


def render_dashboard_executivo(usuario_logado: Usuario):
    render_page_header(
        "Dashboard Executivo",
        "Indicadores comerciais em tempo real extraídos diretamente da operação.",
        categoria="Gestão Comercial",
    )

    leads = listar_leads_visiveis(db, usuario_logado)
    corretores = db.query(Corretor).all()
    mapa_corretores = {c.id: c.usuario.nome for c in corretores if c.usuario}

    with st.container(border=True):
        f1, f2, f3, f4 = st.columns(4)
        periodo = f1.selectbox("Período", ["Todo o histórico", "Últimos 7 dias", "Últimos 30 dias", "Últimos 90 dias"])
        origens = ["Todas"] + sorted(list({l.canal_origem for l in leads if l.canal_origem}))
        filtro_origem = f2.selectbox("Origem", origens)
        filtro_status = f3.selectbox("Situação", ["Todas", "Ativo", "Qualificado", "Convertido", "Perdido"])
        opcoes_corr = ["Todos"] + list(mapa_corretores.values())
        filtro_corr = f4.selectbox(
            "Corretor",
            opcoes_corr,
            disabled=(usuario_logado.perfil == "CORRETOR"),
        )

    leads_f = leads
    if periodo != "Todo o histórico":
        dias_map = {"Últimos 7 dias": 7, "Últimos 30 dias": 30, "Últimos 90 dias": 90}
        corte = datetime.utcnow() - timedelta(days=dias_map[periodo])
        leads_f = [l for l in leads_f if l.criado_em and l.criado_em >= corte]
    if filtro_origem != "Todas":
        leads_f = [l for l in leads_f if l.canal_origem == filtro_origem]
    if filtro_status != "Todas":
        leads_f = [l for l in leads_f if l.status_comercial == filtro_status]
    if filtro_corr != "Todos":
        leads_f = [l for l in leads_f if mapa_corretores.get(l.corretor_id) == filtro_corr]

    total = len(leads_f)
    quentes = sum(1 for l in leads_f if l.classificacao_atual == "LEAD QUENTE")
    mornos = sum(1 for l in leads_f if l.classificacao_atual == "LEAD MORNO")
    frios = sum(1 for l in leads_f if l.classificacao_atual == "LEAD FRIO")
    convertidos = sum(1 for l in leads_f if l.status_comercial == "Convertido")
    perdidos = sum(1 for l in leads_f if l.status_comercial == "Perdido")
    taxa_conv = (convertidos / total * 100.0) if total > 0 else 0.0
    sla_medio = (sum(l.tempo_resposta_min or 0 for l in leads_f) / total) if total > 0 else 0.0
    pipeline_valor = sum(l.valor_orcamento or 0 for l in leads_f if l.status_comercial not in ["Convertido", "Perdido"])

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Total de Leads", f"{total}", "Base filtrada ativa no CRM", delta="Base Real", cor_delta="neutral")
    with k2:
        render_kpi_card("Leads Quentes", f"{quentes}", f"{mornos} mornos · {frios} frios", delta="Alta Prioridade", cor_delta="danger")
    with k3:
        render_kpi_card("Taxa de Conversão", f"{taxa_conv:.1f}%", f"{convertidos} convertido(s) · {perdidos} perdido(s)", delta="Fechamentos", cor_delta="positive")
    with k4:
        render_kpi_card("SLA Médio de Resposta", f"{sla_medio:.0f} min", f"Volume ativo: R$ {pipeline_valor:,.0f}", delta="Atendimento", cor_delta="warning" if sla_medio > 30 else "positive")

    st.markdown("<div style='height:0.75rem;'></div>", unsafe_allow_html=True)

    if total == 0:
        render_empty_state(
            "Nenhum dado disponível para os filtros selecionados",
            "Cadastre novos leads no módulo Gestão de Leads (CRM) ou amplie o período de filtro acima para visualizar os gráficos.",
        )
        return

    df_leads = pd.DataFrame([
        {
            "Data": l.criado_em.date() if l.criado_em else datetime.utcnow().date(),
            "Origem": l.canal_origem or "Não informado",
            "Classificação": l.classificacao_atual or "LEAD FRIO",
            "Status": l.status_comercial or "Ativo",
            "Corretor": mapa_corretores.get(l.corretor_id, "Não atribuído"),
            "Orçamento": l.valor_orcamento or 0.0,
            "Score": l.score_atual or 0.0,
        }
        for l in leads_f
    ])

    g1, g2 = st.columns(2)
    with g1:
        with st.container(border=True):
            st.subheader("Distribuição por Origem")
            origem_df = df_leads.groupby("Origem", as_index=False).size().rename(columns={"size": "Leads"})
            fig_orig = px.bar(
                origem_df,
                x="Origem",
                y="Leads",
                color_discrete_sequence=[PALETTE["accent"]],
                template="plotly_dark",
            )
            fig_orig.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10),
                height=310,
            )
            st.plotly_chart(fig_orig, use_container_width=True)

    with g2:
        with st.container(border=True):
            st.subheader("Qualificação por Temperatura (IA)")
            temp_df = df_leads.groupby("Classificação", as_index=False).size().rename(columns={"size": "Quantidade"})
            fig_temp = px.pie(
                temp_df,
                names="Classificação",
                values="Quantidade",
                hole=0.58,
                color="Classificação",
                color_discrete_map={
                    "LEAD QUENTE": PALETTE["danger"],
                    "LEAD MORNO": PALETTE["warning"],
                    "LEAD FRIO": "#60A5FA",
                },
                template="plotly_dark",
            )
            fig_temp.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10),
                height=310,
            )
            st.plotly_chart(fig_temp, use_container_width=True)

    g3, g4 = st.columns([1.4, 1])
    with g3:
        with st.container(border=True):
            st.subheader("Evolução de Oportunidades por Período")
            evo_df = df_leads.groupby("Data", as_index=False).size().rename(columns={"size": "Novos Leads"})
            fig_evo = px.area(
                evo_df,
                x="Data",
                y="Novos Leads",
                color_discrete_sequence=[PALETTE["accent"]],
                template="plotly_dark",
            )
            fig_evo.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10),
                height=290,
            )
            st.plotly_chart(fig_evo, use_container_width=True)

    with g4:
        with st.container(border=True):
            st.subheader("Desempenho por Corretor")
            perf_df = (
                df_leads.groupby("Corretor", as_index=False)
                .agg(Leads=("Score", "count"), Score_Medio=("Score", "mean"))
                .sort_values(by="Leads", ascending=False)
            )
            perf_df["Score_Medio"] = perf_df["Score_Medio"].round(1)
            st.dataframe(perf_df, use_container_width=True, hide_index=True, height=290)


def render_leads_somente_leitura(usuario_logado: Usuario):
    render_page_header(
        "Gestão de Leads (CRM) — Consulta",
        "Visualização da carteira de clientes qualificados (Modo Visitante: edição bloqueada).",
        categoria="Gestão Comercial",
    )
    leads = listar_leads_visiveis(db, usuario_logado)
    if not leads:
        render_empty_state("Nenhum lead cadastrado na base", "Aguarde a equipe comercial registrar leads.")
        return

    df = pd.DataFrame([
        {
            "ID": l.id,
            "Cliente": l.nome_completo,
            "Contato": mascarar_telefone(l.telefone, forcar=True),
            "E-mail": mascarar_email(l.email, forcar=True),
            "Interesse": f"{l.finalidade} · {l.tipo_imovel}",
            "Orçamento": f"R$ {l.valor_orcamento:,.0f}",
            "Score IA": f"{l.score_atual:.0f} pts",
            "Classificação": l.classificacao_atual,
            "Status": l.status_comercial,
        }
        for l in leads
    ])
    st.dataframe(df, use_container_width=True, hide_index=True)


def render_imoveis_somente_leitura():
    render_page_header(
        "Carteira de Imóveis — Consulta",
        "Catálogo de imóveis disponíveis para correspondência com leads (Modo Visitante: edição bloqueada).",
        categoria="Gestão Comercial",
    )
    imoveis = db.query(Imovel).all()
    if not imoveis:
        render_empty_state("Nenhum imóvel cadastrado", "A carteira de imóveis ainda está vazia.")
        return

    df = pd.DataFrame([
        {
            "Código": i.codigo_referencia or f"IMV-{i.id}",
            "Título": i.titulo,
            "Tipo": i.tipo_imovel,
            "Finalidade": i.finalidade,
            "Bairro / Cidade": f"{i.bairro} - {i.cidade}",
            "Valor": f"R$ {i.valor:,.0f}",
            "Status": i.status,
        }
        for i in imoveis
    ])
    st.dataframe(df, use_container_width=True, hide_index=True)


def render_simulador_ia():
    render_page_header(
        "Simulador de Lead Scoring (IA)",
        "Avalie cenários em tempo real com o modelo Gradient Boosting e inspecione os fatores determinantes.",
        categoria="Inteligência Artificial",
    )

    col_form, col_res = st.columns([1.25, 1])

    with col_form:
        with st.form("form_simulador_saas"):
            st.markdown("#### 1. Perfil Imobiliário e Financeiro")
            c1, c2 = st.columns(2)
            canal_origem = c1.selectbox(
                "Canal de Origem",
                ["Portal Imobiliário", "Instagram/Facebook Ads", "Google Search", "Indicação", "Site Próprio"],
            )
            finalidade = c2.selectbox("Finalidade", ["Compra - Moradia", "Compra - Investimento", "Locação"])
            tipo_imovel = c1.selectbox("Tipo de Imóvel", ["Apartamento", "Casa em Condomínio", "Studio/Kitnet", "Comercial"])
            forma_pagamento = c2.selectbox(
                "Forma de Pagamento",
                ["Financiamento Bancário", "À vista", "FGTS + Financiamento", "Permuta"],
            )
            renda_mensal = c1.number_input("Renda Mensal (R$)", min_value=1500.0, max_value=250000.0, value=9500.0, step=500.0)
            valor_orcamento = c2.number_input("Orçamento do Imóvel (R$)", min_value=1000.0, max_value=10000000.0, value=480000.0, step=10000.0)

            st.divider()
            st.markdown("#### 2. Métricas de Atendimento e Engajamento")
            c3, c4 = st.columns(2)
            tempo_resposta_min = c3.number_input("Tempo de 1ª Resposta (min)", min_value=1, max_value=1440, value=12)
            mensagens_trocadas = c4.number_input("Mensagens Trocadas", min_value=0, max_value=100, value=8)
            dias_no_funil = c3.number_input("Dias no Funil", min_value=1, max_value=180, value=7)
            urgencia = c4.selectbox("Urgência", ["Imediata (até 30 dias)", "Média (1 a 3 meses)", "Baixa (+3 meses)"])

            visita_realizada = st.checkbox("Visita presencial ou virtual já realizada", value=True)
            simulacao_credito = st.checkbox("Simulação de crédito ou proposta iniciada", value=False)

            st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
            simular = st.form_submit_button("Calcular Pontuação e Diagnóstico", type="primary", use_container_width=True)

    with col_res:
        if simular:
            resultado = calcular_score_explicavel({
                "canal_origem": canal_origem,
                "finalidade": finalidade,
                "tipo_imovel": tipo_imovel,
                "renda_mensal": renda_mensal,
                "valor_orcamento": valor_orcamento,
                "forma_pagamento": forma_pagamento,
                "tempo_resposta_min": tempo_resposta_min,
                "mensagens_trocadas": mensagens_trocadas,
                "dias_no_funil": dias_no_funil,
                "urgencia": urgencia,
                "visita_realizada": visita_realizada,
                "simulacao_credito": simulacao_credito,
            })

            tipo_badge = "quente" if "QUENTE" in resultado["classificacao"] else ("morno" if "MORNO" in resultado["classificacao"] else "frio")
            with st.container(border=True):
                st.markdown(badge_html(resultado["classificacao"], tipo_badge), unsafe_allow_html=True)
                st.markdown(
                    f"<div style='font-size:2.6rem; font-weight:700; margin:0.5rem 0;'>{resultado['score']} <span style='font-size:1rem; color:{PALETTE['text_secondary']};'>/ 100 pts</span></div>",
                    unsafe_allow_html=True,
                )
                st.caption(resultado["justificativa"])
                st.divider()
                st.markdown("**Próxima Ação Comercial Recomendada**")
                _alerta_saas(resultado["proxima_acao"], tipo="accent")

            with st.container(border=True):
                st.markdown("**Fatores Positivos**")
                for f in resultado["fatores_positivos"]:
                    st.markdown(f"• {f}")
                st.divider()
                st.markdown("**Fatores de Atenção**")
                for f in resultado["fatores_negativos"]:
                    st.markdown(f"• {f}")
        else:
            render_empty_state(
                "Aguardando parâmetros de simulação",
                "Preencha o perfil financeiro e as métricas de atendimento ao lado para gerar o diagnóstico explicável do modelo.",
            )


def render_recomendacoes_inteligentes(usuario_logado: Usuario):
    render_page_header(
        "Central de Recomendações Inteligentes",
        "Priorização automática da carteira ativa com base no Score IA e tempo sem contato.",
        categoria="Inteligência Artificial",
    )
    leads = [l for l in listar_leads_visiveis(db, usuario_logado) if l.status_comercial not in ["Convertido", "Perdido"]]

    if not leads:
        render_empty_state(
            "Nenhum lead ativo para priorizar",
            "Cadastre leads no CRM para receber recomendações automatizadas de abordagem.",
        )
        return

    leads_ordenados = sorted(leads, key=lambda x: x.score_atual or 0, reverse=True)
    for l in leads_ordenados[:15]:
        tipo_b = "quente" if l.classificacao_atual == "LEAD QUENTE" else ("morno" if l.classificacao_atual == "LEAD MORNO" else "frio")
        with st.container(border=True):
            c1, c2, c3 = st.columns([2.2, 2.5, 1.1])
            c1.markdown(
                f"**{l.nome_completo}** (`#{l.id}`)<br>"
                f"<span style='color:{PALETTE['text_secondary']}; font-size:0.85rem;'>{l.tipo_imovel} · R$ {l.valor_orcamento:,.0f}</span>",
                unsafe_allow_html=True,
            )
            ultima_p = l.pontuacoes[-1] if l.pontuacoes else None
            rec_texto = ultima_p.recomendacao if ultima_p else "Atualizar interações para gerar recomendação."
            c2.markdown(f"**Ação Sugerida:** {rec_texto}")
            c3.markdown(
                f"{badge_html(f'{l.score_atual:.0f} pts', tipo_b)}<br>"
                f"<span style='font-size:0.78rem; color:{PALETTE['text_secondary']};'>{l.classificacao_atual}</span>",
                unsafe_allow_html=True,
            )


def render_usuarios_corretores(usuario_atual: Usuario):
    render_page_header(
        "Gestão de Usuários e Permissões",
        "Gerencie contas, promova visitantes a Gestor ou Administrador e controle o acesso da equipe.",
        categoria="Administração",
    )

    if usuario_atual.perfil != "ADMINISTRADOR":
        _alerta_saas("Acesso negado: área exclusiva do Administrador.", tipo="danger")
        return

    tab_lista, tab_permissoes, tab_novo = st.tabs([
        "Equipe e Visitantes",
        "Promover / Alterar Perfil",
        "Novo Usuário",
    ])

    with tab_lista:
        f_busca, f_perfil = st.columns([2.5, 1.5])
        busca_txt = f_busca.text_input("Buscar usuário por nome ou e-mail", placeholder="Digite para filtrar...", key="busca_usr")
        filtro_p = f_perfil.selectbox("Filtrar por Perfil", ["Todos", "VISITANTE", "CORRETOR", "GESTOR", "ADMINISTRADOR"], key="filtro_p_usr")

        usuarios = db.query(Usuario).all()
        if filtro_p != "Todos":
            usuarios = [u for u in usuarios if u.perfil == filtro_p]
        if busca_txt.strip():
            termo = busca_txt.strip().lower()
            usuarios = [u for u in usuarios if termo in (u.nome or "").lower() or termo in (u.email or "").lower()]

        for u in usuarios:
            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([2.6, 1.5, 1.1, 1.4])
                iniciais = _iniciais_usuario(u.nome)
                c1.markdown(
                    f"""
                    <div style="display:flex; align-items:center; gap:12px;">
                        <div style="width:40px; height:40px; border-radius:50%; background:{PALETTE['accent_soft']};
                                    color:{PALETTE['accent']}; border:1px solid {PALETTE['accent']}44;
                                    display:flex; align-items:center; justify-content:center;
                                    font-weight:700; font-size:0.86rem; flex-shrink:0;">{iniciais}</div>
                        <div>
                            <div style="font-weight:600; font-size:0.95rem;">{u.nome}</div>
                            <div style="font-size:0.8rem; color:{PALETTE['text_secondary']};">{mascarar_email(u.email)}</div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                c2.markdown(f"<span style='font-size:0.75rem; color:{PALETTE['text_secondary']};'>PERFIL</span><br><strong>{u.perfil}</strong>", unsafe_allow_html=True)
                c3.markdown(
                    badge_html("Ativo" if u.ativo else "Inativo", "ativo" if u.ativo else "inativo"),
                    unsafe_allow_html=True,
                )
                if u.id != usuario_atual.id:
                    novo_st = not u.ativo
                    if c4.button("Desativar" if u.ativo else "Reativar", key=f"usr_tgl_{u.id}", use_container_width=True):
                        u.ativo = novo_st
                        db.commit()
                        registrar_auditoria(db, usuario_atual.id, "STATUS_USUARIO", "Usuario", u.id, f"Ativo={novo_st}")
                        st.rerun()

    with tab_permissoes:
        st.subheader("Promover Visitante ou Alterar Perfil de Acesso")
        outros_usuarios = [u for u in db.query(Usuario).all() if u.id != usuario_atual.id]

        if not outros_usuarios:
            render_empty_state(
                "Nenhum outro usuário cadastrado",
                "Quando colegas criarem conta pelo Primeiro Acesso, eles aparecerão aqui para promoção.",
            )
        else:
            with st.form("form_alterar_perfil"):
                opcoes_u = {
                    f"{u.nome} ({mascarar_email(u.email)}) — Atual: {u.perfil}": u
                    for u in outros_usuarios
                }
                selecionado_label = st.selectbox("Selecione o Usuário *", list(opcoes_u.keys()))
                usuario_alvo = opcoes_u[selecionado_label]

                perfis_disp = ["VISITANTE", "CORRETOR", "GESTOR", "ADMINISTRADOR"]
                idx_atual = perfis_disp.index(usuario_alvo.perfil) if usuario_alvo.perfil in perfis_disp else 0
                novo_perfil = st.selectbox("Novo Perfil de Acesso *", perfis_disp, index=idx_atual)

                st.divider()
                st.markdown("#### Dados Comerciais (Opcional — para Gestor ou Corretor)")
                c_p1, c_p2 = st.columns(2)
                creci_edit = c_p1.text_input("Registro CRECI", placeholder="Ex: 123456-F")
                regiao_edit = c_p2.text_input("Região de Atuação", placeholder="Ex: Zona Sul, Pinheiros")

                if st.form_submit_button("Salvar Novo Perfil", type="primary", use_container_width=True):
                    perfil_anterior = usuario_alvo.perfil
                    usuario_alvo.perfil = novo_perfil

                    if novo_perfil in ["CORRETOR", "GESTOR"]:
                        corr_existente = db.query(Corretor).filter(Corretor.usuario_id == usuario_alvo.id).first()
                        if not corr_existente:
                            db.add(Corretor(
                                usuario_id=usuario_alvo.id,
                                creci=creci_edit.strip() or "Em registro",
                                especialidade_regiao=regiao_edit.strip() or "Geral",
                                meta_mensal_vendas=3,
                            ))
                        else:
                            if creci_edit.strip():
                                corr_existente.creci = creci_edit.strip()
                            if regiao_edit.strip():
                                corr_existente.especialidade_regiao = regiao_edit.strip()

                    db.commit()
                    registrar_auditoria(
                        db,
                        usuario_atual.id,
                        "ALTERAR_PERFIL",
                        "Usuario",
                        usuario_alvo.id,
                        f"{perfil_anterior} -> {novo_perfil}",
                    )
                    st.success(f"Perfil de {usuario_alvo.nome} alterado de {perfil_anterior} para {novo_perfil}!")
                    st.rerun()

    with tab_novo:
        with st.form("form_usuario_saas"):
            st.markdown("#### 1. Credenciais e Nível de Acesso")
            c1, c2 = st.columns(2)
            nome = c1.text_input("Nome Completo *")
            email = c2.text_input("E-mail Corporativo *")
            senha = c1.text_input("Senha Inicial *", type="password")
            perfil = c2.selectbox("Perfil de Acesso *", ["CORRETOR", "GESTOR", "VISITANTE", "ADMINISTRADOR"])

            st.divider()
            st.markdown("#### 2. Dados Comerciais (Corretores e Gestores)")
            c3, c4 = st.columns(2)
            creci = c3.text_input("Registro CRECI")
            telefone = c4.text_input("Telefone / WhatsApp")
            regiao = c3.text_input("Região de Atuação", placeholder="Ex: Zona Sul, Pinheiros")
            meta = c4.number_input("Meta Mensal de Vendas", min_value=1, max_value=50, value=3)

            if st.form_submit_button("Cadastrar Membro da Equipe", type="primary", use_container_width=True):
                if not nome or not email or len(senha) < 6:
                    st.error("Informe nome, e-mail e senha com pelo menos 6 caracteres.")
                elif db.query(Usuario).filter(Usuario.email == email.strip().lower()).first():
                    st.error("E-mail já cadastrado no sistema.")
                else:
                    novo_u = Usuario(
                        nome=nome.strip(),
                        email=email.strip().lower(),
                        senha_hash=gerar_hash_senha(senha),
                        perfil=perfil,
                        ativo=True,
                    )
                    db.add(novo_u)
                    db.flush()
                    if perfil in ["CORRETOR", "GESTOR"]:
                        db.add(Corretor(
                            usuario_id=novo_u.id,
                            creci=creci.strip(),
                            telefone=telefone.strip(),
                            especialidade_regiao=regiao.strip(),
                            meta_mensal_vendas=int(meta),
                        ))
                    db.commit()
                    registrar_auditoria(db, usuario_atual.id, "CRIAR_USUARIO", "Usuario", novo_u.id, f"Perfil={perfil}")
                    st.success(f"Usuário {nome} cadastrado com sucesso.")


def render_auditoria_lgpd(usuario_atual: Usuario):
    render_page_header(
        "Auditoria e Conformidade LGPD",
        "Trilha imutável de operações críticas, criptografia PBKDF2 e mascaramento de dados.",
        categoria="Administração",
    )

    if usuario_atual.perfil != "ADMINISTRADOR":
        _alerta_saas("Acesso negado: área exclusiva do Administrador.", tipo="danger")
        return

    logs = db.query(HistoricoAtividade).order_by(HistoricoAtividade.criado_em.desc()).limit(100).all()
    k1, k2, k3 = st.columns(3)
    with k1:
        render_kpi_card("Eventos Auditados", f"{len(logs)}", "Últimos 100 registros", delta="Ativo", cor_delta="positive")
    with k2:
        render_kpi_card("Criptografia de Senhas", "PBKDF2-SHA256", "120.000 iterações + Salt", delta="Seguro", cor_delta="positive")
    with k3:
        consentidos = db.query(Lead).filter(Lead.consentimento_lgpd == True).count()
        render_kpi_card("Leads com Base Legal", f"{consentidos}", "Consentimento registrado", delta="LGPD", cor_delta="neutral")

    if not logs:
        render_empty_state("Nenhum evento registrado", "As operações do sistema aparecerão aqui automaticamente.")
    else:
        df_logs = pd.DataFrame([
            {
                "Data/Hora": l.criado_em.strftime("%d/%m/%Y %H:%M:%S"),
                "Usuário ID": l.usuario_id or "Sistema",
                "Ação": l.acao,
                "Entidade": f"{l.entidade} #{l.entidade_id or '-'}",
                "Detalhes": l.detalhes or "-",
            }
            for l in logs
        ])
        st.dataframe(df_logs, use_container_width=True, hide_index=True)


def render_configuracoes(usuario_atual: Usuario):
    render_page_header(
        "Configurações da Conta e Segurança",
        "Defina seu e-mail e senha exclusivos para apresentação e operação.",
        categoria="Administração",
    )
    if usuario_atual.perfil != "ADMINISTRADOR":
        _alerta_saas("Acesso negado: somente o Administrador pode alterar configurações do sistema.", tipo="danger")
        return

    with st.container(border=True):
        st.subheader("Atualizar Credenciais de Acesso")
        with st.form("form_trocar_credenciais"):
            novo_email = st.text_input("E-mail de Acesso", value=usuario_atual.email)
            nova_s = st.text_input("Nova Senha (mínimo 6 caracteres)", type="password")
            conf_s = st.text_input("Confirmar Nova Senha", type="password")
            if st.form_submit_button("Salvar Novas Credenciais", type="primary"):
                if not novo_email.strip() or "@" not in novo_email:
                    st.error("Informe um e-mail válido.")
                elif len(nova_s) < 6 or nova_s != conf_s:
                    st.error("As senhas não conferem ou possuem menos de 6 caracteres.")
                else:
                    usuario_atual.email = novo_email.strip().lower()
                    usuario_atual.senha_hash = gerar_hash_senha(nova_s)
                    db.commit()
                    registrar_auditoria(
                        db,
                        usuario_atual.id,
                        "ATUALIZAR_CREDENCIAIS",
                        "Usuario",
                        usuario_atual.id,
                        f"E-mail atualizado ({mascarar_email(usuario_atual.email, forcar=True)})",
                    )
                    st.success("E-mail e senha atualizados com criptografia PBKDF2!")


if "usuario_id" not in st.session_state:
    tela_login()
else:
    usuario_logado = db.query(Usuario).filter(Usuario.id == st.session_state["usuario_id"]).first()
    if not usuario_logado or not usuario_logado.ativo:
        st.session_state.clear()
        st.rerun()

    eh_visitante = usuario_logado.perfil == "VISITANTE"
    eh_admin = usuario_logado.perfil == "ADMINISTRADOR"

    if eh_visitante:
        st.session_state["modo_privacidade"] = True

    if "pagina_ativa" not in st.session_state:
        st.session_state["pagina_ativa"] = "Dashboard"

    with st.sidebar:
        st.markdown(
            f"""
            <div style="display:flex; align-items:center; gap:10px; padding:4px 0 14px 0; border-bottom:1px solid {PALETTE['border']};">
                <div style="width:34px; height:34px; border-radius:9px; background:linear-gradient(135deg, {PALETTE['accent']}, #4F46E5);
                            color:#FFF; display:flex; align-items:center; justify-content:center; font-weight:700;">◈</div>
                <div>
                    <div style="font-weight:700; font-size:1.05rem; color:{PALETTE['text_primary']}; line-height:1.1;">ImobiCore AI</div>
                    <div style="font-size:0.72rem; color:{PALETTE['text_secondary']};">Real Estate Intelligence</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        iniciais = _iniciais_usuario(usuario_logado.nome)
        st.markdown(
            f"""
            <div style="background:{PALETTE['bg_card']}; border:1px solid {PALETTE['border']}; border-radius:10px;
                        padding:10px 12px; margin:14px 0; display:flex; align-items:center; gap:10px;">
                <div style="width:36px; height:36px; border-radius:50%; background:{PALETTE['accent_soft']};
                            color:{PALETTE['accent']}; display:flex; align-items:center; justify-content:center;
                            font-weight:700; font-size:0.85rem; flex-shrink:0;">{iniciais}</div>
                <div style="overflow:hidden;">
                    <div style="font-weight:600; font-size:0.88rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                        {usuario_logado.nome}
                    </div>
                    <div style="font-size:0.72rem; color:{PALETTE['text_secondary']};">
                        {mascarar_email(usuario_logado.email)} · {usuario_logado.perfil}
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if not eh_visitante:
            st.session_state["modo_privacidade"] = st.toggle(
                "Modo Privacidade (LGPD)",
                value=st.session_state["modo_privacidade"],
                help="Mascara e-mails e telefones durante apresentações.",
            )

        leads_user = listar_leads_visiveis(db, usuario_logado)
        quentes_user = sum(1 for l in leads_user if l.classificacao_atual == "LEAD QUENTE")
        s1, s2 = st.columns(2)
        s1.metric("Leads", len(leads_user))
        s2.metric("Quentes", quentes_user)

        st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

        st.caption("GESTÃO COMERCIAL")
        itens_comercial = ["Dashboard", "Gestão de Leads (CRM)", "Carteira de Imóveis"]
        if HAS_KANBAN and not eh_visitante:
            itens_comercial.insert(1, "Funil Kanban")
        if HAS_AGENDA and not eh_visitante:
            itens_comercial.append("Agenda & Follow-up")

        for item in itens_comercial:
            ativo = st.session_state["pagina_ativa"] == item
            if st.button(
                item,
                key=f"nav_{item}",
                type="primary" if ativo else "secondary",
                use_container_width=True,
            ):
                st.session_state["pagina_ativa"] = item
                st.rerun()

        st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)
        st.caption("INTELIGÊNCIA")
        for item in ["Simulador de IA", "Recomendações Inteligentes"]:
            ativo = st.session_state["pagina_ativa"] == item
            if st.button(
                item,
                key=f"nav_{item}",
                type="primary" if ativo else "secondary",
                use_container_width=True,
            ):
                st.session_state["pagina_ativa"] = item
                st.rerun()

        if eh_admin:
            st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)
            st.caption("ADMINISTRAÇÃO")
            for item in ["Usuários e Corretores", "Auditoria e LGPD", "Configurações"]:
                ativo = st.session_state["pagina_ativa"] == item
                if st.button(
                    item,
                    key=f"nav_{item}",
                    type="primary" if ativo else "secondary",
                    use_container_width=True,
                ):
                    st.session_state["pagina_ativa"] = item
                    st.rerun()

        st.divider()
        if st.button("Encerrar Sessão", key="btn_logout", use_container_width=True):
            registrar_auditoria(db, usuario_logado.id, "LOGOUT", "Usuario", usuario_logado.id)
            st.session_state.clear()
            st.rerun()

    if eh_visitante:
        _alerta_saas(
            "<strong>Modo Visitante (Somente Leitura)</strong> — Você pode navegar pelos indicadores, consultar o catálogo e testar o Simulador de IA, sem permissão para alterar registros ou configurações do sistema.",
            tipo="accent",
        )

    pagina = st.session_state["pagina_ativa"]
    if pagina == "Dashboard":
        render_dashboard_executivo(usuario_logado)
    elif pagina == "Funil Kanban" and HAS_KANBAN and not eh_visitante:
        render_funil_kanban(db, usuario_logado)
    elif pagina == "Gestão de Leads (CRM)":
        if eh_visitante:
            render_leads_somente_leitura(usuario_logado)
        else:
            render_gestao_leads(db, usuario_logado)
    elif pagina == "Carteira de Imóveis":
        if eh_visitante:
            render_imoveis_somente_leitura()
        else:
            render_catalogo_imoveis(db, usuario_logado)
    elif pagina == "Agenda & Follow-up" and HAS_AGENDA and not eh_visitante:
        render_agenda_followup(db, usuario_logado)
    elif pagina == "Simulador de IA":
        render_simulador_ia()
    elif pagina == "Recomendações Inteligentes":
        render_recomendacoes_inteligentes(usuario_logado)
    elif pagina == "Usuários e Corretores":
        render_usuarios_corretores(usuario_logado)
    elif pagina == "Auditoria e LGPD":
        render_auditoria_lgpd(usuario_logado)
    elif pagina == "Configurações":
        render_configuracoes(usuario_logado)