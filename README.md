# Validador de Esquema e Qualidade de Dados CSV (CLI)

Ferramenta de linha de comando (CLI) desenvolvida em Python 3.10+ para auditar arquivos CSV contra contratos declarativos em JSON (`schema.json`), com leitura em fluxo contínuo (*streaming*), validação não-bloqueante e códigos de saída padronizados para esteiras de CI/CD.

## Funcionalidades
- Validação de cabeçalho (colunas obrigatórias, extras e duplicadas) e contagem de colunas por linha.
- Obrigatoriedade estrita (`required`), rejeitando células vazias, espaços em branco e marcadores como `NULL` e `NaN`.
- Tipagem primitiva (`string`, `integer`, `float`, `boolean` com `true/false`, `0/1`, `sim/não`) e datas reais (`date` com `format`).
- Restrições de domínio: `min`, `max`, `minLength`, `maxLength`, listas fechadas (`enum`), expressões regulares (`pattern`) e unicidade (`unique`).
- Relatório detalhado no terminal com opção de exportação em `.txt` (`--output`).
- Códigos de saída padronizados: `0` (aprovado) e `1` (inconsistências ou falha crítica).

## Requisitos e Instalação
- Python 3.10 ou superior
- Biblioteca jsonchema (pip install jsonschema)

```bash
git clone https://github.com/PinguimChapeleiro/validador-csv/
cd validador-csv
python -m venv .venv
source .venv/bin/activate  # No Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
