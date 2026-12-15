"""CLI tests for MinionProbe Typer commands."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from minionprobe.cli import app

runner = CliRunner()


def test_cli_version() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert "MinionProbe" in result.stdout
    assert "OpenMinion" in result.stdout


def test_cli_diagnose_static_only(broken_project_copy: Path, tmp_path: Path) -> None:
    out_file = tmp_path / "diag.json"
    result = runner.invoke(
        app,
        ["diagnose", str(broken_project_copy), "--static-only", "--output", str(out_file)],
    )
    assert result.exit_code == 0
    assert "BROKEN" in result.stdout
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert payload["overall_status"] == "broken"
    assert payload["config_valid"] is False


def test_cli_patch_reject_and_approve_flags_mutually_exclusive(broken_project_copy: Path) -> None:
    result = runner.invoke(
        app,
        ["patch", str(broken_project_copy), "--mock", "--approve", "--reject"],
    )
    assert result.exit_code != 0
