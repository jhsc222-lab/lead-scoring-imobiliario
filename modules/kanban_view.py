import streamlit as st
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


def render_funil_kanban(db: Session, usuario_logado: Usuario):
    st.header("📊 CRM & Funil de Vendas (Kanban)")

    leads = listar_leads_visiveis(db, usuario_logado)
    corretores = db.query(Corretor).all()
    mapa_corretores = {c.id: c.usuario.nome for c in corretores if c.usuario}

    # Barra superior de ações rápidas (Distribuição Inteligente + Filtro)
    top1, top2, top3 = st.columns([2, 1.5, 1.5])
    filtro_corretor = "Todos"
    if usuario_logado.perfil in ["ADMINISTRADOR", "GESTOR"]:
        opcoes_c = ["Todos", "Sem atribuição"] + list(mapa_corretores.values())
        filtro_corretor = top1.selectbox("Filtrar por Corretor", opcoes_c)
    else:
        top1.markdown(f"Visualizando carteira de: **{usuario_logado.nome}**")

    visao_kanban = top2.radio("Agrupamento do Quadro", ["Macro-Fases (5 colunas)", "Todas as 10 Etapas"], horizontal=True)

    with top3:
        st.write("")
        if usuario_logado.perfil in ["ADMINISTRADOR", "GESTOR"]:
            sem_dono_count = sum(1 for l in leads if l.corretor_id is None and l.status_comercial not in ["Convertido", "Perdido"])
            if st.button(f"⚡ Distribuir ({sem_dono_count} sem dono)", type="primary", use_container_width=True, disabled=sem_dono_count == 0):
                resultado_dist = distribuir_leads_inteligente(db, usuario_logado.id)
                if resultado_dist:
                    st.success(f"{len(resultado_dist)} lead(s) distribuído(s) automaticamente!")
                    st.rerun()

    if filtro_corretor == "Sem atribuição":
        leads = [l for l in leads if l.corretor_id is None]
    elif filtro_corretor != "Todos":
        leads = [l for l in leads if mapa_corretores.get(l.corretor_id) == filtro_corretor]

    st.divider()

    tab_quadro, tab_mover, tab_propostas, tab_historico = st.tabs([
        "🗂️ Quadro Kanban",
        "🔄 Movimentar Etapa",
        "💼 Propostas & Negociações",
        "📜 Histórico de Movimentações",
    ])

    # =========================================================================
    # ABA 1: QUADRO KANBAN VISUAL
    # =========================================================================
    with tab_quadro:
        if not leads:
            st.info("Nenhum lead no funil com os filtros selecionados.")
        else:
            if visao_kanban == "Macro-Fases (5 colunas)":
                grupos = [
                    ("1️⃣ Entrada & Contato", ["1. Novo lead", "2. Primeiro contato"]),
                    ("2️⃣ Atendimento & Qualif.", ["3. Em atendimento", "4. Lead qualificado"]),
                    ("3️⃣ Visitas", ["5. Visita agendada", "6. Visita realizada"]),
                    ("4️⃣ Proposta & Negoc.", ["7. Proposta enviada", "8. Em negociação"]),
                    ("5️⃣ Fechamento / Perda", ["9. Venda concluída", "10. Perdido"]),
                ]
            else:
                grupos = [(etapa, [etapa]) for etapa in ETAPAS_FUNIL]

            cols = st.columns(len(grupos))
            for idx, (titulo_col, etapas_grupo) in enumerate(grupos):
                cards = [l for l in leads if l.etapa_funil in etapas_grupo]
                valor_total = sum(l.valor_orcamento or 0.0 for l in cards)

                with cols[idx]:
                    st.markdown(f"### {titulo_col}")
                    st.caption(f"**{len(cards)}** lead(s) | R$ {valor_total:,.0f}")
                    st.divider()

                    for card in cards:
                        icone = "🔥" if card.classificacao_atual == "LEAD QUENTE" else ("🌤️" if card.classificacao_atual == "LEAD MORNO" else "❄️")
                        with st.container(border=True):
                            st.markdown(f"**#{card.id} {card.nome_completo}**")
                            st.caption(f"📌 `{card.etapa_funil}`")
                            st.markdown(f"{icone} **{card.score_atual:.0f} pts** | 💰 R$ {card.valor_orcamento:,.0f}")
                            st.caption(f"👤 {mapa_corretores.get(card.corretor_id, 'Sem corretor')}")

                            # Botão rápido para avançar 1 etapa (até Venda concluída)
                            idx_atual = ETAPAS_FUNIL.index(card.etapa_funil) if card.etapa_funil in ETAPAS_FUNIL else 0
                            if idx_atual < 8:
                                prox_etapa = ETAPAS_FUNIL[idx_atual + 1]
                                if st.button(f"Avançar ➡️ {prox_etapa[:14]}...", key=f"adv_{card.id}", use_container_width=True):
                                    mover_lead_etapa(db, card, prox_etapa, usuario_logado.id, "Avanço rápido no quadro Kanban.")
                                    st.rerun()

    # =========================================================================
    # ABA 2: MOVIMENTAÇÃO DETALHADA COM OBSERVAÇÃO E MOTIVO DE PERDA
    # =========================================================================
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
                    obs_mov = st.text_area("Observações da Movimentação *", placeholder="Ex: Cliente gostou do apartamento e pediu simulação.")

                    if st.form_submit_button("✅ Confirmar Movimentação", type="primary"):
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

    # =========================================================================
    # ABA 3: REGISTRO DE PROPOSTAS E NEGOCIAÇÕES
    # =========================================================================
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
                valor_prop = p2.number_input("Valor da Proposta (R$) *", min_value=500.0, max_value=50000000.0, value=450000.0, step=5000.0)
                condicoes_prop = p2.text_input("Condições de Pagamento", placeholder="Ex: 20% entrada + 80% financiamento Caixa")

                if st.form_submit_button("📨 Registrar Proposta", type="primary"):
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
                    nc1.markdown(f"**Proposta #{n.id}** — Lead: **{n.lead.nome_completo if n.lead else 'N/A'}**\n\n{n.condicoes or 'Sem condições adicionais'}")
                    nc2.markdown(f"💰 **R$ {n.valor_proposta:,.2f}**\n\nData: {n.criado_em.strftime('%d/%m/%Y')}")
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
                            mover_lead_etapa(db, n.lead, "9. Venda concluída", usuario_logado.id, f"Proposta #{n.id} aprovada!")
                        st.rerun()

    # =========================================================================
    # ABA 4: LOG DE MOVIMENTAÇÕES DO FUNIL
    # =========================================================================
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
                    f"- **[{m.criado_em.strftime('%d/%m/%Y %H:%M')}]** **{nome_lead}** — {m.descricao} _(Responsável: {nome_resp})_"
                )