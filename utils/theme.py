from typing import Optional
import streamlit as st

PALETTE = {
    "bg_main": "#101114",
    "bg_sidebar": "#18191E",
    "bg_card": "#202229",
    "bg_secondary": "#292C35",
    "accent": "#6366F1",
    "accent_hover": "#4F46E5",
    "accent_soft": "rgba(99, 102, 241, 0.14)",
    "text_primary": "#F3F4F6",
    "text_secondary": "#9CA3AF",
    "border": "#2E323D",
    "success": "#10B981",
    "success_bg": "rgba(16, 185, 129, 0.14)",
    "warning": "#F59E0B",
    "warning_bg": "rgba(245, 158, 11, 0.14)",
    "danger": "#EF4444",
    "danger_bg": "rgba(239, 68, 68, 0.14)",
}


def mascarar_email(email: Optional[str], forcar: bool = False) -> str:
    if not email:
        return "Não informado"
    ativo = forcar or st.session_state.get("modo_privacidade", True)
    if not ativo or "@" not in email:
        return email
    usuario, dominio = email.split("@", 1)
    prefixo = usuario[:2] if len(usuario) > 2 else usuario[:1]
    return f"{prefixo}***@{dominio}"


def mascarar_telefone(telefone: Optional[str], forcar: bool = False) -> str:
    if not telefone:
        return ""
    ativo = forcar or st.session_state.get("modo_privacidade", True)
    if not ativo or len(telefone) < 6:
        return telefone
    return f"{telefone[:4]}*****{telefone[-4:]}"


def aplicar_tema_saas():
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"], .stApp {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
            background-color: {PALETTE['bg_main']};
            color: {PALETTE['text_primary']};
        }}

        .block-container {{
            padding-top: 2.2rem !important;
            padding-bottom: 3rem !important;
            max-width: 1440px;
        }}

        [data-testid="stSidebar"] {{
            background-color: {PALETTE['bg_sidebar']} !important;
            border-right: 1px solid {PALETTE['border']};
        }}
        [data-testid="stSidebar"] .block-container {{
            padding-top: 1.5rem !important;
        }}

        h1 {{
            font-weight: 700 !important;
            letter-spacing: -0.025em !important;
            color: {PALETTE['text_primary']} !important;
            font-size: 1.85rem !important;
        }}
        h2, h3 {{
            font-weight: 600 !important;
            letter-spacing: -0.015em !important;
            color: {PALETTE['text_primary']} !important;
        }}
        p, label, span {{
            color: {PALETTE['text_primary']};
        }}

        [data-testid="stVerticalBlockBorderWrapper"] {{
            background-color: {PALETTE['bg_card']} !important;
            border: 1px solid {PALETTE['border']} !important;
            border-radius: 12px !important;
            padding: 1.1rem 1.25rem !important;
            transition: border-color 0.2s ease;
        }}
        [data-testid="stVerticalBlockBorderWrapper"]:hover {{
            border-color: #3E4352 !important;
        }}

        [data-testid="stForm"] {{
            background-color: {PALETTE['bg_card']} !important;
            border: 1px solid {PALETTE['border']} !important;
            border-radius: 14px !important;
            padding: 1.5rem !important;
        }}

        .stTextInput input, .stNumberInput input, .stTextArea textarea, .stDateInput input, .stTimeInput input {{
            background-color: {PALETTE['bg_secondary']} !important;
            color: {PALETTE['text_primary']} !important;
            border: 1px solid {PALETTE['border']} !important;
            border-radius: 8px !important;
            min-height: 42px !important;
            padding: 0.5rem 0.75rem !important;
            font-size: 0.92rem !important;
        }}
        .stTextInput input:focus, .stNumberInput input:focus, .stTextArea textarea:focus {{
            border-color: {PALETTE['accent']} !important;
            box-shadow: 0 0 0 2px {PALETTE['accent_soft']} !important;
        }}
        [data-baseweb="select"] > div {{
            background-color: {PALETTE['bg_secondary']} !important;
            border: 1px solid {PALETTE['border']} !important;
            border-radius: 8px !important;
            min-height: 42px !important;
        }}

        .stTextInput label, .stNumberInput label, .stSelectbox label, .stTextArea label, .stDateInput label, .stTimeInput label {{
            font-size: 0.84rem !important;
            font-weight: 500 !important;
            color: {PALETTE['text_secondary']} !important;
            margin-bottom: 0.3rem !important;
        }}

        .stButton > button {{
            border-radius: 8px !important;
            font-weight: 500 !important;
            min-height: 40px !important;
            padding: 0.45rem 1rem !important;
            border: 1px solid {PALETTE['border']} !important;
            background-color: {PALETTE['bg_secondary']} !important;
            color: {PALETTE['text_primary']} !important;
            transition: all 0.18s ease !important;
        }}
        .stButton > button:hover {{
            border-color: {PALETTE['accent']} !important;
            background-color: #323642 !important;
        }}
        .stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button {{
            background: linear-gradient(135deg, {PALETTE['accent']} 0%, #4F46E5 100%) !important;
            border: none !important;
            color: #FFFFFF !important;
            font-weight: 600 !important;
            min-height: 44px !important;
            box-shadow: 0 4px 12px rgba(99, 102, 241, 0.25) !important;
        }}
        .stButton > button[kind="primary"]:hover, [data-testid="stFormSubmitButton"] > button:hover {{
            background: linear-gradient(135deg, #4F46E5 0%, #4338CA 100%) !important;
            transform: translateY(-1px);
        }}

        .stTabs [data-baseweb="tab-list"] {{
            gap: 8px;
            background-color: {PALETTE['bg_sidebar']};
            padding: 6px;
            border-radius: 10px;
            border: 1px solid {PALETTE['border']};
            margin-bottom: 1.25rem;
        }}
        .stTabs [data-baseweb="tab"] {{
            border-radius: 7px !important;
            padding: 8px 16px !important;
            font-weight: 500 !important;
            color: {PALETTE['text_secondary']} !important;
            background-color: transparent !important;
        }}
        .stTabs [aria-selected="true"] {{
            background-color: {PALETTE['bg_secondary']} !important;
            color: {PALETTE['text_primary']} !important;
            border: 1px solid {PALETTE['border']} !important;
        }}

        [data-testid="stMetric"] {{
            background-color: {PALETTE['bg_card']};
            border: 1px solid {PALETTE['border']};
            border-radius: 12px;
            padding: 1rem 1.2rem;
        }}
        [data-testid="stMetricLabel"] {{
            color: {PALETTE['text_secondary']} !important;
            font-size: 0.82rem !important;
            font-weight: 500 !important;
        }}
        [data-testid="stMetricValue"] {{
            color: {PALETTE['text_primary']} !important;
            font-size: 1.65rem !important;
            font-weight: 700 !important;
        }}

        hr {{
            border-color: {PALETTE['border']} !important;
            margin: 1.5rem 0 !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(titulo: str, subtitulo: str, categoria: str = ""):
    cat_html = (
        f"<div style='font-size:0.75rem; font-weight:600; text-transform:uppercase; "
        f"letter-spacing:0.08em; color:{PALETTE['accent']}; margin-bottom:6px; padding-top:4px;'>{categoria}</div>"
        if categoria else ""
    )
    st.markdown(
        f"""
        <div style="margin-bottom: 1.5rem; padding-bottom: 1rem; border-bottom: 1px solid {PALETTE['border']};">
            {cat_html}
            <div style="font-size: 1.75rem; font-weight: 700; color: {PALETTE['text_primary']}; letter-spacing: -0.02em; line-height: 1.2;">
                {titulo}
            </div>
            <div style="font-size: 0.95rem; color: {PALETTE['text_secondary']}; margin-top: 6px;">
                {subtitulo}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

def render_kpi_card(titulo: str, valor: str, descricao: str, delta: str = "", cor_delta: str = "neutral"):
    cores = {
        "positive": (PALETTE["success"], PALETTE["success_bg"]),
        "warning": (PALETTE["warning"], PALETTE["warning_bg"]),
        "danger": (PALETTE["danger"], PALETTE["danger_bg"]),
        "neutral": (PALETTE["accent"], PALETTE["accent_soft"]),
    }
    fg, bg = cores.get(cor_delta, cores["neutral"])
    delta_html = (
        f"<div style='margin-bottom:0.55rem;'>"
        f"<span style='display:inline-block; background:{bg}; color:{fg}; border:1px solid {fg}33; "
        f"padding:3px 10px; border-radius:999px; font-size:0.72rem; font-weight:600; white-space:nowrap;'>"
        f"{delta}</span></div>"
        if delta else ""
    )
    st.markdown(
        f"""
        <div style="background:{PALETTE['bg_card']}; border:1px solid {PALETTE['border']};
                    border-radius:12px; padding:1.2rem; height:100%; margin-bottom:0.75rem; box-sizing:border-box; overflow:hidden;">
            {delta_html}
            <div style="font-size:0.84rem; font-weight:500; color:{PALETTE['text_secondary']}; margin-bottom:0.35rem; line-height:1.3;">
                {titulo}
            </div>
            <div style="font-size:1.75rem; font-weight:700; color:{PALETTE['text_primary']}; letter-spacing:-0.02em; margin-bottom:0.4rem; line-height:1.15;">
                {valor}
            </div>
            <div style="font-size:0.79rem; color:{PALETTE['text_secondary']}; line-height:1.35;">
                {descricao}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def badge_html(texto: str, tipo: str = "neutral") -> str:
    mapa = {
        "quente": (PALETTE["danger"], PALETTE["danger_bg"]),
        "morno": (PALETTE["warning"], PALETTE["warning_bg"]),
        "frio": ("#60A5FA", "rgba(96, 165, 250, 0.14)"),
        "ativo": (PALETTE["success"], PALETTE["success_bg"]),
        "convertido": (PALETTE["success"], PALETTE["success_bg"]),
        "inativo": (PALETTE["text_secondary"], PALETTE["bg_secondary"]),
        "perdido": (PALETTE["danger"], PALETTE["danger_bg"]),
        "accent": (PALETTE["accent"], PALETTE["accent_soft"]),
    }
    fg, bg = mapa.get(tipo.lower(), (PALETTE["text_secondary"], PALETTE["bg_secondary"]))
    return (
        f"<span style='display:inline-block; background:{bg}; color:{fg}; "
        f"border:1px solid {fg}33; padding:3px 10px; border-radius:999px; "
        f"font-size:0.75rem; font-weight:600; white-space:nowrap;'>{texto}</span>"
    )


def render_empty_state(titulo: str, descricao: str):
    st.markdown(
        f"""
        <div style="background:{PALETTE['bg_card']}; border:1px dashed {PALETTE['border']};
                    border-radius:12px; padding:2.5rem 1.5rem; text-align:center; margin:1rem 0;">
            <div style="font-size:1.05rem; font-weight:600; color:{PALETTE['text_primary']}; margin-bottom:6px;">
                {titulo}
            </div>
            <div style="font-size:0.88rem; color:{PALETTE['text_secondary']}; max-width:480px; margin:0 auto;">
                {descricao}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )