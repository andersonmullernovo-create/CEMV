import json
from pathlib import Path
import pandas as pd

ARQUIVO_DADOS = Path(__file__).resolve().parent.parent / "dados_sistema.json"


def _estrutura_padrao() -> dict:
    return {
        "produtos": [],
        "pedidos_clientes": [],
        "itens_pedido": [],
    }


def carregar_estado() -> dict:
    if not ARQUIVO_DADOS.exists():
        dados = _estrutura_padrao()
        salvar_estado(dados)
        return dados
    try:
        with open(ARQUIVO_DADOS, "r", encoding="utf-8") as f:
            dados = json.load(f)
        base = _estrutura_padrao()
        base.update(dados)
        return base
    except Exception:
        return _estrutura_padrao()


def salvar_estado(dados: dict):
    with open(ARQUIVO_DADOS, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)


def sincronizar_produtos_estoque(itens_estoque: list[dict]):
    """
    Recebe a lista de itens do estoque no app principal e atualiza os produtos
    disponíveis no portal do cliente mantendo apenas id, nome, preço e disponibilidade.
    """
    estado = carregar_estado()
    produtos_formatados = []

    for idx, item in enumerate(itens_estoque, start=1):
        nome = str(
            item.get("nome_produto")
            or item.get("produto")
            or item.get("nome")
            or ""
        ).strip()
        if not nome:
            continue

        preco_raw = (
            item.get("preco_unitario")
            if item.get("preco_unitario") is not None
            else item.get("preco", item.get("valor_unitario", 0.0))
        )
        try:
            preco = float(str(preco_raw).replace("R$", "").replace(",", ".").strip())
        except Exception:
            preco = 0.0

        disponivel = str(item.get("disponivel_pedido", "Sim")).strip()
        if disponivel.lower() not in ("sim", "não", "nao"):
            disponivel = "Sim"

        produtos_formatados.append({
            "id_produto": str(item.get("id_produto") or f"PROD-{idx:03d}"),
            "nome_produto": nome,
            "preco_unitario": preco,
            "disponivel_pedido": disponivel,
        })

    estado["produtos"] = produtos_formatados
    salvar_estado(estado)


def df_produtos_portal() -> pd.DataFrame:
    estado = carregar_estado()
    if not estado["produtos"]:
        return pd.DataFrame(columns=["id_produto", "nome_produto", "preco_unitario", "disponivel_pedido"])
    return pd.DataFrame(estado["produtos"])


def df_pedidos_portal() -> pd.DataFrame:
    estado = carregar_estado()
    if not estado["pedidos_clientes"]:
        return pd.DataFrame()
    return pd.DataFrame(estado["pedidos_clientes"])


def df_itens_pedido_portal() -> pd.DataFrame:
    estado = carregar_estado()
    if not estado["itens_pedido"]:
        return pd.DataFrame()
    return pd.DataFrame(estado["itens_pedido"])


def registrar_pedido_portal(cabecalho: dict):
    estado = carregar_estado()
    estado["pedidos_clientes"].append(cabecalho)
    salvar_estado(estado)


def registrar_itens_pedido_portal(itens: list[dict]):
    estado = carregar_estado()
    estado["itens_pedido"].extend(itens)
    salvar_estado(estado)


def atualizar_pedido_portal(id_pedido: str, campos: dict) -> bool:
    estado = carregar_estado()
    atualizado = False
    for ped in estado["pedidos_clientes"]:
        if str(ped.get("id_pedido")) == str(id_pedido):
            ped.update(campos)
            atualizado = True
            break
    if atualizado:
        salvar_estado(estado)
    return atualizado
