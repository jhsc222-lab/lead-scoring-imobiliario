import joblib
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GridSearchCV, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


class FeatureEngineer(BaseEstimator, TransformerMixin):
    def fit(self, X, y=None):
        return self

    def transform(self, X):
        df = X.copy()
        df['razao_valor_renda'] = df['valor_imovel'] / (df['renda_mensal'] + 1)
        df['atendimento_rapido'] = (df['tempo_resposta_min'] <= 15).astype(int)
        df['engajamento_diario'] = df['mensagens_trocadas'] / (df['dias_no_funil'] + 1)
        return df


def main():
    df = pd.read_csv('leads_imobiliarios.csv')

    print("=" * 60)
    print("1. ANÁLISE EXPLORATÓRIA DE DADOS (EDA)")
    print("=" * 60)
    print(f"Total de registros: {df.shape[0]} | Colunas: {df.shape[1]}")
    print("\nValores ausentes por coluna:")
    print(df.isnull().sum()[df.isnull().sum() > 0])
    print("\nDistribuição da variável alvo (fechou_negocio):")
    print(df['fechou_negocio'].value_counts(normalize=True).round(4) * 100)

    X = df.drop(columns=['fechou_negocio'])
    y = df['fechou_negocio']

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    num_features = [
        'renda_mensal', 'valor_imovel', 'tempo_resposta_min',
        'mensagens_trocadas', 'visita_realizada', 'simulacao_credito',
        'dias_no_funil', 'razao_valor_renda', 'atendimento_rapido', 'engajamento_diario'
    ]
    cat_features = ['canal_origem', 'finalidade', 'tipo_imovel']

    num_transformer = Pipeline(steps=[
        ('imputer', SimpleImputer(strategy='median')),
        ('scaler', StandardScaler())
    ])

    cat_transformer = Pipeline(steps=[
        ('imputer', SimpleImputer(strategy='most_frequent')),
        ('onehot', OneHotEncoder(handle_unknown='ignore'))
    ])

    preprocessor = ColumnTransformer(transformers=[
        ('num', num_transformer, num_features),
        ('cat', cat_transformer, cat_features)
    ])

    modelos = {
        'Regressão Logística (Baseline)': LogisticRegression(max_iter=1000, random_state=42),
        'Random Forest': RandomForestClassifier(n_estimators=200, max_depth=10, random_state=42),
        'Gradient Boosting': GradientBoostingClassifier(random_state=42)
    }

    print("\n" + "=" * 60)
    print("2. TREINAMENTO E COMPARAÇÃO DOS MODELOS")
    print("=" * 60)

    resultados = []

    for nome, modelo in modelos.items():
        pipe = Pipeline(steps=[
            ('feature_eng', FeatureEngineer()),
            ('preprocessor', preprocessor),
            ('classifier', modelo)
        ])

        pipe.fit(X_train, y_train)
        y_pred = pipe.predict(X_test)
        y_proba = pipe.predict_proba(X_test)[:, 1]

        resultados.append({
            'Modelo': nome,
            'Accuracy': round(accuracy_score(y_test, y_pred), 4),
            'Precision': round(precision_score(y_test, y_pred), 4),
            'Recall': round(recall_score(y_test, y_pred), 4),
            'F1-Score': round(f1_score(y_test, y_pred), 4),
            'ROC-AUC': round(roc_auc_score(y_test, y_proba), 4)
        })

    df_resultados = pd.DataFrame(resultados).sort_values(by='ROC-AUC', ascending=False)
    print(df_resultados.to_string(index=False))

    print("\n" + "=" * 60)
    print("3. OTIMIZAÇÃO DE HIPERPARÂMETROS (GRID SEARCH - GRADIENT BOOSTING)")
    print("=" * 60)

    pipe_gb = Pipeline(steps=[
        ('feature_eng', FeatureEngineer()),
        ('preprocessor', preprocessor),
        ('classifier', GradientBoostingClassifier(random_state=42))
    ])

    param_grid = {
        'classifier__n_estimators': [100, 200],
        'classifier__learning_rate': [0.05, 0.1],
        'classifier__max_depth': [3, 4]
    }

    grid = GridSearchCV(pipe_gb, param_grid, cv=5, scoring='roc_auc', n_jobs=-1)
    grid.fit(X_train, y_train)

    melhor_modelo = grid.best_estimator_
    y_pred_final = melhor_modelo.predict(X_test)
    y_proba_final = melhor_modelo.predict_proba(X_test)[:, 1]

    print(f"Melhores Hiperparâmetros: {grid.best_params_}")
    print(f"ROC-AUC Final no Teste: {roc_auc_score(y_test, y_proba_final):.4f}")
    print(f"F1-Score Final no Teste: {f1_score(y_test, y_pred_final):.4f}")
    print("\nRelatório de Classificação Final:")
    print(classification_report(y_test, y_pred_final))

    joblib.dump(melhor_modelo, 'modelo_lead_scoring.joblib')
    print("Pipeline salvo com sucesso em 'modelo_lead_scoring.joblib'!")


if __name__ == '__main__':
    main()