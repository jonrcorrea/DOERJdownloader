# -*- coding: utf-8 -*-
"""
app.py

Web app Streamlit para baixar edições do DOERJ/IOERJ.

Como rodar localmente:

    streamlit run app.py
"""

from __future__ import annotations

from datetime import date

import streamlit as st

from doerj_core import baixar_edicao_web


APP_AUTOR = "Jonathas Ribeiro Corrêa"
APP_CONTATO = "jon.rcorrea@gmail.com"


st.set_page_config(
    page_title="Baixar DOERJ / IOERJ",
    page_icon="📄",
    layout="centered",
)


st.title("Baixador DOERJ / IOERJ")
st.caption("Baixe todos os cadernos da edição e gere um PDF consolidado.")

with st.container(border=True):
    st.markdown(f"**Desenvolvido por:** {APP_AUTOR}")
    st.markdown(f"**Contato:** {APP_CONTATO}")


st.divider()

st.subheader("Escolha a edição")

modo = st.radio(
    "Tipo de edição",
    options=["Última edição disponível", "Data específica"],
    horizontal=True,
)

data_yyyymmdd = None

if modo == "Data específica":
    data_escolhida = st.date_input(
        "Data da edição",
        value=date.today(),
        format="DD/MM/YYYY",
    )
    data_yyyymmdd = data_escolhida.strftime("%Y%m%d")


st.subheader("Download")

baixar = st.button(
    "Baixar DOERJ",
    type="primary",
    use_container_width=True,
)

if baixar:
    logs_box = st.empty()
    status_box = st.empty()
    progress = st.progress(0, text="Iniciando...")

    logs: list[str] = []

    def log_func(mensagem: str):
        logs.append(mensagem)
        texto = mensagem.strip()

        if texto.startswith("[i] Obtendo página"):
            progress.progress(10, text="Consultando a página da edição...")
        elif "caderno(s) encontrado" in texto:
            progress.progress(25, text=texto.replace("[i] ", ""))
        elif texto.startswith("[i] Baixando"):
            progress.progress(45, text=texto.replace("[i] ", ""))
        elif texto.startswith("[i] Juntando"):
            progress.progress(80, text="Consolidando PDFs...")
        elif texto.startswith("[✓]"):
            progress.progress(100, text="Concluído.")
        elif texto.startswith("[ERRO]") or texto.startswith("[!]"):
            status_box.warning(texto)

        with logs_box.expander("Detalhes técnicos", expanded=False):
            st.code("\n".join(logs), language="text")

    with st.spinner("Processando edição do DOERJ..."):
        resultado = baixar_edicao_web(
            data_yyyymmdd=data_yyyymmdd,
            log_func=log_func,
        )

    if resultado.sucesso:
        progress.progress(100, text="Download concluído com sucesso.")
        st.success("Edição baixada e consolidada com sucesso.")

        nome_data = resultado.data_pasta

        if resultado.pdf_consolidado:
            st.download_button(
                label="Baixar PDF completo consolidado",
                data=resultado.pdf_consolidado,
                file_name=f"DOERJ_{nome_data}_EDICAO_COMPLETA.pdf",
                mime="application/pdf",
                use_container_width=True,
            )

        if resultado.zip_completo:
            st.download_button(
                label="Baixar ZIP com todos os cadernos",
                data=resultado.zip_completo,
                file_name=f"DOERJ_{nome_data}.zip",
                mime="application/zip",
                use_container_width=True,
            )

        st.subheader("Cadernos encontrados")
        for caderno in resultado.cadernos:
            if caderno.nome_arquivo and caderno.conteudo_pdf:
                st.download_button(
                    label=f"Baixar {caderno.nome}",
                    data=caderno.conteudo_pdf,
                    file_name=caderno.nome_arquivo,
                    mime="application/pdf",
                    use_container_width=True,
                )

    else:
        progress.progress(100, text="Finalizado com erro.")
        st.error("Não foi possível concluir o download.")
        st.info(resultado.erro or "Erro não especificado.")

        with st.expander("Detalhes técnicos", expanded=True):
            st.code("\n".join(resultado.logs), language="text")


st.divider()

st.caption(
    "Uso interno/administrativo. A ferramenta automatiza o acesso público ao portal da IOERJ."
)
