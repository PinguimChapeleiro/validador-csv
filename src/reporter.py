"""Módulo de formatação, exibição e exportação do relatório de auditoria."""

from __future__ import annotations

from pathlib import Path

try:
    from src.validator import ValidationResult
except ImportError:
    from validator import ValidationResult


class ReportGenerator:
    """Consolida e formata o resultado da validação para terminal e arquivo .txt."""

    SEPARATOR = "=" * 70
    SUBSEPARATOR = "-" * 70

    def format_report(self, result: ValidationResult) -> str:
        """Gera a string completa do relatório de validação."""
        if result.is_valid():
            status_text = "[APROVADO] - Arquivo em conformidade com o contrato."
        else:
            status_text = "[REPROVADO] - Inconsistências detectadas."

        lines: list[str] = [
            self.SEPARATOR,
            "RELATÓRIO DE VALIDAÇÃO DE QUALIDADE DE DADOS (v1.0)",
            self.SEPARATOR,
            f"Arquivo CSV   : {result.file_path}",
            f"Esquema JSON  : {result.schema_path}",
            f"Linhas lidas  : {result.total_rows}",
            f"Total de erros: {len(result.errors)}",
            f"Status Final  : {status_text}",
            self.SEPARATOR,
        ]

        if result.errors:
            lines.append("")
            lines.append("DETALHAMENTO DAS INCONSISTÊNCIAS:")
            lines.append(self.SUBSEPARATOR)
            for idx, err in enumerate(result.errors):
                lines.append(f"[Linha {err.row} | Coluna: {err.column}]")
                lines.append(f"  Valor encontrado : '{err.value}'")
                lines.append(f"  Regra violada    : {err.rule}")
                lines.append(f"  Motivo           : {err.message}")
                if idx < len(result.errors) - 1:
                    lines.append("")
            lines.append(self.SUBSEPARATOR)

        return "\n".join(lines)

    def print_report(self, result: ValidationResult) -> None:
        """Imprime o relatório formatado na saída padrão (stdout)."""
        print(self.format_report(result))

    def export_txt(self, result: ValidationResult, output_path: str) -> None:
        """Exporta o relatório formatado para um arquivo de texto (.txt)."""
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        content = self.format_report(result)
        destination.write_text(content + "\n", encoding="utf-8")
