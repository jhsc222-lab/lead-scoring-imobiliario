from datetime import datetime
from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
)
from sqlalchemy.orm import relationship
from database.connection import Base


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(120), nullable=False)
    email = Column(String(150), unique=True, index=True, nullable=False)
    senha_hash = Column(String(256), nullable=False)
    perfil = Column(String(30), nullable=False, default="CORRETOR")  # ADMINISTRADOR, GESTOR, CORRETOR
    ativo = Column(Boolean, default=True)
    token_recuperacao = Column(String(100), nullable=True)
    criado_em = Column(DateTime, default=datetime.utcnow)

    corretor = relationship("Corretor", back_populates="usuario", uselist=False)
    atividades = relationship("HistoricoAtividade", back_populates="usuario")


class Corretor(Base):
    __tablename__ = "corretores"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), unique=True, nullable=False)
    creci = Column(String(40), nullable=True)
    telefone = Column(String(30), nullable=True)
    especialidade_regiao = Column(String(120), nullable=True)
    especialidade_tipo = Column(String(80), nullable=True)
    meta_mensal_vendas = Column(Integer, default=3)
    disponivel_distribuicao = Column(Boolean, default=True)

    usuario = relationship("Usuario", back_populates="corretor")
    leads = relationship("Lead", back_populates="corretor")


class Imovel(Base):
    __tablename__ = "imoveis"

    id = Column(Integer, primary_key=True, index=True)
    codigo_ref = Column(String(40), unique=True, nullable=False)
    titulo = Column(String(180), nullable=False)
    tipo_imovel = Column(String(60), nullable=False)       # Apartamento, Casa em Condomínio, Studio/Kitnet, Comercial
    finalidade = Column(String(60), nullable=False)        # Compra - Moradia, Compra - Investimento, Locação
    cidade = Column(String(100), nullable=False)
    regiao = Column(String(100), nullable=False)
    valor = Column(Float, nullable=False)
    quartos = Column(Integer, default=2)
    status = Column(String(30), default="DISPONIVEL")      # DISPONIVEL, RESERVADO, VENDIDO, ALUGADO
    criado_em = Column(DateTime, default=datetime.utcnow)


class Lead(Base):
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    nome_completo = Column(String(150), nullable=False)
    telefone = Column(String(30), index=True, nullable=False)
    email = Column(String(150), index=True, nullable=True)
    cidade = Column(String(100), nullable=True)
    regiao_interesse = Column(String(100), nullable=True)

    # Perfil do Imóvel e Financeiro
    tipo_imovel = Column(String(60), nullable=False, default="Apartamento")
    finalidade = Column(String(60), nullable=False, default="Compra - Moradia")
    renda_mensal = Column(Float, nullable=False, default=8000.0)
    valor_orcamento = Column(Float, nullable=False, default=400000.0)
    forma_pagamento = Column(String(60), default="Financiamento Bancário")  # À vista, Financiamento Bancário, FGTS + Financiamento, Permuta
    interesse_financiamento = Column(Boolean, default=True)
    simulacao_credito = Column(Boolean, default=False)
    quartos_desejados = Column(Integer, default=2)
    urgencia = Column(String(30), default="Média")  # Imediata (até 30 dias), Média (1 a 3 meses), Baixa (+3 meses)

    # Origem, Funil e Atendimento
    canal_origem = Column(String(80), nullable=False, default="Portal Imobiliário")
    corretor_id = Column(Integer, ForeignKey("corretores.id"), nullable=True)
    etapa_funil = Column(String(60), nullable=False, default="1. Novo lead")
    status_comercial = Column(String(40), nullable=False, default="Ativo")  # Ativo, Qualificado, Convertido, Perdido
    motivo_perda = Column(String(150), nullable=True)

    # Métricas operacionais para o Modelo de IA
    tempo_resposta_min = Column(Float, default=30.0)
    mensagens_trocadas = Column(Integer, default=1)
    visita_realizada = Column(Boolean, default=False)
    disponibilidade_visita = Column(String(60), default="Fins de semana")

    # Score atual em cache + flags de UX e LGPD
    score_atual = Column(Float, default=0.0)
    classificacao_atual = Column(String(30), default="LEAD FRIO")
    favorito = Column(Boolean, default=False)
    consentimento_lgpd = Column(Boolean, default=True)
    observacoes = Column(Text, nullable=True)

    criado_em = Column(DateTime, default=datetime.utcnow)
    atualizado_em = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    ultimo_contato_em = Column(DateTime, default=datetime.utcnow)

    corretor = relationship("Corretor", back_populates="leads")
    interacoes = relationship("Interacao", back_populates="lead", cascade="all, delete-orphan")
    tarefas = relationship("Tarefa", back_populates="lead", cascade="all, delete-orphan")
    agendamentos = relationship("Agendamento", back_populates="lead", cascade="all, delete-orphan")
    negociacoes = relationship("Negociacao", back_populates="lead", cascade="all, delete-orphan")
    pontuacoes = relationship("Pontuacao", back_populates="lead", cascade="all, delete-orphan")


class Interacao(Base):
    __tablename__ = "interacoes"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    tipo = Column(String(50), nullable=False)  # WhatsApp, Ligação, E-mail, Visita, Mudança de Etapa, Nota Interna
    descricao = Column(Text, nullable=False)
    etapa_anterior = Column(String(60), nullable=True)
    nova_etapa = Column(String(60), nullable=True)
    criado_em = Column(DateTime, default=datetime.utcnow)

    lead = relationship("Lead", back_populates="interacoes")


class Tarefa(Base):
    __tablename__ = "tarefas"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    responsavel_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    titulo = Column(String(160), nullable=False)
    tipo = Column(String(50), default="Follow-up")  # Ligação, WhatsApp, Envio de Proposta, Follow-up
    prazo = Column(DateTime, nullable=False)
    concluida = Column(Boolean, default=False)
    concluida_em = Column(DateTime, nullable=True)
    observacoes = Column(Text, nullable=True)

    lead = relationship("Lead", back_populates="tarefas")


class Agendamento(Base):
    __tablename__ = "agendamentos"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    corretor_id = Column(Integer, ForeignKey("corretores.id"), nullable=False)
    imovel_id = Column(Integer, ForeignKey("imoveis.id"), nullable=True)
    tipo = Column(String(50), default="Visita Presencial")  # Visita Presencial, Visita Virtual, Reunião/Ligação
    data_hora = Column(DateTime, nullable=False)
    status = Column(String(40), default="Agendado")  # Agendado, Realizado, Cancelado, No-Show
    observacoes = Column(Text, nullable=True)

    lead = relationship("Lead", back_populates="agendamentos")


class Negociacao(Base):
    __tablename__ = "negociacoes"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    imovel_id = Column(Integer, ForeignKey("imoveis.id"), nullable=True)
    corretor_id = Column(Integer, ForeignKey("corretores.id"), nullable=False)
    valor_proposta = Column(Float, nullable=False)
    condicoes = Column(Text, nullable=True)
    status = Column(String(40), default="Em Análise")  # Em Análise, Contraproposta, Aprovada, Recusada
    criado_em = Column(DateTime, default=datetime.utcnow)

    lead = relationship("Lead", back_populates="negociacoes")


class Pontuacao(Base):
    __tablename__ = "pontuacoes"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    score = Column(Float, nullable=False)
    probabilidade_ml = Column(Float, nullable=False)
    classificacao = Column(String(30), nullable=False)
    justificativa = Column(Text, nullable=False)
    fatores_positivos = Column(Text, nullable=False)
    fatores_negativos = Column(Text, nullable=False)
    recomendacao = Column(Text, nullable=False)
    calculado_em = Column(DateTime, default=datetime.utcnow)

    lead = relationship("Lead", back_populates="pontuacoes")


class HistoricoAtividade(Base):
    __tablename__ = "historico_atividades"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    acao = Column(String(100), nullable=False)
    entidade = Column(String(60), nullable=False)
    entidade_id = Column(Integer, nullable=True)
    detalhes = Column(Text, nullable=True)
    criado_em = Column(DateTime, default=datetime.utcnow)

    usuario = relationship("Usuario", back_populates="atividades")
    