# -*- coding: utf-8 -*-
"""
doerj_core.py

Núcleo do Baixador DOERJ/IOERJ para uso em web app.

Este módulo:
- acessa o site da IOERJ;
- identifica dinamicamente os cadernos de uma edição;
- baixa os PDFs;
- gera um PDF consolidado;
- gera um ZIP com os PDFs individuais e o consolidado.

Dependências:
    pip install requests beautifulsoup4 pymupdf
"""

from __future__ import annotations

import base64
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from datetime import datetime
from typing import Callable
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf


BASE_URL = "http://www.ioerj.com.br/portal/modules/conteudoonline/"
URL_ULTIMA = urljoin(BASE_URL, "do_ultima_edicao.php")
URL_SELECIONA = urljoin(BASE_URL, "do_seleciona_edicao.php")
URL_MOSTRA = urljoin(BASE_URL, "mostra_edicao.php")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


@dataclass
class Caderno:
    nome: str
    url: str
    pdf_id: str | None = None
    nome_arquivo: str | None = None
    conteudo_pdf: bytes | None = None


@dataclass
class ResultadoDOERJ:
    sucesso: bool
    data_pasta: str
    cadernos: list[Caderno]
    pdf_consolidado: bytes | None
    zip_completo: bytes | None
    logs: list[str]
    erro: str | None = None


def logar(logs: list[str], mensagem: str, log_func: Callable[[str], None] | None = None) -> None:
    logs.append(mensagem)
    if log_func:
        log_func(mensagem)


def forcar_http(url: str) -> str:
    return url.replace("https://www.ioerj.com.br", "http://www.ioerj.com.br")


def slugify(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^a-zA-Z0-9]+", "_", texto)
    texto = re.sub(r"_+", "_", texto).strip("_")
    return texto[:90] or "caderno"


def codificar_data(data_yyyymmdd: str) -> str:
    return base64.b64encode(data_yyyymmdd.encode("utf-8")).decode("utf-8")


def validar_data_yyyymmdd(data_yyyymmdd: str) -> str:
    datetime.strptime(data_yyyymmdd, "%Y%m%d")
    return data_yyyymmdd


def request_get(url: str, timeout: int = 45) -> requests.Response:
    url = forcar_http(url)
    response = requests.get(url, headers=HEADERS, timeout=timeout)
    response.raise_for_status()
    return response


def obter_url_edicao(data_yyyymmdd: str | None = None) -> str:
    """
    Retorna a URL da página da edição.

    Se data_yyyymmdd for informada, abre a edição daquela data.
    Se não for informada, abre a última edição disponível.
    """
    if data_yyyymmdd:
        data_b64 = codificar_data(data_yyyymmdd)
        return f"{URL_SELECIONA}?data={data_b64}"

    response = request_get(URL_ULTIMA)
    soup = BeautifulSoup(response.text, "html.parser")
    links = soup.find_all("a", href=True)

    for link in links:
        href = link["href"]
        if "do_seleciona_edicao.php" in href or "data=" in href:
            return forcar_http(urljoin(BASE_URL, href))

    if links:
        return forcar_http(urljoin(BASE_URL, links[0]["href"]))

    raise RuntimeError("Não encontrei o link da última edição na página inicial.")


def coletar_cadernos(url_edicao: str) -> list[Caderno]:
    """Coleta dinamicamente todos os cadernos disponíveis na edição."""
    response = request_get(url_edicao)
    soup = BeautifulSoup(response.text, "html.parser")

    encontrados: list[Caderno] = []

    for a in soup.find_all("a", href=True):
        href = a["href"]
        texto = a.get_text(" ", strip=True)

        if "mostra_edicao.php" not in href:
            continue
        if "session=" not in href:
            continue
        if not texto:
            texto = "Caderno"

        url_caderno = forcar_http(urljoin(BASE_URL, href))
        encontrados.append(Caderno(nome=texto, url=url_caderno))

    vistos = set()
    cadernos: list[Caderno] = []

    for item in encontrados:
        if item.url in vistos:
            continue
        vistos.add(item.url)
        cadernos.append(item)

    return cadernos


def inserir_p_no_pdf_id(pdf_id: str) -> str:
    """
    Ajusta a chave interna da IOERJ para baixar o PDF completo.

    Exemplo UUID:
        C88CBE18-A446-4060-9882-DF929C0468EA
        C88CBE18-A44P6-4060-9882-DF929C0468EA
    """
    pdf_id = pdf_id.strip().strip('"').strip("'")

    if not pdf_id:
        return pdf_id

    if "-" in pdf_id:
        partes = pdf_id.split("-")
        if len(partes) >= 2 and len(partes[1]) >= 4:
            segunda = partes[1]
            if segunda[3].upper() == "P":
                return pdf_id
            partes[1] = segunda[:3] + "P" + segunda[3:]
            return "-".join(partes)

    if len(pdf_id) > 12:
        if pdf_id[12].upper() == "P":
            return pdf_id
        return pdf_id[:12] + "P" + pdf_id[12:]

    return pdf_id


def extrair_pdf_id(html: str) -> str | None:
    """Extrai a chave do PDF a partir do HTML da página do caderno."""
    soup = BeautifulSoup(html, "html.parser")

    scripts = "\n".join(
        script.get_text("\n", strip=True)
        for script in soup.find_all("script")
    )

    padroes_prioritarios = [
        r"var\s+pd\s*=\s*['\"]([^'\"]+)['\"]",
        r"\bpd\s*=\s*['\"]([^'\"]+)['\"]",
    ]

    for padrao in padroes_prioritarios:
        match = re.search(padrao, scripts, flags=re.IGNORECASE)
        if match:
            candidato = match.group(1).strip()
            if candidato:
                return inserir_p_no_pdf_id(candidato)

    container = soup.find(id="scaleSelectContainer")
    if container:
        script = container.find("script")
        if script:
            texto_script = script.get_text("\n", strip=True)
            match = re.search(r"['\"]([^'\"]+)['\"]", texto_script)
            if match:
                candidato = match.group(1).strip()
                if candidato:
                    return inserir_p_no_pdf_id(candidato)

    match = re.search(
        r"['\"]([A-Fa-f0-9]{8}-[A-Fa-f0-9]{4}-[A-Fa-f0-9]{4}-[A-Fa-f0-9]{4}-[A-Fa-f0-9]{12})['\"]",
        scripts,
    )
    if match:
        return inserir_p_no_pdf_id(match.group(1))

    match = re.search(
        r"['\"]([A-Fa-f0-9]{8}-[A-Fa-f0-9]{4}-[A-Fa-f0-9]{4}-[A-Fa-f0-9]{4}-[A-Fa-f0-9]{12})['\"]",
        html,
    )
    if match:
        return inserir_p_no_pdf_id(match.group(1))

    return None


def baixar_pdf_por_id(pdf_id: str) -> bytes:
    """Baixa o PDF diretamente pela URL mostra_edicao.php?k=<pdf_id>."""
    url_pdf = f"{URL_MOSTRA}?k={pdf_id}"

    headers_pdf = dict(HEADERS)
    headers_pdf["Referer"] = BASE_URL
    headers_pdf["Accept"] = "application/pdf,*/*"

    response = requests.get(
        forcar_http(url_pdf),
        headers=headers_pdf,
        timeout=90,
    )

    response.raise_for_status()
    conteudo = response.content

    if not conteudo or conteudo[:4] != b"%PDF":
        raise RuntimeError(
            "A resposta não parece ser um PDF. "
            f"Início da resposta: {conteudo[:80]!r}"
        )

    return conteudo


def baixar_caderno(caderno: Caderno, indice: int, logs: list[str], log_func=None) -> Caderno:
    logar(logs, f"[i] Baixando {indice:02d} - {caderno.nome}", log_func)

    response = request_get(caderno.url)
    pdf_id = extrair_pdf_id(response.text)

    if not pdf_id:
        raise RuntimeError(f"Não consegui extrair o ID do PDF para: {caderno.nome}")

    caderno.pdf_id = pdf_id
    caderno.nome_arquivo = f"{indice:02d}_{slugify(caderno.nome)}.pdf"

    logar(logs, f"[i] PDF ID: {pdf_id}", log_func)

    conteudo = baixar_pdf_por_id(pdf_id)
    caderno.conteudo_pdf = conteudo

    logar(logs, f"[OK] {caderno.nome_arquivo} ({len(conteudo) // 1024} KB)", log_func)

    return caderno


def consolidar_pdfs(cadernos: list[Caderno], logs: list[str], log_func=None) -> bytes:
    """Consolida os PDFs baixados usando PyMuPDF."""
    pdf_final = pymupdf.open()
    total_paginas = 0
    arquivos_incluidos = 0

    try:
        for caderno in cadernos:
            if not caderno.conteudo_pdf:
                continue

            nome = caderno.nome_arquivo or caderno.nome
            logar(logs, f"[i] Incluindo no consolidado: {nome}", log_func)

            try:
                doc = pymupdf.open(stream=caderno.conteudo_pdf, filetype="pdf")
            except Exception as e:
                logar(logs, f"[!] Não consegui abrir com PyMuPDF: {nome}", log_func)
                logar(logs, f"    Motivo: {e}", log_func)
                continue

            qtd_paginas = doc.page_count
            if qtd_paginas == 0:
                logar(logs, f"[!] PDF sem páginas: {nome}", log_func)
                doc.close()
                continue

            pdf_final.insert_pdf(doc)
            doc.close()

            total_paginas += qtd_paginas
            arquivos_incluidos += 1

            logar(logs, f"    OK - {qtd_paginas} página(s)", log_func)

        if total_paginas == 0:
            raise RuntimeError("Nenhuma página foi adicionada ao PDF consolidado.")

        pdf_bytes = pdf_final.tobytes(
            garbage=4,
            deflate=True,
            clean=True,
        )
        pdf_final.close()

        logar(
            logs,
            f"[OK] Consolidado criado com {arquivos_incluidos} arquivo(s) e {total_paginas} página(s).",
            log_func,
        )

        return pdf_bytes

    except Exception:
        try:
            pdf_final.close()
        except Exception:
            pass
        raise


def gerar_zip(cadernos: list[Caderno], pdf_consolidado: bytes | None) -> bytes:
    """Gera um ZIP em memória com todos os cadernos e o PDF consolidado."""
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for caderno in cadernos:
            if caderno.conteudo_pdf and caderno.nome_arquivo:
                zf.writestr(caderno.nome_arquivo, caderno.conteudo_pdf)

        if pdf_consolidado:
            zf.writestr("DOERJ_EDICAO_COMPLETA.pdf", pdf_consolidado)

    buffer.seek(0)
    return buffer.read()


def baixar_edicao_web(
    data_yyyymmdd: str | None = None,
    log_func: Callable[[str], None] | None = None,
) -> ResultadoDOERJ:
    """
    Fluxo principal para web app.

    Retorna:
    - cadernos baixados;
    - PDF consolidado em bytes;
    - ZIP completo em bytes;
    - logs.
    """
    logs: list[str] = []

    if data_yyyymmdd:
        validar_data_yyyymmdd(data_yyyymmdd)
        data_pasta = datetime.strptime(data_yyyymmdd, "%Y%m%d").strftime("%Y-%m-%d")
    else:
        data_pasta = datetime.now().strftime("%Y-%m-%d")

    try:
        logar(logs, "================================================", log_func)
        logar(logs, "  BAIXADOR DO DIÁRIO OFICIAL DO RJ - IOERJ", log_func)
        logar(logs, "================================================", log_func)
        logar(logs, "", log_func)

        logar(logs, "[i] Obtendo página da edição...", log_func)
        url_edicao = obter_url_edicao(data_yyyymmdd)

        logar(logs, "[i] Página da edição:", log_func)
        logar(logs, f"    {url_edicao}", log_func)
        logar(logs, "", log_func)

        cadernos = coletar_cadernos(url_edicao)

        if not cadernos:
            raise RuntimeError("Nenhum caderno encontrado.")

        logar(logs, f"[i] {len(cadernos)} caderno(s) encontrado(s).", log_func)
        logar(logs, "", log_func)

        baixados: list[Caderno] = []

        for indice, caderno in enumerate(cadernos, start=1):
            try:
                baixado = baixar_caderno(caderno, indice, logs, log_func=log_func)
                baixados.append(baixado)
            except Exception as e:
                logar(logs, f"[!] Falha ao baixar {indice:02d} - {caderno.nome}", log_func)
                logar(logs, f"    Motivo: {e}", log_func)

            logar(logs, "", log_func)

        if not baixados:
            raise RuntimeError("Nenhum PDF foi baixado.")

        logar(logs, "[i] Juntando PDFs...", log_func)
        pdf_consolidado = consolidar_pdfs(baixados, logs, log_func=log_func)
        zip_completo = gerar_zip(baixados, pdf_consolidado)

        logar(logs, "", log_func)
        logar(logs, "[✓] CONCLUÍDO.", log_func)

        return ResultadoDOERJ(
            sucesso=True,
            data_pasta=data_pasta,
            cadernos=baixados,
            pdf_consolidado=pdf_consolidado,
            zip_completo=zip_completo,
            logs=logs,
            erro=None,
        )

    except Exception as e:
        logar(logs, f"[ERRO] {e}", log_func)

        return ResultadoDOERJ(
            sucesso=False,
            data_pasta=data_pasta,
            cadernos=[],
            pdf_consolidado=None,
            zip_completo=None,
            logs=logs,
            erro=str(e),
        )
