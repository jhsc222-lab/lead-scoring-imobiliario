from typing import Optional
import streamlit as st

PALETTE = {
    "bg_main": "#0E1016",
    "bg_sidebar": "#141720",
    "bg_card": "#1A1E29",
    "bg_secondary": "#232836",
    "accent": "#6366F1",
    "accent_hover": "#4F46E5",
    "accent_soft": "rgba(99, 102, 241, 0.16)",
    "text_primary": "#F3F4F6",
    "text_secondary": "#9CA3AF",
    "border": "#2B3142",
    "success": "#10B981",
    "success_bg": "rgba(16, 185, 129, 0.15)",
    "warning": "#F59E0B",
    "warning_bg": "rgba(245, 158, 11, 0.15)",
    "danger": "#EF4444",
    "danger_bg": "rgba(239, 68, 68, 0.15)",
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
            color-scheme: dark;
        }}

        .block-container {{
            padding-top: 2rem !important;
            padding-bottom: 3rem !important;
            max-width: 1480px;
        }}

        [data-testid="stSidebar"] {{
            background-color: {PALETTE['bg_sidebar']} !important;
            border-right: 1px solid {PALETTE['border']};
        }}
        [data-testid="stSidebar"] .block-container {{
            padding-top: 1.4rem !important;
        }}

        h1 {{
            font-weight: 700 !important;
            letter-spacing: -0.025em !important;
            color: {PALETTE['text_primary']} !important;
            font-size: 1.8rem !important;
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
            padding: 1rem 1.2rem !important;
            transition: border-color 0.2s ease;
        }}
        [data-testid="stVerticalBlockBorderWrapper"]:hover {{
            border-color: #3D455C !important;
        }}

        [data-testid="stForm"] {{
            background-color: {PALETTE['bg_card']} !important;
            border: 1px solid {PALETTE['border']} !important;
            border-radius: 14px !important;
            padding: 1.4rem !important;
        }}

        .stTextInput input, .stNumberInput input, .stTextArea textarea, .stDateInput input, .stTimeInput input {{
            background-color: {PALETTE['bg_secondary']} !important;
            color: {PALETTE['text_primary']} !important;
            border: 1px solid {PALETTE['border']} !important;
            border-radius: 8px !important;
            min-height: 40px !important;
            padding: 0.45rem 0.75rem !important;
            font-size: 0.9rem !important;
        }}
        .stTextInput input:focus, .stNumberInput input:focus, .stTextArea textarea:focus {{
            border-color: {PALETTE['accent']} !important;
            box-shadow: 0 0 0 2px {PALETTE['accent_soft']} !important;
        }}

        [data-baseweb="select"] > div {{
            background-color: {PALETTE['bg_secondary']} !important;
            border: 1px solid {PALETTE['border']} !important;
            border-radius: 8px !important;
            min-height: 40px !important;
            color: {PALETTE['text_primary']} !important;
        }}

        button[kind="primary"] {{
            background: linear-gradient(135deg, {PALETTE['accent']}, {PALETTE['accent_hover']}) !important;
            border: none !important;
            color: #FFFFFF !important;
            font-weight: 600 !important;
            border-radius: 8px !important;
        }}

        .stAlert {{
            background-color: {PALETTE['bg_secondary']} !important;
            color: {PALETTE['text_primary']} !important;
            border: 1px solid {PALETTE['border']} !important;
            border-radius: 10px !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(titulo: str, subtitulo: str = "", categoria: str = ""):
    cat_html = (
        f"<div style='font-size:0.72rem; font-weight:700; letter-spacing:0.08em; "
        f"text-transform:uppercase; color:{PALETTE['accent']}; margin-bottom:4px;'>{categoria}</div>"
        if categoria
        else ""
    )
    sub_html = (
        f"<div style='font-size:0.92rem; color:{PALETTE['text_secondary']}; margin-top:2px;'>{subtitulo}</div>"
        if subtitulo
        else ""
    )
    st.markdown(
        f"<div style='margin-bottom:1.1rem;'>{cat_html}"
        f"<div style='font-size:1.75rem; font-weight:700; color:{PALETTE['text_primary']}; letter-spacing:-0.02em;'>{titulo}</div>"
        f"{sub_html}</div>",
        unsafe_allow_html=True,
    )


def render_kpi_card(titulo: str, valor: str, subtexto: str = "", delta: str = "", cor_delta: str = "neutral"):
    cores_delta = {
        "positive": (PALETTE["success"], PALETTE["success_bg"]),
        "warning": (PALETTE["warning"], PALETTE["warning_bg"]),
        "danger": (PALETTE["danger"], PALETTE["danger_bg"]),
        "neutral": (PALETTE["text_secondary"], PALETTE["bg_secondary"]),
    }
    fg, bg = cores_delta.get(cor_delta, cores_delta["neutral"])
    delta_html = (
        f"<span style='background:{bg}; color:{fg}; font-size:0.72rem; font-weight:600; "
        f"padding:2px 8px; border-radius:999px;'>{delta}</span>"
        if delta
        else ""
    )
    st.markdown(
        f"""
        <div style="background:{PALETTE['bg_card']}; border:1px solid {PALETTE['border']}; border-radius:12px; padding:1rem 1.15rem;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                <span style="font-size:0.8rem; color:{PALETTE['text_secondary']}; font-weight:500;">{titulo}</span>
                {delta_html}
            </div>
            <div style="font-size:1.65rem; font-weight:700; color:{PALETTE['text_primary']}; line-height:1.15;">{valor}</div>
            <div style="font-size:0.78rem; color:{PALETTE['text_secondary']}; margin-top:5px;">{subtexto}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(titulo: str, descricao: str):
    st.markdown(
        f"""
        <div style="background:{PALETTE['bg_card']}; border:1px dashed {PALETTE['border']}; border-radius:12px;
                    padding:2rem 1.5rem; text-align:center; margin:0.5rem 0;">
            <div style="font-size:1rem; font-weight:600; color:{PALETTE['text_primary']}; margin-bottom:6px;">{titulo}</div>
            <div style="font-size:0.88rem; color:{PALETTE['text_secondary']};">{descricao}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def badge_html(texto: str, variante: str = "neutro") -> str:
    mapa = {
        "quente": (PALETTE["danger"], PALETTE["danger_bg"]),
        "morno": (PALETTE["warning"], PALETTE["warning_bg"]),
        "frio": ("#60A5FA", "rgba(96, 165, 250, 0.15)"),
        "ativo": (PALETTE["success"], PALETTE["success_bg"]),
        "inativo": (PALETTE["danger"], PALETTE["danger_bg"]),
        "neutro": (PALETTE["accent"], PALETTE["accent_soft"]),
    }
    fg, bg = mapa.get(variante, mapa["neutro"])
    return (
        f"<span style='background:{bg}; color:{fg}; border:1px solid {fg}44; "
        f"font-size:0.75rem; font-weight:600; padding:3px 9px; border-radius:999px; display:inline-block;'>"
        f"{texto}</span>"
    )