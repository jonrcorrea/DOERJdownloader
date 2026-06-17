# Web App — Baixador DOERJ / IOERJ

Este projeto é uma versão web app do Baixador DOERJ/IOERJ.

Ele permite baixar os cadernos de uma edição do Diário Oficial do Estado do Rio de Janeiro e gerar um PDF consolidado.

## Arquivos

```text
doerj_webapp/
├── app.py
├── doerj_core.py
├── requirements.txt
└── README.md
```

## Como rodar localmente

No PowerShell, dentro da pasta do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

O navegador deve abrir em:

```text
http://localhost:8501
```

## Funcionalidades

- Baixar a última edição disponível.
- Baixar uma data específica.
- Baixar PDF consolidado.
- Baixar ZIP com todos os cadernos.
- Baixar cadernos individualmente.
- Visualizar detalhes técnicos em lista suspensa.

## Autor

Desenvolvido por **Jonathas Ribeiro Corrêa**  
Contato: **jon.rcorrea@gmail.com**
