"""Interactive CLI flow: selection -> resolution -> summary -> confirm -> write."""

import argparse
from pathlib import Path
from typing import Dict, Optional, Sequence, Set

from . import compose_builder, dependency_resolver, docs, postinstall, summary, validators
from .catalog import CATALOG, CATEGORY_ORDER, ENV_DEFAULTS, ServiceDef, get_selectable_catalog
from .paths import DEFAULT_OUTPUT_DIR
from .profiles import PROFILES
from .yaml_writer import dump


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="install.py",
        description="Gerenciador inteligente de instalação de plataforma de dados (100% open source).",
    )
    parser.add_argument("--profile", choices=sorted(PROFILES.keys()), help="usa um perfil pré-definido, sem modo interativo")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="diretório onde gerar os arquivos")
    parser.add_argument("--yes", action="store_true", help="não pede confirmação antes de gerar os arquivos")
    parser.add_argument("--list", action="store_true", help="lista o catálogo completo de serviços e sai")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)

    if args.list:
        _print_catalog()
        return 0

    if args.profile:
        selected = set(PROFILES[args.profile].service_ids)
        print(f"Usando perfil '{args.profile}': {PROFILES[args.profile].description}")
    else:
        selected = run_interactive_selection()

    if not selected:
        print("Nenhum serviço selecionado. Encerrando sem gerar arquivos.")
        return 0

    resolution = dependency_resolver.resolve(selected, CATALOG)

    errors = validators.validate_selection(resolution.final_ids, CATALOG)
    if errors:
        print("Não é possível continuar:")
        for err in errors:
            print(f"  - {err}")
        return 1

    summary.print_summary(resolution, CATALOG, args.output_dir)

    if not args.yes:
        answer = input("Confirmar e gerar os arquivos agora? [s/N]: ").strip().lower()
        if answer not in ("s", "sim", "y", "yes"):
            print("Cancelado. Nenhum arquivo foi gerado.")
            return 0

    write_all(resolution, CATALOG, args.output_dir)
    print(f"\nArquivos gerados em: {args.output_dir}/")
    print("Próximos passos:")
    print(f"  cd {args.output_dir}")
    print("  docker compose up -d")
    print("  ./postinstall.sh")
    return 0


def run_interactive_selection() -> Set[str]:
    print("=" * 60)
    print("Gerenciador Inteligente de Instalação de Plataforma de Dados")
    print("=" * 60)
    profile_keys = ", ".join(sorted(PROFILES.keys()))
    answer = input(
        f"Usar um perfil pré-definido ({profile_keys}) ou escolher manualmente? "
        f"[nome do perfil / Enter para manual]: "
    ).strip().lower()
    if answer in PROFILES:
        print(f"Perfil '{answer}': {PROFILES[answer].description}")
        return set(PROFILES[answer].service_ids)

    selectable = get_selectable_catalog()
    chosen: Set[str] = set()

    for category in CATEGORY_ORDER:
        services = [svc for svc in selectable.values() if svc.category == category]
        if not services:
            continue
        services.sort(key=lambda s: s.name)

        print(f"\n--- {category.value} ---")
        for idx, svc in enumerate(services, start=1):
            marker = " (em breve)" if svc.status == "stub" else ""
            print(f"  {idx}. {svc.name}{marker} — {svc.description or svc.notes}")

        raw = input("Números separados por vírgula, 'todos', ou Enter para nenhum: ").strip().lower()
        if not raw or raw in ("nenhum", "n"):
            continue

        if raw in ("todos", "all"):
            for svc in services:
                if svc.status == "stub":
                    print(f"  (ignorando '{svc.name}': ainda não suportado)")
                else:
                    chosen.add(svc.id)
            continue

        for token in raw.split(","):
            token = token.strip()
            if not token.isdigit():
                continue
            index = int(token) - 1
            if 0 <= index < len(services):
                svc = services[index]
                if svc.status == "stub":
                    print(f"  (ignorando '{svc.name}': ainda não suportado)")
                else:
                    chosen.add(svc.id)

    return chosen


def write_all(
    resolution: dependency_resolver.ResolutionResult,
    catalog: Dict[str, ServiceDef],
    output_dir: Path,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    compose_dict = compose_builder.build_compose(resolution, catalog)
    (output_dir / "docker-compose.yml").write_text(dump(compose_dict), encoding="utf-8", newline="\n")

    env_lines = [f"{key}={value}" for key, value in ENV_DEFAULTS.items()]
    (output_dir / ".env").write_text("\n".join(env_lines) + "\n", encoding="utf-8", newline="\n")

    postinstall.generate(resolution, catalog, output_dir)
    docs.generate(resolution, catalog, output_dir)


def _print_catalog() -> None:
    for category in CATEGORY_ORDER:
        services = sorted(
            (svc for svc in get_selectable_catalog().values() if svc.category == category),
            key=lambda s: s.name,
        )
        if not services:
            continue
        print(f"\n--- {category.value} ---")
        for svc in services:
            status = "" if svc.status == "full" else " (em breve)"
            print(f"  - {svc.name}{status}: {svc.description or svc.notes}")
