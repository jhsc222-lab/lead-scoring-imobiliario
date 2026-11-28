import numpy as np
import pandas as pd

def gerar_dataset(n_samples=3000, seed=42):
    np.random.seed(seed)

    canais = ['Portal Imobiliário', 'Instagram/Facebook Ads', 'Google Search', 'Indicação', 'Site Próprio']
    finalidades = ['Compra - Moradia', 'Compra - Investimento', 'Locação']
    tipos_imovel = ['Apartamento', 'Casa em Condomínio', 'Studio/Kitnet', 'Comercial']

    canal_origem = np.random.choice(canais, size=n_samples, p=[0.35, 0.25, 0.15, 0.10, 0.15])
    finalidade = np.random.choice(finalidades, size=n_samples, p=[0.50, 0.20, 0.30])
    tipo_imovel = np.random.choice(tipos_imovel, size=n_samples, p=[0.55, 0.20, 0.15, 0.10])

    # Tempo de primeira resposta do corretor em minutos
    tempo_resposta_min = np.round(np.random.exponential(scale=45, size=n_samples) + 1, 1)
    tempo_resposta_min = np.clip(tempo_resposta_min, 1, 720)

    # Renda mensal declarada (R$) e valor do imóvel de interesse (R$)
    renda_mensal = np.round(np.random.lognormal(mean=9.1, sigma=0.55, size=n_samples), -2)
    renda_mensal = np.clip(renda_mensal, 2500, 60000)

    valor_imovel = np.where(
        finalidade == 'Locação',
        renda_mensal * np.random.uniform(0.20, 0.55, size=n_samples),
        renda_mensal * np.random.uniform(35, 95, size=n_samples)
    )
    valor_imovel = np.round(valor_imovel, -3)

    # Interações no funil
    mensagens_trocadas = np.random.poisson(lam=6, size=n_samples)
    visita_realizada = np.random.choice([0, 1], size=n_samples, p=[0.68, 0.32])
    simulacao_credito = np.random.choice([0, 1], size=n_samples, p=[0.60, 0.40])
    dias_no_funil = np.random.randint(1, 60, size=n_samples)

    # Regra latente realista de probabilidade de conversão
    score = (
        -2.2
        + (visita_realizada * 1.85)
        + (simulacao_credito * 1.15)
        + (np.where(tempo_resposta_min <= 10, 1.10, np.where(tempo_resposta_min <= 30, 0.45, -0.65)))
        + (np.where(canal_origem == 'Indicação', 1.20, np.where(canal_origem == 'Site Próprio', 0.65, 0.0)))
        + (np.clip(mensagens_trocadas, 0, 15) * 0.09)
        - (dias_no_funil * 0.025)
    )

    # Penalizar se o imóvel for muito caro para a renda
    razao_imovel_renda = valor_imovel / renda_mensal
    score -= np.where((finalidade != 'Locação') & (razao_imovel_renda > 80), 1.3, 0.0)
    score -= np.where((finalidade == 'Locação') & (razao_imovel_renda > 0.40), 1.4, 0.0)

    prob = 1 / (1 + np.exp(-score))
    fechou_negocio = np.random.binomial(1, prob)

    df = pd.DataFrame({
        'canal_origem': canal_origem,
        'finalidade': finalidade,
        'tipo_imovel': tipo_imovel,
        'renda_mensal': renda_mensal,
        'valor_imovel': valor_imovel,
        'tempo_resposta_min': tempo_resposta_min,
        'mensagens_trocadas': mensagens_trocadas,
        'visita_realizada': visita_realizada,
        'simulacao_credito': simulacao_credito,
        'dias_no_funil': dias_no_funil,
        'fechou_negocio': fechou_negocio
    })

    # Inserir ~4% de missing values intencionais para demonstrar imputação no pipeline
    for col in ['renda_mensal', 'tempo_resposta_min', 'canal_origem']:
        mask = np.random.rand(n_samples) < 0.04
        df.loc[mask, col] = np.nan

    df.to_csv('leads_imobiliarios.csv', index=False)
    print(f"Dataset gerado com sucesso! Shape: {df.shape}")
    print(f"Taxa de conversão (target=1): {df['fechou_negocio'].mean():.2%}")

if __name__ == '__main__':
    gerar_dataset()
    