import streamlit as st
import streamlit.components.v1 as components
from sqlalchemy.orm import Session
from database.models import Corretor, Imovel, Interacao, Lead, Negociacao, Usuario
from services.crm_service import (
    ETAPAS_FUNIL,
    MOTIVOS_PERDA,
    distribuir_leads_inteligente,
    mover_lead_etapa,
    registrar_proposta_negociacao,
)
from services.lead_service import listar_leads_visiveis
from utils.theme import PALETTE, badge_html, render_kpi_card


def _alternar_sidebar_js():
    components.html(
        """
        <script>
        const doc = window.parent.document;
        const btn = doc.querySelector('[data-testid="stSidebarCollapseButton"] button')
            || doc.querySelector('button[aria-label="Close sidebar"]')
            || doc.querySelector('button[aria-label="Open sidebar"]');
        if (btn) btn.click();
        </script>
        """,
        height=0,
    )


def _render_card_lead(db: Session, usuario_logado: Usuario, card: Lead, mapa_corretores: dict):
    score_val = float(card.score_atual or 0.0)
    pct = int(min(max(score_val, 5), 100))

    if card.classificacao_atual == "LEAD QUENTE":
        cor_tag, var_tag, label_tag = PALETTE["danger"], "quente", "Alta Prioridade"
    elif card.classificacao_atual == "LEAD MORNO":
        cor_tag, var_tag, label_tag = PALETTE["warning"], "morno", "Média Prioridade"
    else:
        cor_tag, var_tag, label_tag = "#60A5FA", "frio", "Nutrição"

    corretor_nome = mapa_corretores.get(card.corretor_id, "Sem atribuição")
    orcamento = float(card.valor_orcamento or 0.0)

    with st.container(border=True):
        st.markdown(
            f"""
            <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px;">
                <div>
                    <div style="font-weight:700; font-size:0.98rem; color:{PALETTE['text_primary']};">
                        #{card.id} · {card.nome_completo}
                    </div>
                    <div style="font-size:0.78rem; color:{PALETTE['text_secondary']}; margin-top:2px;">
                        Etapa: {card.etapa_funil} · {card.tipo_imovel or 'Imóvel'}
                    </div>
                </div>
                {badge_html(label_tag, var_tag)}
            </div>
            <div style="font-size:1.15rem; font-weight:700; color:{PALETTE['text_primary']}; margin:0.65rem 0 0.35rem 0;">
                R$ {orcamento:,.0f}
            </div>
            <div style="display:flex; justify-content:space-between; font-size:0.76rem; color:{PALETTE['text_secondary']}; margin-bottom:4px;">
                <span>Score IA / Conversão</span>
                <span style="font-weight:600; color:{PALETTE['text_primary']};">{score_val:.0f}%</span>
            </div>
            <div style="width:100%; height:6px; background:{PALETTE['bg_secondary']}; border-radius:999px; overflow:hidden; margin-bottom:0.7rem;">
                <div style="width:{pct}%; height:100%; background:{cor_tag}; border-radius:999px;"></div>
            </div>
            <div style="font-size:0.78rem; color:{PALETTE['text_secondary']}; border-top:1px solid {PALETTE['border']}; padding-top:0.5rem;">
                Corretor: <strong style="color:{PALETTE['text_primary']}; font-weight:500;">{corretor_nome}</strong>
            </div>
            """,
            unsafe_allow_html=True,
        )

        idx_atual = ETAPAS_FUNIL.index(card.etapa_funil) if card.etapa_funil in ETAPAS_FUNIL else 0
        if idx_atual < 8:
            prox_etapa = ETAPAS_FUNIL[idx_atual + 1]
            if st.button(f"Avançar para {prox_etapa}", key=f"adv_{card.id}", use_container_width=True):
                mover_lead_etapa(db, card, prox_etapa, usuario_logado.id, "Avanço rápido no quadro Kanban.")
                st.rerun()


def _render_painel_inteligencia(db: Session, leads: list):
    with st.container(border=True):
        st.markdown(f"### Pipeline Intelligence")
        st.caption("Diagnóstico automático da carteira filtrada.")

        quentes = [l for l in leads if l.classificacao_atual == "LEAD QUENTE"]
        score_medio = (sum(float(l.score_atual or 0.0) for l in leads) / len(leads)) if leads else 0.0

        st.markdown(
            f"""
            <div style="background:{PALETTE['bg_secondary']}; border:1px solid {PALETTE['border']};
                        border-radius:10px; padding:0.75rem 0.9rem; margin-bottom:0.65rem;">
                <div style="font-size:0.84rem; font-weight:600; color:{PALETTE['text_primary']};">
                    {len(quentes)} lead(s) com alta chance de fechamento
                </div>
                <div style="font-size:0.76rem; color:{PALETTE['text_secondary']}; margin-top:2px;">
                    Priorize contato imediato e agendamento de visita.
                </div>
            </div>
            <div style="background:{PALETTE['bg_secondary']}; border:1px solid {PALETTE['border']};
                        border-radius:10px; padding:0.75rem 0.9rem; margin-bottom:0.9rem;">
                <div style="font-size:0.84rem; font-weight:600; color:{PALETTE['text_primary']};">
                    Score médio do funil: {score_medio:.1f} / 100
                </div>
                <div style="font-size:0.76rem; color:{PALETTE['text_secondary']}; margin-top:2px;">
                    Follow-up em até 15 min eleva a conversão.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("**Atividade Recente**")
        ultimas = db.query(Interacao).order_by(Interacao.criado_em.desc()).limit(5).all()
        if not ultimas:
            st.caption("Nenhuma atividade registrada ainda.")
        else:
            for act in ultimas:
                nome_l = act.lead.nome_completo if act.lead else f"Lead #{act.lead_id}"
                data_s = act.criado_em.strftime("%d/%m %H:%M") if act.criado_em else ""
                st.markdown(
                    f"<div style='border-left:2px solid {PALETTE['accent']}; padding-left:10px; margin-bottom:0.65rem;'>"
                    f"<div style='font-size:0.82rem; font-weight:600;'>{nome_l}</div>"
                    f"<div style='font-size:0.74rem; color:{PALETTE['text_secondary']};'>{act.tipo} · {data_s}</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )


def render_funil_kanban(db: Session, usuario_logado: Usuario):
    h1, h2 = st.columns([4.2, 1.2])
    with h1:
        st.markdown(
            f"<div style='font-size:1.7rem; font-weight:700;'>Pipeline & Funil de Vendas</div>"
            f"<div style='font-size:0.88rem; color:{PALETTE['text_secondary']};'>Acompanhe estágios, score de conversão e movimentação da carteira.</div>",
            unsafe_allow_html=True,
        )
    with h2:
        if st.button("Tela Cheia / Menu", key="btn_toggle_sidebar_kanban", use_container_width=True):
            _alternar_sidebar_js()

    st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)

    leads = listar_leads_visiveis(db, usuario_logado)
    corretores = db.query(Corretor).all()
    mapa_corretores = {c.id: c.usuario.nome for c in corretores if c.usuario}

    total_valor = sum(float(l.valor_orcamento or 0.0) for l in leads)
    quentes_qtd = sum(1 for l in leads if l.classificacao_atual == "LEAD QUENTE")
    convertidos_qtd = sum(1 for l in leads if l.status_comercial == "Convertido")
    win_rate = (convertidos_qtd / len(leads) * 100.0) if leads else 0.0

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_kpi_card("Leads no Funil", f"{len(leads)}", "Oportunidades ativas", delta="Pipeline", cor_delta="neutral")
    with m2:
        render_kpi_card("Volume em Negociação", f"R$ {total_valor:,.0f}", "Soma de orçamentos", delta="Valor", cor_delta="positive")
    with m3:
        render_kpi_card("Leads Quentes", f"{quentes_qtd}", "Prontos para visita/proposta", delta="Prioridade", cor_delta="danger")
    with m4:
        render_kpi_card("Taxa de Conversão", f"{win_rate:.1f}%", f"{convertidos_qtd} venda(s) concluída(s)", delta="Win Rate", cor_delta="positive")

    st.markdown("<div style='height:0.75rem;'></div>", unsafe_allow_html=True)

    top1, top2, top3 = st.columns([2, 1.8, 1.4])
    filtro_corretor = "Todos"
    if usuario_logado.perfil in ["ADMINISTRADOR", "GESTOR"]:
        opcoes_c = ["Todos", "Sem atribuição"] + list(mapa_corretores.values())
        filtro_corretor = top1.selectbox("Filtrar por Corretor", opcoes_c)
    else:
        top1.markdown(f"Carteira de: **{usuario_logado.nome}**")

    visao_kanban = top2.radio(
        "Visualização do Quadro",
        ["Macro-Fases (Colunas Largas)", "Todas as 10 Etapas"],
        horizontal=True,
    )

    with top3:
        st.write("")
        if usuario_logado.perfil in ["ADMINISTRADOR", "GESTOR"]:
            sem_dono_count = sum(
                1 for l in leads if l.corretor_id is None and l.status_comercial not in ["Convertido", "Perdido"]
            )
            if st.button(
                f"Distribuir ({sem_dono_count} sem dono)",
                type="primary",
                use_container_width=True,
                disabled=sem_dono_count == 0,
            ):
                resultado_dist = distribuir_leads_inteligente(db, usuario_logado.id)
                if resultado_dist:
                    st.success(f"{len(resultado_dist)} lead(s) distribuído(s)!")
                    st.rerun()

    if filtro_corretor == "Sem atribuição":
        leads = [l for l in leads if l.corretor_id is None]
    elif filtro_corretor != "Todos":
        leads = [l for l in leads if mapa_corretores.get(l.corretor_id) == filtro_corretor]

    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

    tab_quadro, tab_mover, tab_propostas, tab_historico = st.tabs([
        "Quadro Kanban",
        "Movimentar Etapa",
        "Propostas & Negociações",
        "Histórico de Movimentações",
    ])

    with tab_quadro:
        col_board, col_intel = st.columns([3.4, 1.15])

        with col_board:
            if not leads:
                st.info("Nenhum lead no funil com os filtros selecionados.")
            elif visao_kanban == "Macro-Fases (Colunas Largas)":
                grupos_linha1 = [
                    ("1. Entrada & Contato", ["1. Novo lead", "2. Primeiro contato"]),
                    ("2. Atendimento & Qualif.", ["3. Em atendimento", "4. Lead qualificado"]),
                    ("3. Visitas & Proposta", ["5. Visita agendada", "6. Visita realizada", "7. Proposta enviada"]),
                ]
                grupos_linha2 = [
                    ("4. Em Negociação", ["8. Em negociação"]),
                    ("5. Fechamento & Perda", ["9. Venda concluída", "10. Perdido"]),
                ]

                cols1 = st.columns(3)
                for idx, (titulo_col, etapas_grupo) in enumerate(grupos_linha1):
                    cards_col = [l for l in leads if l.etapa_funil in etapas_grupo]
                    soma_col = sum(float(l.valor_orcamento or 0.0) for l in cards_col)
                    with cols1[idx]:
                        with st.container(border=True):
                            st.markdown(f"**{titulo_col}**")
                            st.caption(f"{len(cards_col)} lead(s) · R$ {soma_col:,.0f}")
                            for card in cards_col:
                                _render_card_lead(db, usuario_logado, card, mapa_corretores)

                st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

                cols2 = st.columns(2)
                for idx, (titulo_col, etapas_grupo) in enumerate(grupos_linha2):
                    cards_col = [l for l in leads if l.etapa_funil in etapas_grupo]
                    soma_col = sum(float(l.valor_orcamento or 0.0) for l in cards_col)
                    with cols2[idx]:
                        with st.container(border=True):
                            st.markdown(f"**{titulo_col}**")
                            st.caption(f"{len(cards_col)} lead(s) · R$ {soma_col:,.0f}")
                            for card in cards_col:
                                _render_card_lead(db, usuario_logado, card, mapa_corretores)
            else:
                for i in range(0, len(ETAPAS_FUNIL), 2):
                    par = ETAPAS_FUNIL[i : i + 2]
                    cols_par = st.columns(len(par))
                    for idx, etapa in enumerate(par):
                        cards_col = [l for l in leads if l.etapa_funil == etapa]
                        soma_col = sum(float(l.valor_orcamento or 0.0) for l in cards_col)
                        with cols_par[idx]:
                            with st.container(border=True):
                                st.markdown(f"**{etapa}**")
                                st.caption(f"{len(cards_col)} lead(s) · R$ {soma_col:,.0f}")
                                for card in cards_col:
                                    _render_card_lead(db, usuario_logado, card, mapa_corretores)

        with col_intel:
            _render_painel_inteligencia(db, leads)

    with tab_mover:
        if not leads:
            st.info("Nenhum lead disponível.")
        else:
            opcoes_l = {f"#{l.id} — {l.nome_completo} (Atual: {l.etapa_funil})": l.id for l in leads}
            sel_l = st.selectbox("Selecione o Lead:", list(opcoes_l.keys()), key="sel_mover_lead")
            lead_obj = db.query(Lead).filter(Lead.id == opcoes_l[sel_l]).first()

            if lead_obj:
                with st.form("form_mover_etapa"):
                    idx_etapa = ETAPAS_FUNIL.index(lead_obj.etapa_funil) if lead_obj.etapa_funil in ETAPAS_FUNIL else 0
                    nova_etapa = st.selectbox("Nova Etapa do Funil *", ETAPAS_FUNIL, index=idx_etapa)
                    motivo_perda = st.selectbox(
                        "Motivo da Perda (obrigatório se mover para '10. Perdido')",
                        MOTIVOS_PERDA,
                    )
                    obs_mov = st.text_area(
                        "Observações da Movimentação *",
                        placeholder="Ex: Cliente gostou do apartamento e pediu simulação.",
                    )

                    if st.form_submit_button("Confirmar Movimentação", type="primary"):
                        if nova_etapa == "10. Perdido" and not motivo_perda:
                            st.error("Selecione o motivo da perda.")
                        else:
                            ok = mover_lead_etapa(
                                db,
                                lead_obj,
                                nova_etapa,
                                usuario_logado.id,
                                observacoes=obs_mov,
                                motivo_perda=motivo_perda if nova_etapa == "10. Perdido" else None,
                            )
                            if ok:
                                st.success(f"Lead movido para **{nova_etapa}** e histórico registrado!")
                                st.rerun()
                            else:
                                st.warning("Nenhuma alteração detectada.")

    with tab_propostas:
        st.subheader("Registrar Nova Proposta Comercial")
        if not leads:
            st.info("Cadastre leads antes de registrar propostas.")
        else:
            imoveis_disp = db.query(Imovel).filter(Imovel.status.in_(["DISPONIVEL", "RESERVADO"])).all()
            opcoes_im = {"Nenhum imóvel específico vinculado": None}
            for im in imoveis_disp:
                opcoes_im[f"[{im.codigo_ref}] {im.titulo} — R$ {im.valor:,.0f}"] = im.id

            with st.form("form_proposta"):
                p1, p2 = st.columns(2)
                opcoes_lp = {f"#{l.id} — {l.nome_completo}": l.id for l in leads}
                lead_prop_sel = p1.selectbox("Lead Proponente *", list(opcoes_lp.keys()))
                imovel_prop_sel = p1.selectbox("Imóvel Objeto da Proposta", list(opcoes_im.keys()))
                valor_prop = p2.number_input(
                    "Valor da Proposta (R$) *",
                    min_value=500.0,
                    max_value=50000000.0,
                    value=450000.0,
                    step=5000.0,
                )
                condicoes_prop = p2.text_input(
                    "Condições de Pagamento",
                    placeholder="Ex: 20% entrada + 80% financiamento Caixa",
                )

                if st.form_submit_button("Registrar Proposta", type="primary"):
                    lead_p = db.query(Lead).filter(Lead.id == opcoes_lp[lead_prop_sel]).first()
                    cid_prop = lead_p.corretor_id or (corretores[0].id if corretores else None)
                    if not cid_prop:
                        st.error("Cadastre ao menos um corretor antes de registrar propostas.")
                    else:
                        registrar_proposta_negociacao(
                            db,
                            lead_p,
                            cid_prop,
                            opcoes_im[imovel_prop_sel],
                            valor_prop,
                            condicoes_prop,
                            usuario_logado.id,
                        )
                        st.success("Proposta registrada e lead avançado para '7. Proposta enviada'!")
                        st.rerun()

        st.divider()
        st.subheader("Negociações em Carteira")
        negociacoes = db.query(Negociacao).order_by(Negociacao.criado_em.desc()).all()
        if not negociacoes:
            st.info("Nenhuma proposta formal registrada ainda.")
        else:
            for n in negociacoes:
                with st.container(border=True):
                    nc1, nc2, nc3 = st.columns([2, 1.5, 1.5])
                    nc1.markdown(
                        f"**Proposta #{n.id}** — Lead: **{n.lead.nome_completo if n.lead else 'N/A'}**\n\n"
                        f"{n.condicoes or 'Sem condições adicionais'}"
                    )
                    nc2.markdown(f"**R$ {n.valor_proposta:,.2f}**\n\nData: {n.criado_em.strftime('%d/%m/%Y')}")
                    novo_st_neg = nc3.selectbox(
                        "Status da Proposta",
                        ["Em Análise", "Contraproposta", "Aprovada", "Recusada"],
                        index=["Em Análise", "Contraproposta", "Aprovada", "Recusada"].index(n.status),
                        key=f"neg_st_{n.id}",
                    )
                    if novo_st_neg != n.status:
                        n.status = novo_st_neg
                        db.commit()
                        if novo_st_neg == "Aprovada" and n.lead:
                            mover_lead_etapa(
                                db, n.lead, "9. Venda concluída", usuario_logado.id, f"Proposta #{n.id} aprovada!"
                            )
                        st.rerun()

    with tab_historico:
        movs = (
            db.query(Interacao)
            .filter(Interacao.tipo == "Mudança de Etapa")
            .order_by(Interacao.criado_em.desc())
            .limit(40)
            .all()
        )
        if not movs:
            st.info("Nenhuma movimentação de etapa registrada até o momento.")
        else:
            for m in movs:
                nome_lead = m.lead.nome_completo if m.lead else f"Lead #{m.lead_id}"
                resp = db.query(Usuario).filter(Usuario.id == m.usuario_id).first()
                nome_resp = resp.nome if resp else "Sistema"
                st.markdown(
                    f"- **[{m.criado_em.strftime('%d/%m/%Y %H:%M')}]** **{nome_lead}** — "
                    f"{m.descricao} _(Responsável: {nome_resp})_"
                )