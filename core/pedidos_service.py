from datetime import datetime
import pandas as pd


def obter_catalogo_cliente(df_produtos: pd.DataFrame) -> pd.DataFrame:
    """
    Filtra apenas os produtos liberados para venda ('disponivel_pedido' == 'Sim')
    e retorna SOMENTE nome_produto e preco_unitario (ocultando estoque, lote,
    validade e peso).
    """
    colunas_saida = ["id_produto", "nome_produto", "preco_unitario"]
    if df_produtos is None or df_produtos.empty:
        return pd.DataFrame(columns=colunas_saida)

    df = df_produtos.copy()
    if "disponivel_pedido" in df.columns:
        df = df[df["disponivel_pedido"].astype(str).str.strip().str.lower() == "sim"]

    if df.empty:
        return pd.DataFrame(columns=colunas_saida)

    df["preco_unitario"] = pd.to_numeric(df["preco_unitario"], errors="coerce").fillna(0.0)
    df = df[df["preco_unitario"] > 0]

    disponiveis_colunas = [c for c in colunas_saida if c in df.columns]
    return df[disponiveis_colunas].reset_index(drop=True)


def finalizar_pedido_cliente(
    cliente: dict,
    itens_carrinho: list[dict],
    forma_pagamento: str,
    salvar_pedido_fn,
    salvar_itens_fn,
) -> dict:
    """
    Valida o carrinho, calcula subtotais e valor total no servidor,
    e grava o pedido com status 'Novo' e 'lido_admin = Não'.
    """
    if not itens_carrinho:
        raise ValueError("Selecione pelo menos um item antes de finalizar o pedido.")

    if not forma_pagamento or not str(forma_pagamento).strip():
        raise ValueError("Escolha uma forma de pagamento.")

    agora = datetime.now()
    id_pedido = f"PED-{agora.strftime('%Y%m%d-%H%M%S')}"
    data_hora_str = agora.strftime("%d/%m/%Y %H:%M:%S")

    linhas_itens = []
    valor_total = 0.0

    for idx, item in enumerate(itens_carrinho, start=1):
        qtd = int(item.get("quantidade", 0))
        if qtd <= 0:
            continue

        preco = float(item.get("preco_unitario", 0.0))
        if preco < 0:
            continue

        subtotal = round(qtd * preco, 2)
        valor_total = round(valor_total + subtotal, 2)

        linhas_itens.append({
            "id_item_pedido": f"{id_pedido}-{idx:02d}",
            "id_pedido": id_pedido,
            "id_produto": str(item.get("id_produto", "")).strip(),
            "nome_produto": str(item.get("nome_produto", "")).strip(),
            "quantidade": qtd,
            "valor_unitario": preco,
            "subtotal": subtotal,
        })

    if not linhas_itens:
        raise ValueError("A quantidade dos itens deve ser maior que zero.")

    cabecalho_pedido = {
        "id_pedido": id_pedido,
        "data_hora": data_hora_str,
        "id_cliente": str(cliente.get("id_cliente", "")).strip(),
        "nome_cliente": str(cliente.get("nome_razao_social", "")).strip(),
        "endereco_entrega": str(cliente.get("endereco_entrega", "")).strip(),
        "valor_total": valor_total,
        "forma_pagamento": str(forma_pagamento).strip(),
        "status_pagamento": "Pendente",
        "status_pedido": "Novo",
        "lido_admin": "Não",
        "id_separacao": "",
    }

    salvar_pedido_fn(cabecalho_pedido)
    salvar_itens_fn(linhas_itens)
    return cabecalho_pedido


def contar_pedidos_nao_lidos(df_pedidos: pd.DataFrame) -> int:
    """
    Retorna a quantidade de pedidos ainda não marcados como lidos/tratados pelo administrador.
    """
    if df_pedidos is None or df_pedidos.empty or "lido_admin" not in df_pedidos.columns:
        return 0

    nao_lidos = df_pedidos["lido_admin"].astype(str).str.strip().str.lower().isin(["não", "nao", "false", "0"])
    return int(nao_lidos.sum())


def marcar_pedido_como_lido(id_pedido: str, atualizar_pedido_fn) -> bool:
    """Marca um pedido específico como lido pelo administrador."""
    return bool(atualizar_pedido_fn(id_pedido=id_pedido, campos={"lido_admin": "Sim"}))


def enviar_pedido_para_separacao(
    id_pedido: str,
    df_pedidos: pd.DataFrame,
    df_itens_pedido: pd.DataFrame,
    atualizar_pedido_fn,
    criar_checklist_separacao_fn,
) -> str:
    """
    Envia os itens do pedido para a fila/check-list de separação do sistema principal
    e atualiza o status do pedido para 'Em Separação' (com 'lido_admin = Sim').
    """
    if df_pedidos is None or df_pedidos.empty:
        raise ValueError("Base de pedidos vazia.")

    filtro_pedido = df_pedidos[df_pedidos["id_pedido"].astype(str) == str(id_pedido)]
    if filtro_pedido.empty:
        raise ValueError(f"Pedido '{id_pedido}' não encontrado.")

    pedido = filtro_pedido.iloc[0].to_dict()
    itens = []
    if df_itens_pedido is not None and not df_itens_pedido.empty:
        itens = df_itens_pedido[df_itens_pedido["id_pedido"].astype(str) == str(id_pedido)].to_dict(
            orient="records"
        )

    id_separacao = f"SEP-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

    criar_checklist_separacao_fn(
        id_separacao=id_separacao,
        id_pedido=str(id_pedido),
        cliente=pedido.get("nome_cliente", ""),
        endereco=pedido.get("endereco_entrega", ""),
        itens=itens,
    )

    atualizar_pedido_fn(
        id_pedido=str(id_pedido),
        campos={
            "status_pedido": "Em Separação",
            "lido_admin": "Sim",
            "id_separacao": id_separacao,
        },
    )
    return id_separacao
