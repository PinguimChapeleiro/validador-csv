"""Motor de validação CSV em fluxo contínuo (streaming) orientado a contratos."""

from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


class CSVStructureError(Exception):
    """Exceção para falhas estruturais críticas no arquivo CSV."""


@dataclass
class ValidationError:
    """Representa uma inconsistência encontrada durante a auditoria."""

    row: int
    column: str
    value: str
    rule: str
    message: str


@dataclass
class ValidationResult:
    """Consolida o resultado completo da validação de um arquivo CSV."""

    file_path: str
    schema_path: str
    total_rows: int = 0
    errors: list[ValidationError] = field(default_factory=list)

    def is_valid(self) -> bool:
        """Retorna True se nenhuma inconsistência foi detectada."""
        return len(self.errors) == 0


class CSVValidator:
    """Valida arquivos CSV linha a linha com base em um esquema JSON."""

    NULL_MARKERS: set[str] = {"null", "nan"}
    BOOLEAN_TRUE: set[str] = {"true", "1", "sim"}
    BOOLEAN_FALSE: set[str] = {"false", "0", "não", "nao"}

    def __init__(self, schema: dict[str, Any], schema_path: str = "") -> None:
        self.schema: dict[str, Any] = schema
        self.schema_path: str = schema_path
        self.unique_trackers: dict[str, dict[str, int]] = {}
        self._compiled_patterns: dict[str, re.Pattern[str]] = {
            col_name: re.compile(rules["pattern"])
            for col_name, rules in schema["columns"].items()
            if "pattern" in rules
        }

    def validate_file(self, csv_path: str) -> ValidationResult:
        """Audita o CSV em streaming, validando cabeçalho e registros."""
        path = Path(csv_path)
        if not path.exists():
            raise FileNotFoundError(f"Arquivo CSV não encontrado: '{csv_path}'.")
        if path.is_dir():
            raise IsADirectoryError(
                f"O caminho informado para o CSV é um diretório: '{csv_path}'."
            )

        # Reinicia rastreadores de unicidade a cada execução
        self.unique_trackers = {
            col_name: {}
            for col_name, rules in self.schema["columns"].items()
            if rules.get("unique", False)
        }

        result = ValidationResult(
            file_path=csv_path,
            schema_path=self.schema_path,
        )

        encoding: str = self.schema.get("encoding", "utf-8")
        delimiter: str = self.schema.get("delimiter", ",")

        with path.open("r", encoding=encoding, newline="") as file:
            reader = csv.reader(file, delimiter=delimiter)

            header = next(reader, None)
            if header is None or (len(header) == 1 and header[0].strip() == ""):
                raise CSVStructureError(
                    "O arquivo CSV está vazio (0 bytes ou sem cabeçalho)."
                )

            # Remove BOM UTF-8 se existir (comum em arquivos gerados pelo Excel)
            header[0] = header[0].lstrip("\ufeff")

            # RN04: Precedência de validação estrutural do cabeçalho
            header_errors = self._validate_header(header)
            if header_errors:
                result.errors.extend(header_errors)
                return result

            # Leitura em fluxo contínuo linha a linha (RNF03)
            for row_num, row in enumerate(reader, start=2):
                result.total_rows += 1
                row_errors = self._validate_row(row_num, row, header)
                if row_errors:
                    result.errors.extend(row_errors)

        # CT04: Arquivo contendo apenas cabeçalho (sem registros de dados)
        if result.total_rows == 0:
            result.errors.append(
                ValidationError(
                    row=1,
                    column="<ESTRUTURA>",
                    value="0 registros",
                    rule="empty_data",
                    message="O arquivo CSV possui apenas cabeçalho e nenhum registro de dados.",
                )
            )

        return result

    def _validate_header(self, header: list[str]) -> list[ValidationError]:
        """Verifica colunas obrigatórias ausentes, extras e duplicadas no cabeçalho."""
        errors: list[ValidationError] = []
        schema_columns: dict[str, Any] = self.schema["columns"]
        allow_extra: bool = self.schema.get("allow_extra_columns", False)

        # Verifica nomes duplicados no próprio cabeçalho
        seen_headers: set[str] = set()
        for col in header:
            if col in seen_headers:
                errors.append(
                    ValidationError(
                        row=1,
                        column=col,
                        value=col,
                        rule="duplicate_header",
                        message=f"Coluna duplicada encontrada no cabeçalho: '{col}'.",
                    )
                )
            seen_headers.add(col)

        # Verifica colunas obrigatórias ausentes
        for col_name, rules in schema_columns.items():
            if rules.get("required", False) and col_name not in seen_headers:
                errors.append(
                    ValidationError(
                        row=1,
                        column=col_name,
                        value="<AUSENTE>",
                        rule="missing_column",
                        message=f"Coluna obrigatória ausente no cabeçalho: '{col_name}'.",
                    )
                )

        # Verifica colunas extras não permitidas
        if not allow_extra:
            for col in header:
                if col not in schema_columns:
                    errors.append(
                        ValidationError(
                            row=1,
                            column=col,
                            value=col,
                            rule="extra_column",
                            message=f"Coluna extra não prevista no esquema: '{col}'.",
                        )
                    )

        return errors

    def _validate_row(
        self, row_num: int, row: list[str], header: list[str]
    ) -> list[ValidationError]:
        """Valida contagem de colunas e todas as regras de célula de uma linha."""
        errors: list[ValidationError] = []
        schema_columns: dict[str, Any] = self.schema["columns"]

        # Valida integridade da contagem de colunas na linha
        if len(row) != len(header):
            errors.append(
                ValidationError(
                    row=row_num,
                    column="<ESTRUTURA>",
                    value=f"{len(row)} colunas",
                    rule="column_count",
                    message=(
                        f"Esperadas {len(header)} colunas conforme cabeçalho, "
                        f"mas encontradas {len(row)}."
                    ),
                )
            )

        # RN02: Validação não-bloqueante das células alinhadas ao cabeçalho
        for col_name, raw_value in zip(header, row):
            if col_name not in schema_columns:
                continue

            col_rules = schema_columns[col_name]
            stripped = raw_value.strip()
            is_null_or_empty = stripped == "" or stripped.lower() in self.NULL_MARKERS

            # RN03: Tratamento estrito de nulos e vazios
            if is_null_or_empty:
                if col_rules.get("required", False):
                    errors.append(
                        ValidationError(
                            row=row_num,
                            column=col_name,
                            value=raw_value,
                            rule="required",
                            message="Campo obrigatório vazio ou com marcador nulo inválido.",
                        )
                    )
                continue

            # RF05: Validação de tipagem primitiva e datas
            if not self._check_type(stripped, col_rules):
                col_type = col_rules["type"]
                if col_type == "date":
                    date_fmt = col_rules.get("format", "%Y-%m-%d")
                    errors.append(
                        ValidationError(
                            row=row_num,
                            column=col_name,
                            value=raw_value,
                            rule="date_format",
                            message=f"Data inválida ou fora do formato esperado '{date_fmt}'.",
                        )
                    )
                else:
                    errors.append(
                        ValidationError(
                            row=row_num,
                            column=col_name,
                            value=raw_value,
                            rule="type",
                            message=f"Valor incompatível com o tipo esperado '{col_type}'.",
                        )
                    )
                continue

            parsed_value = self._parse_value(stripped, col_rules)

            # RF06: Validação de restrições adicionais (min/max, tamanho, enum, regex)
            constraint_failures = self._check_constraints(
                parsed_value, col_rules, col_name
            )
            for rule_name, message in constraint_failures:
                errors.append(
                    ValidationError(
                        row=row_num,
                        column=col_name,
                        value=raw_value,
                        rule=rule_name,
                        message=message,
                    )
                )

            # RF07: Verificação de unicidade ao longo do arquivo
            if col_rules.get("unique", False):
                tracker = self.unique_trackers[col_name]
                if stripped in tracker:
                    first_line = tracker[stripped]
                    errors.append(
                        ValidationError(
                            row=row_num,
                            column=col_name,
                            value=raw_value,
                            rule="unique",
                            message=(
                                "Valor duplicado detectado "
                                f"(primeira ocorrência na linha {first_line})."
                            ),
                        )
                    )
                else:
                    tracker[stripped] = row_num

        return errors

    def _check_type(self, value: str, col_rules: dict[str, Any]) -> bool:
        """Verifica se o texto da célula é compatível com o tipo definido no esquema."""
        col_type = col_rules["type"]

        if col_type == "string":
            return True

        if col_type == "integer":
            try:
                int(value)
                return True
            except ValueError:
                return False

        if col_type == "float":
            try:
                num = float(value)
                return math.isfinite(num)
            except ValueError:
                return False

        if col_type == "boolean":
            return value.lower() in (self.BOOLEAN_TRUE | self.BOOLEAN_FALSE)

        if col_type == "date":
            date_fmt = col_rules.get("format", "%Y-%m-%d")
            try:
                datetime.strptime(value, date_fmt)
                return True
            except ValueError:
                return False

        return False

    def _parse_value(self, value: str, col_rules: dict[str, Any]) -> Any:
        """Converte o texto já validado para o tipo Python correspondente."""
        col_type = col_rules["type"]
        if col_type == "integer":
            return int(value)
        if col_type == "float":
            return float(value)
        if col_type == "boolean":
            return value.lower() in self.BOOLEAN_TRUE
        return value

    def _check_constraints(
        self,
        value: Any,
        col_rules: dict[str, Any],
        col_name: str = "",
    ) -> list[tuple[str, str]]:
        """Aplica regras de domínio (min, max, minLength, maxLength, enum, pattern)."""
        violations: list[tuple[str, str]] = []
        col_type = col_rules["type"]

        if col_type in {"integer", "float"}:
            if "min" in col_rules and value < col_rules["min"]:
                violations.append(
                    (
                        "min",
                        f"Valor numérico inferior ao mínimo permitido ({col_rules['min']}).",
                    )
                )
            if "max" in col_rules and value > col_rules["max"]:
                violations.append(
                    (
                        "max",
                        f"Valor numérico superior ao máximo permitido ({col_rules['max']}).",
                    )
                )

        if col_type == "string":
            text_len = len(value)
            if "minLength" in col_rules and text_len < col_rules["minLength"]:
                violations.append(
                    (
                        "minLength",
                        f"Tamanho do texto ({text_len}) inferior ao mínimo permitido "
                        f"({col_rules['minLength']}).",
                    )
                )
            if "maxLength" in col_rules and text_len > col_rules["maxLength"]:
                violations.append(
                    (
                        "maxLength",
                        f"Tamanho do texto ({text_len}) superior ao máximo permitido "
                        f"({col_rules['maxLength']}).",
                    )
                )
            if "pattern" in col_rules:
                regex = self._compiled_patterns.get(col_name) or re.compile(
                    col_rules["pattern"]
                )
                if not regex.search(value):
                    violations.append(
                        (
                            "pattern",
                            "Valor não corresponde à expressão regular "
                            f"'{col_rules['pattern']}'.",
                        )
                    )

        if "enum" in col_rules and value not in col_rules["enum"]:
            violations.append(
                (
                    "enum",
                    f"Valor fora da lista permitida: {col_rules['enum']}.",
                )
            )

        return violations
