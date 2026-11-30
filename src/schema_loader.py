"""Módulo responsável pelo carregamento e validação estrutural do contrato JSON."""

from __future__ import annotations

import codecs
import json
import re
from pathlib import Path
from typing import Any

from jsonschema import Draft7Validator


class SchemaError(Exception):
    """Exceção lançada quando o arquivo de esquema JSON é inválido."""


META_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["columns"],
    "additionalProperties": False,
    "properties": {
        "delimiter": {"type": "string", "minLength": 1, "maxLength": 1},
        "encoding": {"type": "string", "minLength": 1},
        "allow_extra_columns": {"type": "boolean"},
        "columns": {
            "type": "object",
            "minProperties": 1,
            "additionalProperties": {
                "type": "object",
                "required": ["type"],
                "additionalProperties": False,
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": ["string", "integer", "float", "boolean", "date"],
                    },
                    "required": {"type": "boolean"},
                    "unique": {"type": "boolean"},
                    "min": {"type": "number"},
                    "max": {"type": "number"},
                    "minLength": {"type": "integer", "minimum": 0},
                    "maxLength": {"type": "integer", "minimum": 0},
                    "enum": {"type": "array", "minItems": 1},
                    "pattern": {"type": "string", "minLength": 1},
                    "format": {"type": "string", "minLength": 1},
                },
            },
        },
    },
}


class SchemaLoader:
    """Carrega e valida o arquivo schema.json conforme o contrato de entrada."""

    def load(self, path: str) -> dict[str, Any]:
        """Lê o arquivo JSON em disco, valida sua estrutura e aplica padrões."""
        schema_path = Path(path)
        if not schema_path.exists():
            raise FileNotFoundError(f"Arquivo de esquema não encontrado: '{path}'.")
        if schema_path.is_dir():
            raise IsADirectoryError(
                f"O caminho informado para o esquema é um diretório: '{path}'."
            )

        try:
            with schema_path.open("r", encoding="utf-8") as file:
                schema = json.load(file)
        except json.JSONDecodeError as exc:
            raise SchemaError(
                f"Sintaxe JSON inválida em '{path}' "
                f"(linha {exc.lineno}, coluna {exc.colno}): {exc.msg}."
            ) from exc
        except UnicodeDecodeError as exc:
            raise SchemaError(
                f"Erro de codificação ao ler o esquema '{path}'. "
                "O arquivo de esquema deve estar em UTF-8."
            ) from exc

        self.validate_schema_structure(schema)

        # Valores padrão para metadados globais opcionais
        schema.setdefault("delimiter", ",")
        schema.setdefault("encoding", "utf-8")
        schema.setdefault("allow_extra_columns", False)
        return schema

    def validate_schema_structure(self, schema: dict[str, Any]) -> None:
        """Valida a estrutura do dicionário de esquema contra o meta-esquema."""
        if not isinstance(schema, dict):
            raise SchemaError("O esquema JSON deve ser um objeto na raiz.")

        validator = Draft7Validator(META_SCHEMA)
        errors = sorted(validator.iter_errors(schema), key=lambda e: list(e.path))
        if errors:
            first_error = errors[0]
            location = ".".join(str(p) for p in first_error.path) or "raiz"
            raise SchemaError(
                f"Estrutura do esquema inválida em '{location}': {first_error.message}"
            )

        # Valida encoding informado
        encoding = schema.get("encoding", "utf-8")
        try:
            codecs.lookup(encoding)
        except LookupError as exc:
            raise SchemaError(
                f"Codificação '{encoding}' não suportada pelo Python."
            ) from exc

        # Valida consistência semântica das regras de cada coluna
        for col_name, rules in schema["columns"].items():
            if "min" in rules and "max" in rules and rules["min"] > rules["max"]:
                raise SchemaError(
                    f"Coluna '{col_name}': 'min' ({rules['min']}) não pode ser "
                    f"maior que 'max' ({rules['max']})."
                )
            if (
                "minLength" in rules
                and "maxLength" in rules
                and rules["minLength"] > rules["maxLength"]
            ):
                raise SchemaError(
                    f"Coluna '{col_name}': 'minLength' ({rules['minLength']}) não "
                    f"pode ser maior que 'maxLength' ({rules['maxLength']})."
                )
            if "pattern" in rules:
                try:
                    re.compile(rules["pattern"])
                except re.error as exc:
                    raise SchemaError(
                        f"Coluna '{col_name}': expressão regular inválida "
                        f"'{rules['pattern']}': {exc}."
                    ) from exc
