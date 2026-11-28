import streamlit as st
from sqlalchemy.orm import Session
from database.models import Imovel, Usuario
from services.auth_service import registrar_auditoria
from utils.theme import (
    PALETTE,
    badge_html,
    render_empty_state,
    render_kpi_card,
    render_page_header,
)


def _badge_status_imovel(status: str) -> str:
    mapa = {
        "DISPONIVEL": ("Disponível", "ativo"),
        "RESERVADO": ("Reservado", "morno"),
        "VENDIDO": ("Vendido", "accent"),
        "ALUGADO": ("Alugado", "accent"),
    }
    label, tipo = mapa.get(status, (status, "inativo"))
    return badge_html(label, tipo)


def render_catalogo_imoveis(db: Session, usuario_logado: Usuario):
    render_page_header(
        "Carteira de Imóveis",
        "Portfólio ativo para recomendação automática e cruzamento de perfil com leads.",
        categoria="Gestão Comercial",
    )

    tab_lista, tab_novo = st.tabs(["Portfólio de Imóveis", "Cadastrar Novo Imóvel"])

    with tab_lista:
        imoveis = db.query(Imovel).order_by(Imovel.criado_em.desc()).all()

        total_im = len(imoveis)
        disp_im = sum(1 for i in imoveis if i.status == "DISPONIVEL")
        vgv_disp = sum(i.valor or 0.0 for i in imoveis if i.status == "DISPONIVEL")

        k1, k2, k3 = st.columns(3)
        with k1:
            render_kpi_card("Total na Carteira", f"{total_im}", "Imóveis cadastrados", delta="Portfólio", cor_delta="neutral")
        with k2:
            render_kpi_card("Disponíveis para Match", f"{disp_im}", "Prontos para oferta", delta="Ativos", cor_delta="positive")
        with k3:
            render_kpi_card("VGV Disponível", f"R$ {vgv_disp:,.0f}", "Valor geral de venda/locação", delta="Carteira", cor_delta="neutral")

        st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

        if not imoveis:
            render_empty_state(
                "Nenhum imóvel cadastrado na carteira",
                "Cadastre imóveis na aba ao lado para ativar o cruzamento automático de compatibilidade no Perfil 360° dos leads.",
            )
        else:
            # Grade de 2 colunas de cards comerciais
            for idx in range(0, len(imoveis), 2):
                cols = st.columns(2)
                for col_idx in range(2):
                    if idx + col_idx >= len(imoveis):
                        break
                    im = imoveis[idx + col_idx]
                    with cols[col_idx]:
                        with st.container(border=True):
                            st.markdown(
                                f"""
                                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
                                    <span style="font-size:0.78rem; font-weight:700; color:{PALETTE['accent']}; letter-spacing:0.05em;">
                                        REF · {im.codigo_ref}
                                    </span>
                                    {_badge_status_imovel(im.status)}
                                </div>
                                <div style="font-size:1.08rem; font-weight:700; color:{PALETTE['text_primary']}; margin-bottom:4px;">
                                    {im.titulo}
                                </div>
                                <div style="font-size:0.84rem; color:{PALETTE['text_secondary']}; margin-bottom:12px;">
                                    {im.cidade} — {im.regiao}
                                </div>
                                <div style="display:flex; justify-content:space-between; align-items:baseline;
                                            padding-top:10px; border-top:1px solid {PALETTE['border']};">
                                    <div style="font-size:0.84rem; color:{PALETTE['text_secondary']};">
                                        {im.tipo_imovel} · {im.finalidade} · <strong>{im.quartos} quarto(s)</strong>
                                    </div>
                                    <div style="font-size:1.15rem; font-weight:700; color:{PALETTE['text_primary']};">
                                        R$ {im.valor:,.0f}
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )

                            if usuario_logado.perfil in ["ADMINISTRADOR", "GESTOR"]:
                                st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
                                novo_st = st.selectbox(
                                    "Status comercial do imóvel",
                                    ["DISPONIVEL", "RESERVADO", "VENDIDO", "ALUGADO"],
                                    index=["DISPONIVEL", "RESERVADO", "VENDIDO", "ALUGADO"].index(im.status),
                                    key=f"st_im_{im.id}",
                                )
                                if novo_st != im.status:
                                    im.status = novo_st
                                    db.commit()
                                    registrar_auditoria(db, usuario_logado.id, "STATUS_IMOVEL", "Imovel", im.id, f"Status={novo_st}")
                                    st.rerun()

    with tab_novo:
        with st.form("form_novo_imovel"):
            st.markdown("#### 1. Identificação e Classificação")
            c1, c2 = st.columns(2)
            codigo = c1.text_input("Código de Referência *", placeholder="Ex: AP-1042")
            titulo = c2.text_input("Título Comercial *", placeholder="Ex: Apartamento 3 dorms próximo ao metrô")
            tipo = c1.selectbox("Tipo de Imóvel *", ["Apartamento", "Casa em Condomínio", "Studio/Kitnet", "Comercial"])
            finalidade = c2.selectbox("Finalidade *", ["Compra - Moradia", "Compra - Investimento", "Locação"])

            st.divider()
            st.markdown("#### 2. Localização e Valores")
            c3, c4 = st.columns(2)
            cidade = c3.text_input("Cidade *", value="São Paulo")
            regiao = c4.text_input("Bairro / Região *", placeholder="Ex: Pinheiros")
            valor = c3.number_input("Valor do Imóvel (R$) *", min_value=500.0, max_value=50000000.0, value=480000.0, step=10000.0)
            quartos = c4.number_input("Quantidade de Quartos", min_value=1, max_value=15, value=2)

            st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
            if st.form_submit_button("Cadastrar Imóvel na Carteira", type="primary", use_container_width=True):
                if not codigo.strip() or not titulo.strip() or not regiao.strip():
                    st.error("Preencha código de referência, título e região.")
                elif db.query(Imovel).filter(Imovel.codigo_ref == codigo.strip().upper()).first():
                    st.error("Já existe um imóvel cadastrado com este código de referência.")
                else:
                    im = Imovel(
                        codigo_ref=codigo.strip().upper(),
                        titulo=titulo.strip(),
                        tipo_imovel=tipo,
                        finalidade=finalidade,
                        cidade=cidade.strip(),
                        regiao=regiao.strip(),
                        valor=float(valor),
                        quartos=int(quartos),
                        status="DISPONIVEL",
                    )
                    db.add(im)
                    db.commit()
                    registrar_auditoria(db, usuario_logado.id, "CRIAR_IMOVEL", "Imovel", im.id, f"Ref={im.codigo_ref}")
                    st.success(f"Imóvel '{im.codigo_ref}' adicionado à carteira.")
                    st.rerun()