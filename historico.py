"""Histórico salarial 2022, 2024 e 2025-2026 (State of Data Brasil).

Usa as MESMAS regras do motor.py (vive no Brasil, vínculo CLT/PJ/servidor/freelancer, cargo da lista,
faixa -> ponto médio, sem cargo técnico = Gestão/Liderança), para os números de 2025 do histórico
serem idênticos aos do resto do app. Os CSVs de 2022 e 2024 ficam em dados_historico/ (aceita também com acento, e nomes com espaço ou _; NÃO em dados/:
o motor.carregar_base() lê o primeiro CSV que achar em dados/).
Valores NOMINAIS: não corrigidos pela inflação.
"""
import re
import unicodedata

import pandas as pd

import motor

ARQUIVOS = {  # ano -> trecho único do nome do arquivo
    2022: "State_of_data_2022",
    2024: "State_of_Data_2024",
}
NIVEIS_COMPARAVEIS = ["Júnior", "Pleno", "Sênior"]  # Especialista/Staff+ só existe em 2025

# Colunas do 2024 (mesmos nomes do 2025) e do 2022 (cabeçalho em formato de tupla) -> nomes do motor
COL_2024 = {
    "1.g_vive_no_brasil": "vive_brasil", "1.i.2_regiao_onde_mora": "regiao",
    "2.a_situação_de_trabalho": "contrato", "2.e_cargo_como_gestor": "cargo_gestor",
    "2.f_cargo_atual": "cargo_tecnico", "2.g_nivel": "senioridade", "2.h_faixa_salarial": "faixa_salarial",
}
COL_2022 = {
    "vive_no_brasil": "vive_brasil", "Regiao onde mora": "regiao",
    "Qual sua situação atual de trabalho?": "contrato", "Cargo como Gestor": "cargo_gestor",
    "Cargo Atual": "cargo_tecnico", "Nivel": "senioridade", "Faixa salarial": "faixa_salarial",
}
# Rótulos de cargo que mudaram em 2022 -> rótulo usado em 2024/2025
CARGO_2022 = {
    "Engenheiro de Dados/Arquiteto de Dados/Data Engineer/Data Architect": "Engenheiro de Dados/Data Engineer/Data Architect",
    "Engenheiro de Machine Learning/ML Engineer": "Engenheiro de Machine Learning/ML Engineer/AI Engineer",
    "Product Manager/ Product Owner (PM/APM/DPM/GPM/PO)": "Data Product Manager/ Product Manager (PM/APM/DPM/GPM/PO)",
    "Professor": "Professor/Pesquisador",
}
COLUNAS = ["ano", "regiao", "cargo", "grupo", "senioridade", "faixa_salarial", "salario"]


def _norm(txt):
    """Minúsculas, sem acento, sem espaço/_/-: 'dados_histórico' e 'dados historico' viram a mesma chave."""
    t = unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", t)


def _pasta():
    """Acha a pasta dos CSVs antigos mesmo se o nome vier com acento (dados_histórico)."""
    for p in motor.PASTA.iterdir():
        if p.is_dir() and _norm(p.name) == "dadoshistorico":
            return p
    return None


def _arquivo(ano):
    pasta = _pasta()
    if pasta is None:
        return None
    chave = _norm(ARQUIVOS[ano])
    achados = sorted(p for p in pasta.glob("*.csv") if chave in _norm(p.name))
    return achados[0] if achados else None


def _ler(ano):
    csv = _arquivo(ano)
    if csv is None:
        return None
    df = pd.read_csv(csv, low_memory=False)
    if ano == 2022:  # cabeçalhos como "('P2_h ', 'Faixa salarial')" -> "Faixa salarial"
        df.columns = [c.split("', '", 1)[-1].rstrip("')") if "', '" in c else c for c in df.columns]
        df = df[list(COL_2022)].rename(columns=COL_2022)
        df["cargo_tecnico"] = df["cargo_tecnico"].replace(CARGO_2022)
        df["vive_brasil"] = df["vive_brasil"].astype(int)
    else:
        df = df[list(COL_2024)].rename(columns=COL_2024)
        df["vive_brasil"] = df["vive_brasil"].astype(int)
    return df


def _padronizar(df, ano):
    """Aplica ao 2022/2024 o mesmo funil do motor.carregar_base()."""
    df = df[(df["vive_brasil"] == 1) & df["contrato"].isin(motor.VINCULOS)].copy()
    df["cargo_bruto"] = df["cargo_tecnico"].fillna(df["cargo_gestor"])
    df = df.dropna(subset=["faixa_salarial", "cargo_bruto", "regiao"])
    df = df[df["cargo_bruto"].isin(motor.CARGOS.values())].copy()
    df["cargo"] = df["cargo_bruto"].map({v: k for k, v in motor.CARGOS.items()})
    df["grupo"] = df["cargo"].map(motor.GRUPO)
    df["senioridade"] = df["senioridade"].fillna("Gestão/Liderança")
    df["faixa_salarial"] = df["faixa_salarial"].replace({motor.TIPO_FAIXA: "de R$ 25.001/mês a R$ 30.000/mês"})
    df["salario"] = df["faixa_salarial"].map(motor.PONTO_MEDIO)
    df = df.dropna(subset=["salario"])
    df["ano"] = ano
    return df[COLUNAS]


def anos_disponiveis():
    return [a for a in ARQUIVOS if _arquivo(a) is not None]


def carregar_historico(base):
    """DataFrame com 2022, 2024 (se os CSVs existirem em dados_historico/) e 2025 (vem da base do app)."""
    partes = []
    for ano in sorted(ARQUIVOS):
        bruto = _ler(ano)
        if bruto is not None:
            partes.append(_padronizar(bruto, ano))
    atual = base.df.copy()
    atual["ano"] = 2025
    partes.append(atual[COLUNAS])
    return pd.concat(partes, ignore_index=True)


def media_por(hist, por, min_n=motor.MIN_N):
    """Média salarial por ano e `por` (lista de colunas), só células com min_n respondentes ou mais."""
    por = por if isinstance(por, list) else [por]
    r = hist.groupby(["ano"] + por, observed=True)["salario"].agg(n="size", media="mean").reset_index()
    return r[r["n"] >= min_n]
