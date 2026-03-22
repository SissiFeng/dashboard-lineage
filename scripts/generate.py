"""Main CLI entry point: build lineage graph, run rules, write outputs."""
from __future__ import annotations

import json
import logging
import shutil
import sys
from pathlib import Path

import click
from rich import box
from rich.console import Console
from rich.table import Table

from graph.build_graph import build
from graph.rules import RuleReport, run_all_rules

console = Console()
logger = logging.getLogger(__name__)


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _write_graph_json(graph_dict: dict, output_dir: Path) -> Path:
    out = output_dir / "graph.json"
    out.write_text(json.dumps(graph_dict, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def _write_lineage_report(report: RuleReport, graph_dict: dict, output_dir: Path) -> Path:
    out = output_dir / "lineage_report.md"
    lines: list[str] = [
        "# Dashboard Lineage Report\n",
        f"**Graph:** {len(graph_dict['nodes'])} nodes, {len(graph_dict['edges'])} edges\n",
        f"**Findings:** {report.to_dict()['total']} total "
        f"({report.to_dict()['error_count']} errors, "
        f"{report.to_dict()['warning_count']} warnings, "
        f"{report.to_dict()['info_count']} info)\n",
        "\n## Findings\n",
    ]
    if not report.findings:
        lines.append("_No findings._\n")
    else:
        for f in report.findings:
            badge = {"error": "🔴", "warning": "🟡", "info": "🔵"}.get(f.severity, "⚪")
            lines.append(f"### {badge} `{f.rule_id}` — {f.message}\n")
            if f.suggestion:
                lines.append(f"**Suggestion:** {f.suggestion}\n")
            if f.affected_nodes:
                node_list = ", ".join(f"`{n}`" for n in f.affected_nodes[:5])
                if len(f.affected_nodes) > 5:
                    node_list += f" _(+{len(f.affected_nodes) - 5} more)_"
                lines.append(f"**Affected nodes:** {node_list}\n")
            lines.append("\n")
    out.write_text("".join(lines), encoding="utf-8")
    return out


def _copy_to_web_public(graph_json_path: Path, web_dir: Path) -> None:
    public_dir = web_dir / "public"
    if public_dir.exists():
        dest = public_dir / "graph.json"
        shutil.copy2(graph_json_path, dest)
        console.print(f"  [dim]→ copied to {dest}[/dim]")
    else:
        logger.debug("web/public not found, skipping copy")


def _print_summary(report: RuleReport, graph_dict: dict) -> None:
    console.print()
    console.rule("[bold cyan]Lineage Summary[/bold cyan]")

    # Graph stats
    node_counts: dict[str, int] = {}
    for n in graph_dict["nodes"]:
        node_counts[n["type"]] = node_counts.get(n["type"], 0) + 1

    stats_table = Table(box=box.SIMPLE, show_header=True, header_style="bold")
    stats_table.add_column("Node Type", style="cyan")
    stats_table.add_column("Count", justify="right")
    for ntype, cnt in sorted(node_counts.items()):
        stats_table.add_row(ntype, str(cnt))
    stats_table.add_row("[bold]TOTAL nodes[/bold]", f"[bold]{len(graph_dict['nodes'])}[/bold]")
    stats_table.add_row("[dim]edges[/dim]", f"[dim]{len(graph_dict['edges'])}[/dim]")
    console.print(stats_table)

    # Findings
    if not report.findings:
        console.print("[green]✓ No findings[/green]")
        return

    findings_table = Table(box=box.SIMPLE, show_header=True, header_style="bold")
    findings_table.add_column("Rule", style="cyan", no_wrap=True)
    findings_table.add_column("Sev", justify="center")
    findings_table.add_column("Message")
    for f in report.findings:
        sev_str = {"error": "[red]ERR[/red]", "warning": "[yellow]WRN[/yellow]", "info": "[blue]INF[/blue]"}.get(
            f.severity, f.severity
        )
        findings_table.add_row(f.rule_id, sev_str, f.message)
    console.print(findings_table)

    rd = report.to_dict()
    console.print(
        f"[bold]Total:[/bold] {rd['total']}  "
        f"[red]{rd['error_count']} errors[/red]  "
        f"[yellow]{rd['warning_count']} warnings[/yellow]  "
        f"[blue]{rd['info_count']} info[/blue]"
    )


@click.command()
@click.option(
    "--config",
    "config_path",
    default="configs/repo_sources.yaml",
    show_default=True,
    help="Path to repo_sources.yaml",
)
@click.option(
    "--registry",
    "registry_path",
    default="configs/dashboard_registry.yaml",
    show_default=True,
    help="Path to dashboard_registry.yaml",
)
@click.option(
    "--etl-stages",
    "etl_stages_path",
    default="configs/etl_stages.yaml",
    show_default=True,
    help="Path to etl_stages.yaml",
)
@click.option(
    "--output-dir",
    "output_dir",
    default="output",
    show_default=True,
    help="Directory to write graph.json and lineage_report.md",
)
@click.option(
    "--web-dir",
    "web_dir",
    default="web",
    show_default=True,
    help="Web frontend directory (graph.json is copied to web/public/)",
)
@click.option("--verbose", "-v", is_flag=True, default=False, help="Enable debug logging")
@click.option("--no-rules", is_flag=True, default=False, help="Skip rule engine")
def main(
    config_path: str,
    registry_path: str,
    etl_stages_path: str,
    output_dir: str,
    web_dir: str,
    verbose: bool,
    no_rules: bool,
) -> None:
    """Build the dashboard lineage graph and run the rule engine."""
    _setup_logging(verbose)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    console.print("[bold cyan]dashboard-lineage[/bold cyan] — building graph...")

    # Build graph
    try:
        graph = build(
            registry_path=registry_path,
            etl_stages_path=etl_stages_path,
            repo_sources_path=config_path,
        )
    except Exception as exc:
        console.print(f"[red]✗ Graph build failed:[/red] {exc}")
        logger.exception("Graph build error")
        sys.exit(1)

    graph_dict = graph.to_dict()

    # Write graph.json
    graph_json_path = _write_graph_json(graph_dict, out_dir)
    console.print(f"[green]✓[/green] graph.json → {graph_json_path}")

    # Copy to web/public if present
    _copy_to_web_public(graph_json_path, Path(web_dir))

    # Run rules
    if no_rules:
        from graph.rules import RuleReport
        report = RuleReport()
        console.print("[dim]Rule engine skipped (--no-rules)[/dim]")
    else:
        console.print("Running rule engine...")
        report = run_all_rules(graph)

    # Write report
    report_path = _write_lineage_report(report, graph_dict, out_dir)
    console.print(f"[green]✓[/green] lineage_report.md → {report_path}")

    # Print summary
    _print_summary(report, graph_dict)

    # Exit non-zero if there are errors
    if report.errors():
        console.print("\n[red]Exiting with code 1 (errors found)[/red]")
        sys.exit(1)


if __name__ == "__main__":
    main()
