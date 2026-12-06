import base64
from datetime import datetime
import json
from pathlib import Path
import urllib.error
import urllib.request
import pandas as pd

try:
    import streamlit as st
except ImportError:
    st = None

ARQUIVO_DADOS = Path(__file__).resolve().parent.parent / "dados_sistema.json"


def _estrutura_padrao() -> dict:
    return {
        "produtos": [],
        "pedidos_clientes": [],
        "itens_pedido": [],
        "auditoria": [],
    }


def _normalizar_estado(dados: dict | None) -> dict:
    base = _estrutura_padrao()
    if isinstance(dados, dict):
        for chave in ("produtos", "pedidos_clientes", "itens_pedido", "auditoria"):
            if isinstance(dados.get(chave), list):
                base[chave] = dados[chave]
    return base


def _config_github() -> dict | None:
    if st is None:
        return None
    try:
        token = str(st.secrets.get("github_token", "")).strip()
        repo = str(
            st.secrets.get("github_repo", "andersonmullernovo-create/CEMV")
        ).strip()
        branch = str(st.secrets.get("github_branch", "main")).strip()
        caminho = str(
            st.secrets.get("github_arquivo_dados", "dados_sistema.json")
        ).strip().lstrip("/")
        if token and repo and caminho:
            return {
                "token": token,
                "repo": repo,
                "branch": branch,
                "caminho": caminho,
            }
    except Exception:
        pass
    return None


def _github_get(cfg: dict) -> tuple[dict | None, str | None]:
    url = (
        f"https://api.github.com/repos/{cfg['repo']}/contents/{cfg['caminho']}"
        f"?ref={cfg['branch']}"
    )
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {cfg['token']}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "CEMV-Storage-Sync",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            sha = payload.get("sha")
            raw_b64 = str(payload.get("content", "")).replace("\n", "")
            if raw_b64:
                texto = base64.b64decode(raw_b64).decode("utf-8")
                return _normalizar_estado(json.loads(texto)), sha
            return _estrutura_padrao(), sha
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None, None
        if st is not None:
            st.warning(f"⚠️ GitHub GET ({e.code}) em {cfg['caminho']}: {e.reason}")
    except Exception as e:
        if st is not None:
            st.warning(f"⚠️ Erro ao ler do GitHub: {e}")
    return None, None


def _github_put(cfg: dict, dados: dict, sha: str | None) -> bool:
    url = f"https://api.github.com/repos/{cfg['repo']}/contents/{cfg['caminho']}"
    conteudo_json = json.dumps(dados, ensure_ascii=False, indent=2)
    conteudo_b64 = base64.b64encode(conteudo_json.encode("utf-8")).decode("ascii")

    corpo = {
        "message": f"Atualiza {cfg['caminho']} via portal/gestao",
        "content": conteudo_b64,
        "branch": cfg["branch"],
    }
    if sha:
        corpo["sha"] = sha

    req = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode("utf-8"),
        method="PUT",
        headers={
            "Authorization": f"Bearer {cfg['token']}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "CEMV-Storage-Sync",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15):
            return True
    except urllib.error.HTTPError as e:
        detalhe = ""
        try:
            detalhe = e.read().decode("utf-8")
        except Exception:
            detalhe = e.reason
        if st is not None:
            st.error(f"❌ GitHub PUT ({e.code}) falhou: {detalhe}")
        return False
    except Exception as e:
        if st is not None:
            st.error(f"❌ Erro ao gravar no GitHub: {e}")
        return False


def _salvar_local(dados: dict):
    ARQUIVO_DADOS.parent.mkdir(parents=True, exist_ok=True)
    with open(ARQUIVO_DADOS, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)


def _carregar_local() -> dict:
    if not ARQUIVO_DADOS.exists():
        dados = _estrutura_padrao()
        _salvar_local(dados)
        return dados
    try:
        with open(ARQUIVO_DADOS, "r", encoding="utf-8") as f:
            return _normalizar_estado(json.load(f))
    except Exception:
        return _estrutura_padrao()


def carregar_estado() -> dict:
    cfg = _config_github()
    if cfg:
        remoto, _ = _github_get(cfg)
        if remoto is not None:
            _salvar_local(remoto)
            return remoto

    return _carregar_local()


def salvar_estado(dados: dict):
    estado_novo = _normalizar_estado(dados)
    _salvar_local(estado_novo)

    cfg = _config_github()
    if cfg:
        remoto_atual, sha_atual = _github_get(cfg)
        if remoto_atual is not None:
            ids_novos_ped = {
                str(p.get("id_pedido")) for p in estado_novo["pedidos_clientes"]
            }
            for p_rem in remoto_atual.get("pedidos_clientes", []):
                if str(p_rem.get("id_pedido")) not in ids_novos_ped:
                    estado_novo["pedidos_clientes"].append(p_rem)

            ids_ped_finais = {
                str(p.get("id_pedido")) for p in estado_novo["pedidos_clientes"]
            }
            ids_itens_existentes = {
                (
                    str(i.get("id_pedido")),
                    str(i.get("id_produto")),
                    str(i.get("nome_produto")),
                )
                for i in estado_novo["itens_pedido"]
            }
            for it_rem in remoto_atual.get("itens_pedido", []):
                chave_it = (
                    str(it_rem.get("id_pedido")),
                    str(it_rem.get("id_produto")),
                    str(it_rem.get("nome_produto")),
                )
                if (
                    str(it_rem.get("id_pedido")) in ids_ped_finais
                    and chave_it not in ids_itens_existentes
                ):
                    estado_novo["itens_pedido"].append(it_rem)

            # Preserva registros de auditoria antigos para não perder histórico
            chaves_aud = {
                (
                    str(a.get("Data", a.get("data_hora", ""))),
                    str(a.get("Utilizador", a.get("usuario", ""))),
                    str(a.get("Acao", a.get("acao", ""))),
                    str(a.get("Item", a.get("detalhes", ""))),
                    str(a.get("Quantidade", "")),
                )
                for a in estado_novo["auditoria"]
            }
            for a_rem in remoto_atual.get("auditoria", []):
                chave_a = (
                    str(a_rem.get("Data", a_rem.get("data_hora", ""))),
                    str(a_rem.get("Utilizador", a_rem.get("usuario", ""))),
                    str(a_rem.get("Acao", a_rem.get("acao", ""))),
                    str(a_rem.get("Item", a_rem.get("detalhes", ""))),
                    str(a_rem.get("Quantidade", "")),
                )
                if chave_a not in chaves_aud:
                    estado_novo["auditoria"].append(a_rem)

            if not estado_novo["produtos"] and remoto_atual.get("produtos"):
                estado_novo["produtos"] = remoto_atual["produtos"]

        _github_put(cfg, estado_novo, sha_atual)
        _salvar_local(estado_novo)


def sincronizar_historico_auditoria(df_hist: pd.DataFrame):
    """Salva o histórico de auditoria junto com o backup JSON (local + GitHub)."""
    if df_hist is None or df_hist.empty:
        return
    estado = carregar_estado()
    registros = []
    for _, r in df_hist.iterrows():
        registros.append({
            "Data": str(r.get("Data", datetime.now().strftime("%Y-%m-%d %H:%M"))),
            "Utilizador": str(r.get("Utilizador", "Sistema")),
            "Acao": str(r.get("Acao", "")),
            "Item": str(r.get("Item", "")),
            "Quantidade": r.get("Quantidade", 0),
        })
    estado["auditoria"] = registros
    salvar_estado(estado)


def df_auditoria_backup() -> pd.DataFrame:
    estado = carregar_estado()
    if not estado.get("auditoria"):
        return pd.DataFrame(columns=["Data", "Utilizador", "Acao", "Item", "Quantidade"])
    return pd.DataFrame(estado["auditoria"])


def sincronizar_produtos_estoque(itens_estoque: list[dict]):
    """
    Recebe a lista de itens do estoque no app principal e atualiza os produtos
    disponíveis no portal do cliente mantendo id, nome, preço e disponibilidade.
    """
    if itens_estoque is None:
        return

    estado = carregar_estado()
    produtos_formatados = []

    for idx, item in enumerate(itens_estoque, start=1):
        nome = str(
            item.get("nome_produto")
            or item.get("Produto")
            or item.get("produto")
            or item.get("nome")
            or ""
        ).strip()
        if not nome:
            continue

        preco_raw = (
            item.get("preco_unitario")
            if item.get("preco_unitario") is not None
            else item.get(
                "Preco_Unitario",
                item.get("preco", item.get("valor_unitario", 0.0)),
            )
        )
        try:
            preco = float(str(preco_raw).replace("R$", "").replace(",", ".").strip())
        except Exception:
            preco = 0.0

        disponivel = str(item.get("disponivel_pedido", "Sim")).strip()
        if disponivel.lower() not in ("sim", "não", "nao"):
            disponivel = "Sim"

        id_raw = (
            item.get("id_produto")
            or item.get("Codigo_Barras")
            or item.get("codigo_barras")
            or f"PROD-{idx:03d}"
        )

        produtos_formatados.append({
            "id_produto": str(id_raw).strip(),
            "nome_produto": nome,
            "preco_unitario": preco,
            "disponivel_pedido": disponivel,
        })

    estado["produtos"] = produtos_formatados
    salvar_estado(estado)


def df_produtos_portal() -> pd.DataFrame:
    estado = carregar_estado()
    if not estado["produtos"]:
        return pd.DataFrame(
            columns=["id_produto", "nome_produto", "preco_unitario", "disponivel_pedido"]
        )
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
