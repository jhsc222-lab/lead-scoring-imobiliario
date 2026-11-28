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


def _render_coluna_kanban(db: Session, usuario_logado: Usuario, titulo_col: str, etapas_grupo: list, leads: list, mapa_corretores: dict):
    cards = [l for l in leads if l.etapa_funil in etapas_grupo]
    valor_total = sum(l.valor_orcamento or 0.0 for l in cards)

    with st.container(border=True):
        st.markdown(f"### {titulo_col}")
        st.caption(f"**{len(cards)}** lead(s) · **R$ {valor_total:,.0f}**")
        st.divider()

        if not cards:
            st.caption("_Nenhum lead nesta etapa._")
            return

        for card in cards:
            icone = (
                "🔥"
                if card.classificacao_atual == "LEAD QUENTE"
                else ("🌤️" if card.classificacao_atual == "LEAD MORNO" else "❄️")
            )
            with st.container(border=True):
                st.markdown(f"**#{card.id} — {card.nome_completo}**")
                st.caption(f"Etapa: `{card.etapa_funil}`")
                st.markdown(f"{icone} **{card.score_atual:.0f} pts** · R$ {card.valor_orcamento:,.0f}")
                st.caption(f"Corretor: {mapa_corretores.get(card.corretor_id, 'Sem corretor')}")

                idx_atual = ETAPAS_FUNIL.index(card.etapa_funil) if card.etapa_funil in ETAPAS_FUNIL else 0
                if idx_atual < 8:
                    prox_etapa = ETAPAS_FUNIL[idx_atual + 1]
                    if st.button(f"Avançar → {prox_etapa}", key=f"adv_{card.id}", use_container_width=True):
                        mover_lead_etapa(db, card, prox_etapa, usuario_logado.id, "Avanço rápido no quadro Kanban.")
                        st.rerun()


def render_funil_kanban(db: Session, usuario_logado: Usuario):
    st.markdown(
        """
        <style>
        div[data-testid="stHorizontalBlock"] {
            gap: 1rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    h1, h2 = st.columns([4, 1.2])
    h1.header("CRM & Funil de Vendas (Kanban)")
    with h2:
        st.write("")
        if st.button("⛶ Tela Cheia / Menu", key="btn_toggle_sidebar_kanban", use_container_width=True):
            _alternar_sidebar_js()

    leads = listar_leads_visiveis(db, usuario_logado)
    corretores = db.query(Corretor).all()
    mapa_corretores = {c.id: c.usuario.nome for c in corretores if c.usuario}

    top1, top2, top3 = st.columns([2, 1.8, 1.4])
    filtro_corretor = "Todos"
    if usuario_logado.perfil in ["ADMINISTRADOR", "GESTOR"]:
        opcoes_c = ["Todos", "Sem atribuição"] + list(mapa_corretores.values())
        filtro_corretor = top1.selectbox("Filtrar por Corretor", opcoes_c)
    else:
        top1.markdown(f"Visualizando carteira de: **{usuario_logado.nome}**")

    visao_kanban = top2.radio(
        "Agrupamento do Quadro",
        ["Macro-Fases (Grade Larga)", "Todas as 10 Etapas"],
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
                    st.success(f"{len(resultado_dist)} lead(s) distribuído(s) automaticamente!")
                    st.rerun()

    if filtro_corretor == "Sem atribuição":
        leads = [l for l in leads if l.corretor_id is None]
    elif filtro_corretor != "Todos":
        leads = [l for l in leads if mapa_corretores.get(l.corretor_id) == filtro_corretor]

    st.divider()

    tab_quadro, tab_mover, tab_propostas, tab_historico = st.tabs([
        "Quadro Kanban",
        "Movimentar Etapa",
        "Propostas & Negociações",
        "Histórico de Movimentações",
    ])

    with tab_quadro:
        if not leads:
            st.info("Nenhum lead no funil com os filtros selecionados.")
        elif visao_kanban == "Macro-Fases (Grade Larga)":
            grupos_linha1 = [
                ("1. Entrada & Contato", ["1. Novo lead", "2. Primeiro contato"]),
                ("2. Atendimento & Qualificação", ["3. Em atendimento", "4. Lead qualificado"]),
                ("3. Visitas", ["5. Visita agendada", "6. Visita realizada"]),
            ]
            grupos_linha2 = [
                ("4. Proposta & Negociação", ["7. Proposta enviada", "8. Em negociação"]),
                ("5. Fechamento / Perda", ["9. Venda concluída", "10. Perdido"]),
            ]

            cols1 = st.columns(3)
            for idx, (titulo_col, etapas_grupo) in enumerate(grupos_linha1):
                with cols1[idx]:
                    _render_coluna_kanban(db, usuario_logado, titulo_col, etapas_grupo, leads, mapa_corretores)

            st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)

            cols2 = st.columns(2)
            for idx, (titulo_col, etapas_grupo) in enumerate(grupos_linha2):
                with cols2[idx]:
                    _render_coluna_kanban(db, usuario_logado, titulo_col, etapas_grupo, leads, mapa_corretores)
        else:
            for i in range(0, len(ETAPAS_FUNIL), 2):
                par = ETAPAS_FUNIL[i : i + 2]
                cols_par = st.columns(len(par))
                for idx, etapa in enumerate(par):
                    with cols_par[idx]:
                        _render_coluna_kanban(db, usuario_logado, etapa, [etapa], leads, mapa_corretores)
                st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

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
                opcoes_