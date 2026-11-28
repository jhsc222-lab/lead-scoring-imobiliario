from datetime import datetime
import math
import streamlit as st
from sqlalchemy.orm import Session
from database.models import Corretor, Interacao, Lead, Pontuacao, Usuario
from services.auth_service import registrar_auditoria
from services.lead_service import (
    buscar_imoveis_compativeis,
    criar_lead,
    listar_leads_visiveis,
    recalcular_e_salvar_score,
    registrar_nova_interacao,
    verificar_duplicados,
)
from utils.theme import (
    PALETTE,
    badge_html,
    render_empty_state,
    render_kpi_card,
    render_page_header,
)


def _tipo_badge_temperatura(classificacao: str) -> str:
    if classificacao == "LEAD QUENTE":
        return "quente"
    if classificacao == "LEAD MORNO":
        return "morno"
    return "frio"


def _tipo_badge_status(status: str) -> str:
    mapa = {
        "Ativo": "ativo",
        "Qualificado": "accent",
        "Convertido": "convertido",
        "Perdido": "perdido",
    }
    return mapa.get(status, "inativo")


def render_gestao_leads(db: Session, usuario_logado: Usuario):
    render_page_header(
        "Gestão de Leads (CRM)",
        "Base centralizada de oportunidades com qualificação automática, histórico e perfil 360°.",
        categoria="Gestão Comercial",
    )

    tab_carteira, tab_novo, tab_detalhe = st.tabs([
        "Carteira de Leads",
        "Cadastrar Novo Lead",
        "Perfil 360° & Interações",
    ])

    corretores = db.query(Corretor).all()
    mapa_corretores = {c.id: c.usuario.nome for c in corretores if c.usuario}

    # =========================================================================
    # ABA 1: CARTEIRA COM BUSCA, FILTROS, BADGES E PAGINAÇÃO
    # =========================================================================
    with tab_carteira:
        leads_base = listar_leads_visiveis(db, usuario_logado)

        with st.container(border=True):
            col_b1, col_b2, col_b3, col_b4 = st.columns([2.2, 1.2, 1.2, 1.3])
            busca = col_b1.text_input(
                "Pesquisar Lead",
                placeholder="Nome, telefone, e-mail, cidade ou região...",
            )
            filtro_temp = col_b2.selectbox(
                "Classificação IA",
                ["Todas", "LEAD QUENTE", "LEAD MORNO", "LEAD FRIO"],
            )
            filtro_status = col_b3.selectbox(
                "Status Comercial",
                ["Todos", "Ativo", "Qualificado", "Convertido", "Perdido"],
            )
            ordenacao = col_b4.selectbox(
                "Ordenar por",
                ["Prioridade (Favoritos + Score)", "Mais Recentes", "Maior Orçamento"],
            )

            f_sub1, f_sub2 = st.columns([2, 1])
            apenas_fav = f_sub1.checkbox("Exibir apenas leads marcados como favoritos")
            itens_por_pagina = f_sub2.selectbox("Registros por página", [5, 10, 20], index=1)

        leads_filtrados = leads_base
        if busca:
            termo = busca.strip().lower()
            leads_filtrados = [
                l for l in leads_filtrados
                if termo in (l.nome_completo or "").lower()
                or termo in (l.telefone or "").lower()
                or termo in (l.email or "").lower()
                or termo in (l.cidade or "").lower()
                or termo in (l.regiao_interesse or "").lower()
            ]
        if filtro_temp != "Todas":
            leads_filtrados = [l for l in leads_filtrados if l.classificacao_atual == filtro_temp]
        if filtro_status != "Todos":
            leads_filtrados = [l for l in leads_filtrados if l.status_comercial == filtro_status]
        if apenas_fav:
            leads_filtrados = [l for l in leads_filtrados if l.favorito]

        if ordenacao == "Mais Recentes":
            leads_filtrados.sort(key=lambda x: x.criado_em or datetime.min, reverse=True)
        elif ordenacao == "Maior Orçamento":
            leads_filtrados.sort(key=lambda x: x.valor_orcamento or 0.0, reverse=True)

        total_filtrado = len(leads_filtrados)

        if total_filtrado == 0:
            render_empty_state(
                "Nenhum lead localizado",
                "Ajuste os filtros de pesquisa acima ou utilize a aba 'Cadastrar Novo Lead' para registrar uma nova oportunidade.",
            )
        else:
            total_paginas = max(1, math.ceil(total_filtrado / itens_por_pagina))
            if "pagina_leads" not in st.session_state:
                st.session_state["pagina_leads"] = 1
            if st.session_state["pagina_leads"] > total_paginas:
                st.session_state["pagina_leads"] = 1

            pag_atual = st.session_state["pagina_leads"]
            inicio_idx = (pag_atual - 1) * itens_por_pagina
            fim_idx = inicio_idx + itens_por_pagina
            leads_pagina = leads_filtrados[inicio_idx:fim_idx]

            st.markdown(
                f"<div style='font-size:0.85rem; color:{PALETTE['text_secondary']}; margin:0.5rem 0 0.9rem 0;'>"
                f"Exibindo <strong>{inicio_idx + 1}–{min(fim_idx, total_filtrado)}</strong> de <strong>{total_filtrado}</strong> lead(s)</div>",
                unsafe_allow_html=True,
            )

            # Cabeçalho estruturado da listagem
            h1, h2, h3, h4, h5 = st.columns([2.4, 1.9, 1.5, 1.4, 1.3])
            h1.markdown(f"<span style='font-size:0.76rem; font-weight:600; color:{PALETTE['text_secondary']}; text-transform:uppercase;'>Cliente / Contato</span>", unsafe_allow_html=True)
            h2.markdown(f"<span style='font-size:0.76rem; font-weight:600; color:{PALETTE['text_secondary']}; text-transform:uppercase;'>Interesse & Orçamento</span>", unsafe_allow_html=True)
            h3.markdown(f"<span style='font-size:0.76rem; font-weight:600; color:{PALETTE['text_secondary']}; text-transform:uppercase;'>Responsável & Status</span>", unsafe_allow_html=True)
            h4.markdown(f"<span style='font-size:0.76rem; font-weight:600; color:{PALETTE['text_secondary']}; text-transform:uppercase;'>Qualificação IA</span>", unsafe_allow_html=True)
            h5.markdown(f"<span style='font-size:0.76rem; font-weight:600; color:{PALETTE['text_secondary']}; text-transform:uppercase;'>Ações</span>", unsafe_allow_html=True)

            for lead in leads_pagina:
                nome_corretor = mapa_corretores.get(lead.corretor_id, "Não atribuído")
                badge_temp = badge_html(lead.classificacao_atual, _tipo_badge_temperatura(lead.classificacao_atual))
                badge_st = badge_html(lead.status_comercial, _tipo_badge_status(lead.status_comercial))
                marcador_fav = "★ " if lead.favorito else ""

                with st.container(border=True):
                    c1, c2, c3, c4, c5 = st.columns([2.4, 1.9, 1.5, 1.4, 1.3])
                    c1.markdown(
                        f"<div style='font-weight:600; font-size:0.96rem;'>{marcador_fav}{lead.nome_completo} "
                        f"<span style='color:{PALETTE['text_secondary']}; font-weight:400;'>#{lead.id}</span></div>"
                        f"<div style='font-size:0.82rem; color:{PALETTE['text_secondary']}; margin-top:4px;'>"
                        f"{lead.telefone} · {lead.email or 'Sem e-mail'}</div>",
                        unsafe_allow_html=True,
                    )
                    c2.markdown(
                        f"<div style='font-weight:500; font-size:0.9rem;'>{lead.tipo_imovel} · {lead.finalidade}</div>"
                        f"<div style='font-size:0.84rem; color:{PALETTE['text_secondary']}; margin-top:4px;'>"
                        f"Orçamento: <strong>R$ {lead.valor_orcamento:,.0f}</strong></div>",
                        unsafe_allow_html=True,
                    )
                    c3.markdown(
                        f"<div style='margin-bottom:6px;'>{badge_st}</div>"
                        f"<div style='font-size:0.8rem; color:{PALETTE['text_secondary']};'>Corretor: {nome_corretor}</div>",
                        unsafe_allow_html=True,
                    )
                    c4.markdown(
                        f"<div style='font-weight:700; font-size:1.05rem; margin-bottom:4px;'>{lead.score_atual:.1f} pts</div>"
                        f"<div>{badge_temp}</div>",
                        unsafe_allow_html=True,
                    )
                    with c5:
                        b_col1, b_col2 = st.columns(2)
                        if b_col1.button(
                            "★" if lead.favorito else "☆",
                            key=f"fav_{lead.id}",
                            help="Marcar ou desmarcar como favorito",
                            use_container_width=True,
                        ):
                            lead.favorito = not lead.favorito
                            db.commit()
                            st.rerun()
                        if b_col2.button(
                            "Abrir",
                            key=f"open_{lead.id}",
                            type="primary",
                            help="Carregar lead no Perfil 360°",
                            use_container_width=True,
                        ):
                            st.session_state["lead_selecionado_id"] = lead.id
                            st.toast(f"Lead '{lead.nome_completo}' carregado. Acesse a aba 'Perfil 360° & Interações'.")

            # Controles de Paginação
            if total_paginas > 1:
                st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
                p1, p2, p3 = st.columns([1, 2, 1])
                with p1:
                    if st.button("← Página Anterior", disabled=(pag_atual <= 1), use_container_width=True):
                        st.session_state["pagina_leads"] -= 1
                        st.rerun()
                p2.markdown(
                    f"<div style='text-align:center; padding-top:8px; color:{PALETTE['text_secondary']}; font-size:0.88rem;'>"
                    f"Página <strong>{pag_atual}</strong> de <strong>{total_paginas}</strong></div>",
                    unsafe_allow_html=True,
                )
                with p3:
                    if st.button("Próxima Página →", disabled=(pag_atual >= total_paginas), use_container_width=True):
                        st.session_state["pagina_leads"] += 1
                        st.rerun()

    # =========================================================================
    # ABA 2: FORMULÁRIO DE CADASTRO ESTRUTURADO EM 5 SEÇÕES
    # =========================================================================
    with tab_novo:
        with st.form("form_cadastro_lead"):
            st.markdown("#### 1. Dados Pessoais e Localização")
            col1, col2, col3 = st.columns(3)
            nome = col1.text_input("Nome Completo *", placeholder="Ex: Carlos Eduardo Mendes")
            telefone = col2.text_input("Telefone / WhatsApp *", placeholder="(11) 99999-9999")
            email = col3.text_input("E-mail", placeholder="cliente@email.com")

            col4, col5 = st.columns(2)
            cidade = col4.text_input("Cidade de Interesse", value="São Paulo")
            regiao = col5.text_input("Bairro ou Região Preferida", placeholder="Ex: Pinheiros, Vila Mariana, Jardins")

            st.divider()
            st.markdown("#### 2. Preferências Imobiliárias")
            p1, p2, p3 = st.columns(3)
            finalidade = p1.selectbox("Finalidade *", ["Compra - Moradia", "Compra - Investimento", "Locação"])
            tipo_imovel = p2.selectbox("Tipo de Imóvel *", ["Apartamento", "Casa em Condomínio", "Studio/Kitnet", "Comercial"])
            quartos = p3.number_input("Quantidade de Quartos", min_value=1, max_value=10, value=2)

            st.divider()
            st.markdown("#### 3. Informações Financeiras e Condições")
            f1, f2, f3 = st.columns(3)
            renda = f1.number_input("Renda Mensal Declarada (R$) *", min_value=1000.0, max_value=500000.0, value=8500.0, step=500.0)
            orcamento = f2.number_input("Faixa de Orçamento (R$) *", min_value=500.0, max_value=20000000.0, value=450000.0, step=10000.0)
            forma_pgto = f3.selectbox(
                "Forma de Pagamento",
                ["Financiamento Bancário", "À vista", "FGTS + Financiamento", "Permuta"],
            )

            fc1, fc2 = st.columns(2)
            interesse_fin = fc1.checkbox("Possui interesse em financiamento bancário", value=True)
            simulacao_cred = fc2.checkbox("Já possui simulação de crédito ou carta aprovada", value=False)

            st.divider()
            st.markdown("#### 4. Origem, Atendimento e Responsável")
            a1, a2, a3, a4 = st.columns(4)
            origem = a1.selectbox(
                "Origem do Contato *",
                ["Portal Imobiliário", "Instagram/Facebook Ads", "Google Search", "Indicação", "Site Próprio"],
            )
            urgencia = a2.selectbox("Urgência de Negociação", ["Imediata (até 30 dias)", "Média (1 a 3 meses)", "Baixa (+3 meses)"])
            tempo_resp = a3.number_input("Tempo 1º Atendimento (min)", min_value=1, max_value=1440, value=10)

            opcoes_corretor = {f"{nome_c} (ID {cid})": cid for cid, nome_c in mapa_corretores.items()}
            corretor_escolhido = a4.selectbox(
                "Corretor Responsável",
                ["Sem atribuição"] + list(opcoes_corretor.keys()),
            )

            visita_feita = st.checkbox("Cliente já realizou visita presencial ou virtual", value=False)

            st.divider()
            st.markdown("#### 5. Observações e Governança LGPD")
            observacoes = st.text_area("Observações Comerciais", placeholder="Registre detalhes relevantes sobre o perfil e necessidades do cliente...")
            consentimento = st.checkbox("Confirmo que o titular está ciente do tratamento de dados para atendimento imobiliário (LGPD) *", value=True)
            ignorar_duplicado = st.checkbox("Autorizar cadastro mesmo se houver alerta de duplicidade de telefone/e-mail")

            st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
            submitted = st.form_submit_button("Salvar Lead e Calcular Pontuação IA", type="primary", use_container_width=True)

            if submitted:
                if not nome.strip() or not telefone.strip():
                    st.error("Os campos 'Nome Completo' e 'Telefone' são obrigatórios.")
                elif not consentimento:
                    st.error("É obrigatório confirmar a conformidade LGPD antes de salvar.")
                else:
                    duplicados = verificar_duplicados(db, telefone, email)
                    if duplicados and not ignorar_duplicado:
                        nomes_dup = ", ".join([f"{d.nome_completo} (ID #{d.id} · {d.telefone})" for d in duplicados])
                        st.warning(
                            f"Cadastro duplicado detectado: {nomes_dup}. "
                            "Marque a opção de autorização acima caso deseje prosseguir mesmo assim."
                        )
                    else:
                        with st.spinner("Salvando registro e processando modelo de Lead Scoring..."):
                            cid = opcoes_corretor.get(corretor_escolhido)
                            lead_criado = criar_lead(
                                db,
                                {
                                    "nome_completo": nome,
                                    "telefone": telefone,
                                    "email": email,
                                    "cidade": cidade,
                                    "regiao_interesse": regiao,
                                    "tipo_imovel": tipo_imovel,
                                    "finalidade": finalidade,
                                    "renda_mensal": renda,
                                    "valor_orcamento": orcamento,
                                    "forma_pagamento": forma_pgto,
                                    "interesse_financiamento": interesse_fin,
                                    "simulacao_credito": simulacao_cred,
                                    "quartos_desejados": quartos,
                                    "urgencia": urgencia,
                                    "canal_origem": origem,
                                    "corretor_id": cid,
                                    "tempo_resposta_min": tempo_resp,
                                    "visita_realizada": visita_feita,
                                    "consentimento_lgpd": consentimento,
                                    "observacoes": observacoes,
                                },
                                usuario_logado.id,
                            )
                            st.session_state["lead_selecionado_id"] = lead_criado.id
                        st.success(
                            f"Lead '{lead_criado.nome_completo}' cadastrado com sucesso. "
                            f"Score IA: {lead_criado.score_atual} pts ({lead_criado.classificacao_atual})."
                        )

    # =========================================================================
    # ABA 3: PERFIL 360°, MATCH DE IMÓVEIS, EDIÇÃO E EXCLUSÃO LGPD
    # =========================================================================
    with tab_detalhe:
        leads_disponiveis = listar_leads_visiveis(db, usuario_logado)
        if not leads_disponiveis:
            render_empty_state(
                "Nenhum lead disponível para visualização",
                "Cadastre um lead na aba anterior para acessar o painel 360° completo.",
            )
            return

        opcoes_leads = {f"#{l.id} — {l.nome_completo} ({l.classificacao_atual} · {l.score_atual:.0f} pts)": l.id for l in leads_disponiveis}
        ids_lista = [l.id for l in leads_disponiveis]

        default_idx = 0
        if "lead_selecionado_id" in st.session_state and st.session_state["lead_selecionado_id"] in ids_lista:
            default_idx = ids_lista.index(st.session_state["lead_selecionado_id"])

        selecao = st.selectbox("Selecione o cliente para visualizar o Perfil 360°", list(opcoes_leads.keys()), index=default_idx)
        lead_id = opcoes_leads[selecao]
        lead = db.query(Lead).filter(Lead.id == lead_id).first()

        if not lead:
            return

        ultima_pontuacao = (
            db.query(Pontuacao).filter(Pontuacao.lead_id == lead.id).order_by(Pontuacao.calculado_em.desc()).first()
        )
        if not ultima_pontuacao:
            recalcular_e_salvar_score(db, lead)
            ultima_pontuacao = (
                db.query(Pontuacao).filter(Pontuacao.lead_id == lead.id).order_by(Pontuacao.calculado_em.desc()).first()
            )

        # KPIs do Lead
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            cor_d = "danger" if lead.classificacao_atual == "LEAD QUENTE" else ("warning" if lead.classificacao_atual == "LEAD MORNO" else "neutral")
            render_kpi_card("Score IA", f"{lead.score_atual:.1f} pts", lead.classificacao_atual, delta="0–100", cor_delta=cor_d)
        with k2:
            render_kpi_card("Orçamento", f"R$ {lead.valor_orcamento:,.0f}", f"Renda: R$ {lead.renda_mensal:,.0f}", delta=lead.forma_pagamento, cor_delta="neutral")
        with k3:
            render_kpi_card("Status Comercial", lead.status_comercial, f"Origem: {lead.canal_origem}", delta="CRM", cor_delta="positive")
        with k4:
            render_kpi_card("Engajamento", f"{lead.mensagens_trocadas} msg(s)", f"SLA 1ª resp: {lead.tempo_resposta_min:.0f} min", delta="Interações", cor_delta="neutral")

        if ultima_pontuacao:
            with st.container(border=True):
                st.markdown(f"**Próxima Ação Comercial Recomendada:** {ultima_pontuacao.recomendacao}")
                st.caption(ultima_pontuacao.justificativa)
                col_p, col_n = st.columns(2)
                col_p.success(f"**Fatores Positivos:** {ultima_pontuacao.fatores_positivos}")
                col_n.warning(f"**Fatores de Atenção:** {ultima_pontuacao.fatores_negativos}")

        sub_int, sub_match, sub_edit, sub_del = st.tabs([
            "Histórico & Nova Interação",
            "Imóveis Compatíveis (Match)",
            "Editar Cadastro",
            "Exclusão & LGPD",
        ])

        with sub_int:
            with st.form("form_nova_interacao"):
                ci1, ci2 = st.columns([1, 3])
                tipo_int = ci1.selectbox("Canal de Contato", ["WhatsApp", "Ligação", "Visita", "E-mail", "Proposta", "Nota Interna"])
                desc_int = ci2.text_input("Resumo do atendimento *", placeholder="Descreva o que foi alinhado com o cliente...")
                if st.form_submit_button("Registrar Interação e Recalcular Score", type="primary"):
                    if not desc_int.strip():
                        st.error("Informe a descrição da interação.")
                    else:
                        registrar_nova_interacao(db, lead, usuario_logado.id, tipo_int, desc_int)
                        st.success("Interação salva e pontuação recalculada.")
                        st.rerun()

            interacoes = db.query(Interacao).filter(Interacao.lead_id == lead.id).order_by(Interacao.criado_em.desc()).all()
            for item in interacoes:
                with st.container(border=True):
                    st.markdown(
                        f"<div style='display:flex; justify-content:space-between;'>"
                        f"<strong>{item.tipo}</strong>"
                        f"<span style='font-size:0.8rem; color:{PALETTE['text_secondary']};'>{item.criado_em.strftime('%d/%m/%Y %H:%M')}</span>"
                        f"</div>"
                        f"<div style='margin-top:6px; font-size:0.9rem;'>{item.descricao}</div>",
                        unsafe_allow_html=True,
                    )

        with sub_match:
            imoveis_match = buscar_imoveis_compativeis(db, lead)
            if not imoveis_match:
                render_empty_state(
                    "Nenhum imóvel compatível no momento",
                    "Não há imóveis disponíveis na carteira que atendam à finalidade, tipo e faixa de orçamento deste cliente.",
                )
            else:
                for im in imoveis_match:
                    with st.container(border=True):
                        m1, m2 = st.columns([3, 1.2])
                        m1.markdown(
                            f"**[{im.codigo_ref}] {im.titulo}**<br>"
                            f"<span style='color:{PALETTE['text_secondary']}; font-size:0.85rem;'>"
                            f"{im.cidade} — {im.regiao} · {im.quartos} quarto(s)</span>",
                            unsafe_allow_html=True,
                        )
                        m2.markdown(
                            f"<div style='text-align:right; font-weight:700; font-size:1.05rem;'>R$ {im.valor:,.0f}</div>",
                            unsafe_allow_html=True,
                        )

        with sub_edit:
            with st.form("form_editar_lead"):
                st.markdown("#### Atualizar Informações do Cliente")
                e1, e2 = st.columns(2)
                novo_nome = e1.text_input("Nome Completo", value=lead.nome_completo)
                novo_tel = e1.text_input("Telefone", value=lead.telefone)
                novo_email = e1.text_input("E-mail", value=lead.email or "")
                nova_cidade = e1.text_input("Cidade", value=lead.cidade or "")
                nova_regiao = e1.text_input("Região", value=lead.regiao_interesse or "")

                nova_renda = e2.number_input("Renda Mensal (R$)", value=float(lead.renda_mensal), step=500.0)
                novo_orc = e2.number_input("Orçamento (R$)", value=float(lead.valor_orcamento), step=10000.0)
                novo_status = e2.selectbox(
                    "Status Comercial",
                    ["Ativo", "Qualificado", "Convertido", "Perdido"],
                    index=["Ativo", "Qualificado", "Convertido", "Perdido"].index(lead.status_comercial)
                    if lead.status_comercial in ["Ativo", "Qualificado", "Convertido", "Perdido"] else 0,
                )
                nova_visita = e2.checkbox("Visita realizada", value=bool(lead.visita_realizada))
                nova_sim = e2.checkbox("Simulação de crédito realizada", value=bool(lead.simulacao_credito))
                novas_obs = st.text_area("Observações", value=lead.observacoes or "")

                if st.form_submit_button("Salvar Alterações", type="primary", use_container_width=True):
                    lead.nome_completo = novo_nome.strip()
                    lead.telefone = novo_tel.strip()
                    lead.email = novo_email.strip().lower() or None
                    lead.cidade = nova_cidade.strip()
                    lead.regiao_interesse = nova_regiao.strip()
                    lead.renda_mensal = float(nova_renda)
                    lead.valor_orcamento = float(novo_orc)
                    lead.status_comercial = novo_status
                    lead.visita_realizada = nova_visita
                    lead.simulacao_credito = nova_sim
                    lead.observacoes = novas_obs.strip()
                    db.commit()

                    recalcular_e_salvar_score(db, lead)
                    registrar_auditoria(db, usuario_logado.id, "EDITAR_LEAD", "Lead", lead.id)
                    st.success("Cadastro atualizado e pontuação recalculada.")
                    st.rerun()

        with sub_del:
            with st.container(border=True):
                st.markdown("#### Exclusão Definitiva e Direito ao Esquecimento (LGPD)")
                st.caption("Esta operação remove permanentemente os dados pessoais, histórico de interações e pontuações deste titular.")
                confirmar_exclusao = st.checkbox(f"Confirmo a exclusão definitiva de '{lead.nome_completo}' (ID #{lead.id}).")
                if st.button("Confirmar Exclusão Permanente", type="primary", disabled=not confirmar_exclusao):
                    nome_removido = lead.nome_completo
                    id_removido = lead.id
                    db.delete(lead)
                    db.commit()
                    registrar_auditoria(db, usuario_logado.id, "EXCLUIR_LEAD_LGPD", "Lead", id_removido, f"Excluído: {nome_removido}")
                    st.session_state.pop("lead_selecionado_id", None)
                    st.success(f"Registro '{nome_removido}' excluído permanentemente.")
                    st.rerun()