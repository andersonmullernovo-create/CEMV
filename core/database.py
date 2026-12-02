import pandas as pd
import streamlit as st
import gspread
from google.oauth2.service_account import Credentials

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

# Nomes padrão das abas na planilha
ABA_PRODUTOS = "Produtos"
ABA_CLIENTES = "Clientes"
ABA_PEDIDOS = "Pedidos_Clientes"
ABA_ITENS_PEDIDO = "Itens_Pedido"


@st.cache_resource
def conectar_planilha():
    """
    Cria e reutiliza a conexão autenticada com o Google Sheets a partir de st.secrets.
    Aceita 'planilha_url' ou 'planilha_id' em st.secrets.
    """
    if "gcp_service_account" not in st.secrets:
        raise KeyError("Configuração 'gcp_service_account' não encontrada em st.secrets.")

    creds_dict = dict(st.secrets["gcp_service_account"])
    creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
    cliente_gs = gspread.authorize(creds)

    if "planilha_url" in st.secrets and str(st.secrets["planilha_url"]).strip():
        return cliente_gs.open_by_url(str(st.secrets["planilha_url"]).strip())
    if "planilha_id" in st.secrets and str(st.secrets["planilha_id"]).strip():
        return cliente_gs.open_by_key(str(st.secrets["planilha_id"]).strip())

    raise KeyError("Defina 'planilha_url' ou 'planilha_id' em st.secrets.")


def obter_ou_criar_aba(nome_aba: str, cabecalhos_padrao: list[str] | None = None):
    """Retorna a worksheet pelo nome ou cria a aba com cabeçalhos se ainda não existir."""
    sh = conectar_planilha()
    try:
        return sh.worksheet(nome_aba)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=nome_aba, rows=500, cols=max(10, len(cabecalhos_padrao or [])))
        if cabecalhos_padrao:
            ws.append_row(cabecalhos_padrao, value_input_option="USER_ENTERED")
        return ws


@st.cache_data(ttl=15)
def ler_aba(nome_aba: str, cabecalhos_padrao: list[str] | None = None) -> pd.DataFrame:
    """
    Lê uma aba do Google Sheets e devolve um DataFrame com cache curto (15s)
    para reduzir chamadas à API mantendo os dados atualizados.
    """
    ws = obter_ou_criar_aba(nome_aba, cabecalhos_padrao=cabecalhos_padrao)
    registros = ws.get_all_records()
    if not registros:
        colunas = ws.row_values(1) or (cabecalhos_padrao or [])
        return pd.DataFrame(columns=colunas)
    return pd.DataFrame(registros)


def limpar_cache_dados():
    """Limpa o cache de leitura após inserir ou atualizar registros na planilha."""
    ler_aba.clear()


def adicionar_linha(nome_aba: str, registro: dict, cabecalhos_padrao: list[str] | None = None):
    """Adiciona uma linha alinhada aos cabeçalhos da aba e limpa o cache."""
    ws = obter_ou_criar_aba(nome_aba, cabecalhos_padrao=cabecalhos_padrao)
    cabecalhos = ws.row_values(1)
    if not cabecalhos and cabecalhos_padrao:
        ws.append_row(cabecalhos_padrao, value_input_option="USER_ENTERED")
        cabecalhos = cabecalhos_padrao

    linha = [registro.get(col, "") for col in cabecalhos]
    ws.append_row(linha, value_input_option="USER_ENTERED")
    limpar_cache_dados()


def adicionar_varias_linhas(
    nome_aba: str,
    registros: list[dict],
    cabecalhos_padrao: list[str] | None = None,
):
    """Adiciona múltiplas linhas (ex.: itens de um pedido) de uma única vez e limpa o cache."""
    if not registros:
        return
    ws = obter_ou_criar_aba(nome_aba, cabecalhos_padrao=cabecalhos_padrao)
    cabecalhos = ws.row_values(1)
    if not cabecalhos and cabecalhos_padrao:
        ws.append_row(cabecalhos_padrao, value_input_option="USER_ENTERED")
        cabecalhos = cabecalhos_padrao

    linhas = [[reg.get(col, "") for col in cabecalhos] for reg in registros]
    ws.append_rows(linhas, value_input_option="USER_ENTERED")
    limpar_cache_dados()


def atualizar_registro(
    nome_aba: str,
    coluna_chave: str,
    valor_chave: str,
    campos: dict,
    cabecalhos_padrao: list[str] | None = None,
) -> bool:
    """
    Localiza a linha pela coluna chave (ex.: 'id_pedido') e atualiza os campos informados.
    Retorna True se encontrou e atualizou, ou False caso contrário.
    """
    ws = obter_ou_criar_aba(nome_aba, cabecalhos_padrao=cabecalhos_padrao)
    cabecalhos = ws.row_values(1)
    if coluna_chave not in cabecalhos:
        raise ValueError(f"Coluna chave '{coluna_chave}' não encontrada na aba '{nome_aba}'.")

    col_chave_idx = cabecalhos.index(coluna_chave) + 1
    celula = ws.find(str(valor_chave), in_column=col_chave_idx)
    if not celula:
        return False

    for chave, novo_valor in campos.items():
        if chave in cabecalhos:
            col_idx = cabecalhos.index(chave) + 1
            ws.update_cell(celula.row, col_idx, novo_valor)

    limpar_cache_dados()
    return True


# --- Funções específicas prontas para o módulo de Pedidos e Clientes ---

def carregar_produtos() -> pd.DataFrame:
    return ler_aba(
        ABA_PRODUTOS,
        cabecalhos_padrao=["id_produto", "nome_produto", "preco_unitario", "disponivel_pedido", "unidade_venda"],
    )


def carregar_clientes() -> pd.DataFrame:
    return ler_aba(
        ABA_CLIENTES,
        cabecalhos_padrao=[
            "id_cliente",
            "usuario",
            "senha_hash",
            "ativo",
            "nome_razao_social",
            "documento",
            "telefone",
            "email",
            "endereco_entrega",
            "condicao_pagamento",
        ],
    )


def carregar_pedidos_clientes() -> pd.DataFrame:
    return ler_aba(
        ABA_PEDIDOS,
        cabecalhos_padrao=[
            "id_pedido",
            "data_hora",
            "id_cliente",
            "nome_cliente",
            "endereco_entrega",
            "valor_total",
            "forma_pagamento",
            "status_pagamento",
            "status_pedido",
            "lido_admin",
            "id_separacao",
        ],
    )


def carregar_itens_pedido() -> pd.DataFrame:
    return ler_aba(
        ABA_ITENS_PEDIDO,
        cabecalhos_padrao=[
            "id_item_pedido",
            "id_pedido",
            "id_produto",
            "nome_produto",
            "quantidade",
            "valor_unitario",
            "subtotal",
        ],
    )


def salvar_pedido_cliente(cabecalho: dict):
    adicionar_linha(ABA_PEDIDOS, cabecalho)


def salvar_itens_pedido(itens: list[dict]):
    adicionar_varias_linhas(ABA_ITENS_PEDIDO, itens)


def atualizar_pedido_cliente(id_pedido: str, campos: dict) -> bool:
    return atualizar_registro(ABA_PEDIDOS, "id_pedido", id_pedido, campos)
