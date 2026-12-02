import hashlib
import hmac
import os
import pandas as pd


def gerar_hash_senha(senha: str) -> str:
    """
    Gera um hash seguro no formato 'salt$hash' usando PBKDF2-HMAC-SHA256.
    Use para gravar senhas de clientes na aba 'Clientes' (nunca salve senha pura).
    """
    if not senha:
        raise ValueError("A senha não pode estar vazia.")
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        senha.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    )
    return f"{salt}${dk.hex()}"


def verificar_senha(senha_digitada: str, senha_armazenada: str) -> bool:
    """
    Compara a senha digitada no login com o hash 'salt$hash' armazenado na planilha.
    """
    if not senha_digitada or not senha_armazenada or "$" not in str(senha_armazenada):
        return False
    try:
        salt, hash_salvo = str(senha_armazenada).strip().split("$", 1)
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            senha_digitada.encode("utf-8"),
            salt.encode("utf-8"),
            100_000,
        )
        return hmac.compare_digest(dk.hex(), hash_salvo)
    except Exception:
        return False


def autenticar_cliente(df_clientes: pd.DataFrame, usuario: str, senha: str) -> dict | None:
    """
    Valida usuário e senha na tabela 'Clientes' e exige que o campo 'ativo' seja 'Sim'.
    Retorna um dicionário com os dados do cliente (sem 'senha_hash') ou None se inválido.
    """
    if df_clientes is None or df_clientes.empty:
        return None
    if not usuario or not senha:
        return None

    colunas_necessarias = {"usuario", "senha_hash", "ativo"}
    if not colunas_necessarias.issubset(set(df_clientes.columns)):
        return None

    df = df_clientes.copy()
    usuario_limpo = str(usuario).strip().lower()

    filtro = df[
        (df["usuario"].astype(str).str.strip().str.lower() == usuario_limpo)
        & (df["ativo"].astype(str).str.strip().str.lower() == "sim")
    ]

    if filtro.empty:
        return None

    cliente = filtro.iloc[0].to_dict()
    if verificar_senha(senha, cliente.get("senha_hash", "")):
        cliente.pop("senha_hash", None)
        return cliente

    return None


def gerar_hash_para_cadastro(senha_inicial: str) -> str:
    """
    Atalho para gerar o hash de um novo cliente antes de salvar na aba 'Clientes'.
    """
    return gerar_hash_senha(senha_inicial)
