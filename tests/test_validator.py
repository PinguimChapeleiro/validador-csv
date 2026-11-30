"""Suíte de testes automatizados cobrindo os casos formais CT01 a CT06."""

from __future__ import annotations

import json
import tracemalloc
from pathlib import Path

import pytest

from src.main import CLIController
from src.validator import CSVValidator


@pytest.fixture
def schema_padrao(tmp_path: Path) -> Path:
    """Cria um arquivo schema.json completo para os testes."""
    schema = {
        "delimiter": ",",
        "encoding": "utf-8",
        "allow_extra_columns": False,
        "columns": {
            "id": {"type": "integer", "required": True, "unique": True, "min": 1},
            "idade": {"type": "integer", "required": True, "min": 18, "max": 120},
            "email": {
                "type": "string",
                "required": True,
                "pattern": r"^[\w\.-]+@[\w\.-]+\.\w+$",
            },
            "cpf": {
                "type": "string",
                "required": True,
                "pattern": r"^\d{3}\.\d{3}\.\d{3}-\d{2}$",
            },
            "status": {
                "type": "string",
                "required": True,
                "enum": ["ATIVO", "INATIVO"],
            },
            "data_cadastro": {
                "type": "date",
                "required": True,
                "format": "%Y-%m-%d",
            },
            "ativo": {"type": "boolean", "required": False},
        },
    }
    schema_file = tmp_path / "schema.json"
    schema_file.write_text(json.dumps(schema, indent=2), encoding="utf-8")
    return schema_file


def test_ct01_entrada_valida(
    tmp_path: Path, schema_padrao: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CT01: CSV 100% válido (50 linhas) -> 0 erros, APROVADO e exit code 0."""
    csv_file = tmp_path / "dados_validos.csv"
    linhas = ["id,idade,email,cpf,status,data_cadastro,ativo"]
    for i in range(1, 51):
        linhas.append(
            f"{i},{20 + (i % 40)},user{i}@empresa.com,"
            f"{i:03d}.456.789-00,ATIVO,2026-10-15,sim"
        )
    csv_file.write_text("\n".join(linhas) + "\n", encoding="utf-8")

    exit_code = CLIController().run([str(csv_file), str(schema_padrao)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Linhas lidas  : 50" in captured.out
    assert "Total de erros: 0" in captured.out
    assert "[APROVADO]" in captured.out


def test_ct02_tipagem_e_obrigatoriedade(
    tmp_path: Path, schema_padrao: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CT02: idade='abc' na linha 4 e email vazio na linha 7 -> exit code 1."""
    csv_file = tmp_path / "dados_ct02.csv"
    linhas = [
        "id,idade,email,cpf,status,data_cadastro,ativo",
        "1,25,a@ex.com,111.111.111-11,ATIVO,2026-10-01,true",
        "2,30,b@ex.com,222.222.222-22,ATIVO,2026-10-02,false",
        "3,abc,c@ex.com,333.333.333-33,ATIVO,2026-10-03,1",      # Linha 4
        "4,28,d@ex.com,444.444.444-44,INATIVO,2026-10-04,0",
        "5,40,e@ex.com,555.555.555-55,ATIVO,2026-10-05,sim",
        "6,35,,666.666.666-66,ATIVO,2026-10-06,não",              # Linha 7
    ]
    csv_file.write_text("\n".join(linhas) + "\n", encoding="utf-8")

    exit_code = CLIController().run([str(csv_file), str(schema_padrao)])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "[Linha 4 | Coluna: idade]" in captured.out
    assert "[Linha 7 | Coluna: email]" in captured.out
    assert "Total de erros: 2" in captured.out


def test_ct03_regex_enum_unicidade_e_exportacao(
    tmp_path: Path, schema_padrao: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CT03: CPF fora do regex, status fora do enum e ID duplicado na linha 12."""
    csv_file = tmp_path / "dados_ct03.csv"
    out_file = tmp_path / "relatorio_ct03.txt"

    linhas = ["id,idade,email,cpf,status,data_cadastro,ativo"]
    for i in range(1, 11):
        linhas.append(
            f"{i},25,u{i}@ex.com,{i:03d}.111.222-33,ATIVO,2026-10-01,true"
        )
    # Linha 12 (11º registro): ID duplicado (1), CPF inválido, status inválido
    linhas.append("1,25,u11@ex.com,12345678900,BLOQUEADO,2026-10-01,true")
    csv_file.write_text("\n".join(linhas) + "\n", encoding="utf-8")

    exit_code = CLIController().run(
        [str(csv_file), str(schema_padrao), "--output", str(out_file)]
    )
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "[Linha 12 | Coluna: id]" in captured.out
    assert "[Linha 12 | Coluna: cpf]" in captured.out
    assert "[Linha 12 | Coluna: status]" in captured.out
    assert out_file.exists()
    assert "Total de erros: 3" in out_file.read_text(encoding="utf-8")


def test_ct04_arquivo_vazio_e_so_cabecalho(
    tmp_path: Path, schema_padrao: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CT04: Arquivo 0 bytes e arquivo só com cabeçalho -> erro amigável e exit code 1."""
    # Subcaso A: 0 bytes
    vazio = tmp_path / "vazio.csv"
    vazio.write_text("", encoding="utf-8")

    exit_vazio = CLIController().run([str(vazio), str(schema_padrao)])
    cap_vazio = capsys.readouterr()
    assert exit_vazio == 1
    assert "[ERRO]" in cap_vazio.err

    # Subcaso B: Apenas cabeçalho
    so_header = tmp_path / "so_cabecalho.csv"
    so_header.write_text(
        "id,idade,email,cpf,status,data_cadastro,ativo\n", encoding="utf-8"
    )

    exit_header = CLIController().run([str(so_header), str(schema_padrao)])
    cap_header = capsys.readouterr()
    assert exit_header == 1
    assert "empty_data" in cap_header.out


def test_ct05_linha_quebrada_e_alto_volume(tmp_path: Path) -> None:
    """CT05: Linha com vírgula extra e dataset de 100.000 linhas em streaming."""
    schema_stream = {
        "delimiter": ",",
        "encoding": "utf-8",
        "allow_extra_columns": False,
        "columns": {
            "codigo": {"type": "integer", "required": True, "min": 1},
            "descricao": {"type": "string", "required": True},
        },
    }

    csv_grande = tmp_path / "cem_mil.csv"
    with csv_grande.open("w", encoding="utf-8", newline="") as f:
        f.write("codigo,descricao\n")
        for i in range(1, 100_000):
            f.write(f"{i},Item numero {i}\n")
        # Linha 100.001 quebrada com vírgula extra sem aspas
        f.write("100000,Item, quebrado\n")

    validator = CSVValidator(schema=schema_stream, schema_path="memoria")

    tracemalloc.start()
    result = validator.validate_file(str(csv_grande))
    _, pico_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert result.total_rows == 100_000
    assert len(result.errors) == 1
    assert result.errors[0].row == 100_001
    assert result.errors[0].rule == "column_count"
    # Consumo de pico muito baixo (garantindo que não carregou tudo em RAM)
    assert pico_bytes < 10 * 1024 * 1024  # < 10 MB


def test_ct06_arquivo_inexistente_e_json_corrompido(
    tmp_path: Path, schema_padrao: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CT06: CSV inexistente e JSON com erro de sintaxe -> mensagem clara e exit code 1."""
    # CSV inexistente
    exit_no_csv = CLIController().run(
        [str(tmp_path / "nao_existe.csv"), str(schema_padrao)]
    )
    cap_no_csv = capsys.readouterr()
    assert exit_no_csv == 1
    assert "[ERRO]" in cap_no_csv.err

    # JSON malformado
    bad_json = tmp_path / "corrompido.json"
    bad_json.write_text('{"columns": { "id": }', encoding="utf-8")
    csv_ok = tmp_path / "ok.csv"
    csv_ok.write_text("id\n1\n", encoding="utf-8")

    exit_bad_json = CLIController().run([str(csv_ok), str(bad_json)])
    cap_bad_json = capsys.readouterr()
    assert exit_bad_json == 1
    assert "Sintaxe JSON inválida" in cap_bad_json.err
