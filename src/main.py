"""Ponto de entrada CLI do Validador de Esquema e Qualidade de Dados CSV."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

try:
    from src.reporter import ReportGenerator
    from src.schema_loader import SchemaError, SchemaLoader
    from src.validator import CSVStructureError, CSVValidator
except ImportError:
    from reporter import ReportGenerator
    from schema_loader import SchemaError, SchemaLoader
    from validator import CSVStructureError, CSVValidator


class CLIController:
    """Controla argumentos de linha de comando, fluxo de execução e exit codes."""

    def parse_args(self, argv: Sequence[str] | None = None) -> argparse.Namespace:
        """Configura e interpreta os argumentos da linha de comando."""
        parser = argparse.ArgumentParser(
            prog="validador-csv",
            description=(
                "Validador de esquema e qualidade de dados para arquivos CSV "
                "baseado em contratos declarativos JSON."
            ),
            epilog=(
                "Exemplos de uso:\n"
                "  python src/main.py exemplos/lancamentos_validos.csv "
                "exemplos/schema_financeiro.json\n"
                "  python src/main.py exemplos/lancamentos_erros.csv "
                "exemplos/schema_financeiro.json --output relatorio_erros.txt"
            ),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )

        parser.add_argument(
            "csv_path",
            metavar="dados.csv",
            help="Caminho para o arquivo CSV a ser auditado.",
        )
        parser.add_argument(
            "schema_path",
            metavar="schema.json",
            help="Caminho para o arquivo JSON contendo o contrato de regras.",
        )
        parser.add_argument(
            "-o",
            "--output",
            dest="output_path",
            metavar="relatorio.txt",
            default=None,
            help="Caminho opcional para exportar o relatório gerado em arquivo .txt.",
        )

        return parser.parse_args(argv)

    def run(self, argv: Sequence[str] | None = None) -> int:
        """Executa o pipeline completo e retorna o exit code (0 ou 1)."""
        args = self.parse_args(argv)

        loader = SchemaLoader()
        reporter = ReportGenerator()

        try:
            schema = loader.load(args.schema_path)
            validator = CSVValidator(schema=schema, schema_path=args.schema_path)
            result = validator.validate_file(args.csv_path)
            reporter.print_report(result)

            if args.output_path:
                reporter.export_txt(result, args.output_path)
                print(f"Relatório exportado com sucesso para: {args.output_path}")

            return 0 if result.is_valid() else 1

        except (
            FileNotFoundError,
            PermissionError,
            IsADirectoryError,
            SchemaError,
            CSVStructureError,
        ) as exc:
            print(f"[ERRO] {exc}", file=sys.stderr)
            return 1
        except UnicodeDecodeError:
            encoding = "definida no esquema"
            print(
                f"[ERRO] Falha de codificação ao ler '{args.csv_path}'. "
                f"Verifique se o arquivo corresponde à codificação ({encoding}) "
                "ou ajuste o campo 'encoding' no schema.json (ex.: 'latin-1').",
                file=sys.stderr,
            )
            return 1
        except OSError as exc:
            print(f"[ERRO] Falha de entrada/saída: {exc}", file=sys.stderr)
            return 1


def main() -> None:
    """Função principal invocada via terminal."""
    controller = CLIController()
    sys.exit(controller.run())


if __name__ == "__main__":
    main()
