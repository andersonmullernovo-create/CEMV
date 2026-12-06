import streamlit as st
import pandas as pd

from core.auth import autenticar_cliente, gerar_hash_senha
from core.pedidos_service import (
    obter_catalogo_cliente,
    finalizar_pedido_cliente,
)
from core.storage_local import (
    df_produtos_portal,
    df_pedidos_portal,
    df_itens_pedido_portal,
    registrar_pedido_portal,
    registrar_itens_pedido_portal,
)

st.set_page_config(
    page_title="Portal de Pedidos - Clientes",
    page_icon="🛒",
    layout="centered",
)


@st.cache_data
def dados_clientes_iniciais() -> pd.DataFrame:
    """Base inicial de clientes para testes sem Google Sheets."""
    return pd.DataFrame([
        {
            "id_cliente": "CLI-001",
            "usuario": "cliente",
            "senha_hash": gerar_hash_senha("123456"),
            "ativo": "Sim",
            "nome_razao_social": "Mercado Exemplo Ltda",
            "documento": "00.000.000/0001-00",
            "telefone": "(48) 99999-9999",
            "email": "contato@mercadoexemplo.com.br",
            "endereco_entrega": "Rua Principal, 100 - Centro",
            "condicao_pagamento": "Pix",
        }
    ])


# --- Inicialização do Estado da Sessão ---
if "cliente_logado" not in st.session_state:
    st.session_state.cliente_logado = None
if "etapa_checkout" not in st.session_state:
    st.session_state.etapa_checkout = "catalogo"
if "carrinho" not in st.session_state:
    st.session_state.carrinho = []
if "ultimo_pedido" not in st.session_state:
    st.session_state.ultimo_pedido = None


def formatar_brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ==========================================
# 1. TELA DE LOGIN DO CLIENTE
# ==========================================
if st.session_state.cliente_logado is None:
    st.title("🛒 Portal de Pedidos")
    st.caption("Entre com seu usuário e senha para acessar o catálogo e fazer seus pedidos.")

    with st.form("form_login_cliente"):
        usuario = st.text_input("Usuário")
        senha = st.text_input("Senha", type="password")
        entrar = st.form_submit_button("Entrar", type="primary", use_container_width=True)

        if entrar:
            df_cli = dados_clientes_iniciais()
            cliente = autenticar_cliente(df_cli, usuario, senha)
            if cliente:
                st.session_state.cliente_logado = cliente
                st.session_state.etapa_checkout = "catalogo"
                st.session_state.carrinho = []
                st.rerun()
            else:
                st.error("Usuário ou senha inválidos, ou cadastro inativo.")

    st.stop()


# ==========================================
# 2. ÁREA LOGADA DO CLIENTE
# ==========================================
cliente = st.session_state.cliente_logado

col_header1, col_header2 = st.columns([4, 1])
with col_header1:
    st.subheader(f"Bem-vindo(a), {cliente.get('nome_razao_social', 'Cliente')}")
with col_header2:
    if st.button("Sair", use_container_width=True):
        st.session_state.cliente_logado = None
        st.session_state.carrinho = []
        st.session_state.etapa_checkout = "catalogo"
        st.session_state.ultimo_pedido = None
        st.rerun()

aba_pedido, aba_dados = st.tabs(["🛍️ Fazer Pedido", "👤 Meus Dados e Pedidos"])


# ------------------------------------------
# ABA 1: CATÁLOGO SINCRONIZADO E CHECKOUT
# ------------------------------------------
with aba_pedido:
    if st.session_state.etapa_checkout == "catalogo":
        col_top1, col_top2 = st.columns([3, 1])
        col_top1.markdown("### Lista de Produtos")
        if col_top2.button("🔄 Atualizar", key="btn_atualizar_cat", use_container_width=True):
            st.rerun()

        try:
            df_catalogo = obter_catalogo_cliente(df_produtos_portal())
        except Exception as e:
            st.error(f"Não foi possível carregar os produtos disponíveis: {e}")
            st.stop()

        if df_catalogo.empty:
            st.info("Nenhum produto disponível para pedido no momento.")
        else:
            busca = st.text_input("🔍 Buscar produto", placeholder="Digite o nome do item...")
            if busca:
                df_catalogo = df_catalogo[
                    df_catalogo["nome_produto"].astype(str).str.contains(busca, case=False, na=False)
                ]

            st.caption("Informe a quantidade desejada para cada item.")

            h1, h2, h3 = st.columns([4, 2, 2])
            h1.markdown("**Produto**")
            h2.markdown("**Valor Unit.**")
            h3.markdown("**Quantidade**")
            st.divider()

            itens_selecionados = []
            total_parcial = 0.0

            for idx, row in df_catalogo.iterrows():
                id_prod = str(row["id_produto"])
                nome_prod = str(row["nome_produto"])
                preco_unit = float(row["preco_unitario"])

                c1, c2, c3 = st.columns([4, 2, 2])
                c1.write(nome_prod)
                c2.write(formatar_brl(preco_unit) if preco_unit > 0 else "Sob consulta")
                qtd = c3.number_input(
                    f"Qtd_{idx}_{id_prod}",
                    min_value=0,
                    step=1,
                    key=f"qtd_item_{idx}_{id_prod}",
                    label_visibility="collapsed",
                )
                )

                if qtd > 0:
                    subtotal = round(int(qtd) * preco_unit, 2)
                    total_parcial = round(total_parcial + subtotal, 2)
                    itens_selecionados.append({
                        "id_produto": id_prod,
                        "nome_produto": nome_prod,
                        "preco_unitario": preco_unit,
                        "quantidade": int(qtd),
                        "subtotal": subtotal,
                    })

            st.divider()
            col_res1, col_res2 = st.columns([2, 2])
            col_res1.metric("Itens selecionados", f"{sum(i['quantidade'] for i in itens_selecionados)} un.")
            col_res2.metric("Total do Pedido", formatar_brl(total_parcial))

            if st.button(
                "Finalizar Pedido ➡️",
                type="primary",
                use_container_width=True,
                disabled=(len(itens_selecionados) == 0),
            ):
                st.session_state.carrinho = itens_selecionados
                st.session_state.etapa_checkout = "pagamento"
                st.rerun()

    elif st.session_state.etapa_checkout == "pagamento":
        st.markdown("### 💳 Finalização e Pagamento")

        carrinho = st.session_state.carrinho
        total_pedido = round(sum(i["subtotal"] for i in carrinho), 2)

        with st.container(border=True):
            st.markdown("**Resumo dos Itens:**")
            for item in carrinho:
                st.write(
                    f"- **{item['quantidade']}x** {item['nome_produto']} "
                    f"({formatar_brl(item['preco_unitario'])} un.) = **{formatar_brl(item['subtotal'])}**"
                )
            st.divider()
            st.subheader(f"Total a Pagar: {formatar_brl(total_pedido)}")

        st.write(f"**Endereço de Entrega:** {cliente.get('endereco_entrega', 'Não informado')}")

        opcoes_pagamento = ["Pix", "Boleto / Faturado", "Cartão", "Pagamento na Entrega"]
        condicao_padrao = str(cliente.get("condicao_pagamento", "")).strip()
        indice_padrao = 0
        for idx, op in enumerate(opcoes_pagamento):
            if condicao_padrao and condicao_padrao.lower() in op.lower():
                indice_padrao = idx
                break

        forma_pagamento = st.radio(
            "Selecione a forma de pagamento:",
            opcoes_pagamento,
            index=indice_padrao,
        )

        if forma_pagamento == "Pix":
            chave_pix = st.secrets.get("chave_pix_empresa", "Chave Pix não configurada")
            st.info(f"**Chave Pix:** `{chave_pix}`\n\nApós confirmar o pedido, envie o comprovante para agilizar a separação.")

        col_voltar, col_confirmar = st.columns(2)
        if col_voltar.button("⬅️ Alterar Itens", use_container_width=True):
            st.session_state.etapa_checkout = "catalogo"
            st.rerun()

        if col_confirmar.button("✅ Confirmar e Enviar Pedido", type="primary", use_container_width=True):
            try:
                pedido_criado = finalizar_pedido_cliente(
                    cliente=cliente,
                    itens_carrinho=carrinho,
                    forma_pagamento=forma_pagamento,
                    salvar_pedido_fn=registrar_pedido_portal,
                    salvar_itens_fn=registrar_itens_pedido_portal,
                )
                st.session_state.ultimo_pedido = pedido_criado
                st.session_state.carrinho = []
                for key in list(st.session_state.keys()):
                    if str(key).startswith("qtd_item_"):
                        del st.session_state[key]
                st.session_state.etapa_checkout = "concluido"
                st.rerun()
            except Exception as e:
                st.error(f"Erro ao registrar o pedido: {e}")

    elif st.session_state.etapa_checkout == "concluido":
        ped = st.session_state.ultimo_pedido or {}
        st.success(f"Pedido **{ped.get('id_pedido', '')}** enviado com sucesso!")
        st.write(f"**Data/Hora:** {ped.get('data_hora', '')}")
        st.write(f"**Forma de Pagamento:** {ped.get('forma_pagamento', '')}")
        st.write(f"**Valor Total:** {formatar_brl(float(ped.get('valor_total', 0.0)))}")
        st.info("Seu pedido foi registrado. Acompanhe o status na aba **Meus Dados e Pedidos**.")

        if st.button("🛍️ Fazer Novo Pedido", type="primary", use_container_width=True):
            st.session_state.etapa_checkout = "catalogo"
            st.session_state.ultimo_pedido = None
            st.rerun()


# ------------------------------------------
# ABA 2: DADOS CADASTRAIS E HISTÓRICO
# ------------------------------------------
with aba_dados:
    st.markdown("### 📋 Meus Dados Cadastrais")
    with st.container(border=True):
        st.write(f"**Nome / Razão Social:** {cliente.get('nome_razao_social', '-')}")
        st.write(f"**CPF / CNPJ:** {cliente.get('documento', '-')}")
        st.write(f"**Telefone / WhatsApp:** {cliente.get('telefone', '-')}")
        st.write(f"**E-mail:** {cliente.get('email', '-')}")
        st.write(f"**Endereço de Entrega:** {cliente.get('endereco_entrega', '-')}")

    st.divider()
    col_hist1, col_hist2 = st.columns([3, 1])
    col_hist1.markdown("### 📦 Meus Pedidos")
    if col_hist2.button("🔄 Atualizar", use_container_width=True):
        st.rerun()

    try:
        df_pedidos = df_pedidos_portal()
        df_itens = df_itens_pedido_portal()

        if df_pedidos.empty or "id_cliente" not in df_pedidos.columns:
            st.info("Você ainda não possui pedidos registrados.")
        else:
            meus_pedidos = df_pedidos[
                df_pedidos["id_cliente"].astype(str).str.strip() == str(cliente.get("id_cliente", "")).strip()
            ].copy()

            if meus_pedidos.empty:
                st.info("Você ainda não possui pedidos registrados.")
            else:
                meus_pedidos = meus_pedidos.iloc[::-1]
                for _, ped in meus_pedidos.iterrows():
                    id_ped = str(ped["id_pedido"])
                    status = str(ped.get("status_pedido", "Novo"))
                    total_fmt = formatar_brl(float(ped.get("valor_total", 0.0)))

                    with st.expander(f"{id_ped} — {ped.get('data_hora', '')} | {total_fmt} | Status: {status}"):
                        st.write(f"**Pagamento:** {ped.get('forma_pagamento', '')} ({ped.get('status_pagamento', 'Pendente')})")
                        st.write(f"**Endereço de Entrega:** {ped.get('endereco_entrega', '')}")

                        if not df_itens.empty and "id_pedido" in df_itens.columns:
                            itens_ped = df_itens[df_itens["id_pedido"].astype(str) == id_ped]
                            if not itens_ped.empty:
                                st.table(itens_ped[["nome_produto", "quantidade", "valor_unitario", "subtotal"]])
    except Exception as e:
        st.error(f"Erro ao carregar histórico de pedidos: {e}")
