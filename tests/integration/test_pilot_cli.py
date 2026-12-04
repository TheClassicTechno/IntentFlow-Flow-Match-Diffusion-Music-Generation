"""CPU tests for the pilot runner, summary and CLI (mock generator only)."""

import csv
import json

import pytest

from intentflow import cli
from intentflow.audio_fixtures import render_melody, write_wav
from intentflow.generator import MockGenerator
from intentflow.pilot import PilotConfig, PilotConfigError, plan_text, run_pilot


@pytest.fixture
def config_path(tmp_path):
    audio = write_wav(tmp_path / "orig.wav", render_melody(bpm=100)[: 44100 * 4])
    cfg = {
        "label": "t",
        "base_seed": 10,
        "arms": ["latest_only", "structured"],
        "compositions": [{
            "id": "c1", "path": str(audio), "base_description": "instrumental piano",
            "known_bpm": 100, "provenance": "synthetic test",
            "requests": ["add strings at 100 bpm", "make it nostalgic", "add drums"],
        }],
    }  # fmt: skip
    path = tmp_path / "pilot.json"
    path.write_text(json.dumps(cfg))
    return path


def test_dry_run_plan_lists_edits_and_seeds(config_path):
    config = PilotConfig.load(config_path)
    text = plan_text(config, seconds_per_edit=30)
    assert config.planned_edits == 6
    assert "6 generated edits" in text and "[11, 12, 13]" in text and "~3.0 min" in text


def test_max_edits_enforced_before_any_generation(config_path, tmp_path):
    gen = MockGenerator()
    with pytest.raises(PilotConfigError, match="max-edits"):
        run_pilot(PilotConfig.load(config_path), gen, tmp_path / "run", max_edits=5)
    assert gen.calls == [] and not (tmp_path / "run").exists()


def test_mock_pilot_writes_manifest_csv_and_labeled_summary(config_path, tmp_path):
    gen = MockGenerator()
    run = run_pilot(PilotConfig.load(config_path), gen, tmp_path / "run", max_edits=6,
                    evaluator=None)  # fmt: skip
    manifest = json.loads((run / "manifest.json").read_text())
    assert manifest["is_mock"] is True
    assert [t["status"] for t in manifest["trajectories"]] == ["complete", "complete"]
    rows = list(csv.DictReader((run / "results.csv").open()))
    assert len(rows) == 6
    summary = (run / "pilot_summary.md").read_text()
    assert "MOCK RUN" in summary
    assert len(gen.calls) == 6


def test_failed_turn_stops_only_that_trajectory(config_path, tmp_path):
    gen = MockGenerator(fail_on_call=2)
    run = run_pilot(PilotConfig.load(config_path), gen, tmp_path / "run", max_edits=6,
                    evaluator=None)  # fmt: skip
    manifest = json.loads((run / "manifest.json").read_text())
    assert manifest["trajectories"][0]["status"] == "stopped"
    assert manifest["trajectories"][1]["status"] == "complete"
    assert "Failures" in (run / "pilot_summary.md").read_text()


def test_bad_config_rejected(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"label": "x"}))
    with pytest.raises(PilotConfigError):
        PilotConfig.load(path)


def test_cli_pilot_dry_run_makes_no_calls(config_path, capsys):
    assert cli.main(["pilot", "--config", str(config_path)]) == 0
    assert "Dry run only" in capsys.readouterr().out


def test_cli_refuses_generation_without_flag(tmp_path):
    with pytest.raises(SystemExit, match="refusing"):
        cli.main(["smoke"])


def test_cli_real_pilot_requires_max_edits(config_path):
    with pytest.raises(SystemExit, match="max-edits"):
        cli.main(["pilot", "--config", str(config_path), "--real"])


def test_cli_state_command(capsys):
    assert cli.main(["state", "add strings", "remove strings"]) == 0
    out = capsys.readouterr().out
    assert "instrument:strings = 'exclude'" in out


def test_cli_edit_with_mock_session(tmp_path, capsys):
    orig = write_wav(tmp_path / "o.wav", render_melody(bpm=100)[: 44100 * 4])
    session = tmp_path / "sess"
    code = cli.main(["edit", "--session", str(session), "--create", "--original", str(orig),
                     "--request", "add strings at 100 bpm", "--mock"])  # fmt: skip
    assert code == 0
    assert "instrument:strings" in capsys.readouterr().out
    assert (session / "turn_01" / "record.json").is_file()


def test_prompt_coverage_distinguishes_arms(config_path, tmp_path):
    run = run_pilot(PilotConfig.load(config_path), MockGenerator(), tmp_path / "run",
                    max_edits=6, evaluator=None)  # fmt: skip
    rows = {(r["arm"], r["turn"]): r for r in csv.DictReader((run / "results.csv").open())}
    assert (
        rows[("latest_only", "1")]["prompt_coverage"]
        == rows[("structured", "1")]["prompt_coverage"]
    )
    assert rows[("latest_only", "3")]["prompt_coverage"] == "1/4"
    assert rows[("structured", "3")]["prompt_coverage"] == "4/4"


def test_export_removes_absolute_paths(config_path, tmp_path):
    from intentflow.pilot import export_run

    run = run_pilot(PilotConfig.load(config_path), MockGenerator(), tmp_path / "run",
                    max_edits=6, evaluator=None)  # fmt: skip
    dest = export_run(run, tmp_path / "export", repo_root=tmp_path)
    for f in dest.iterdir():
        assert str(tmp_path) not in f.read_text(), f.name
    assert len(json.loads((dest / "turn_records.json").read_text())) == 6


def test_listening_sheet_is_blinded(config_path, tmp_path):
    from intentflow.pilot import listening_sheet

    run = run_pilot(PilotConfig.load(config_path), MockGenerator(), tmp_path / "run",
                    max_edits=6, evaluator=None)  # fmt: skip
    sheet, key = listening_sheet(run)
    text = sheet.read_text()
    assert "latest_only" not in text and "structured" not in text
    mapping = json.loads(key.read_text())
    assert len(mapping) == 6 and {v["arm"] for v in mapping.values()} == {
        "latest_only",
        "structured",
    }
    assert all((run / "listening" / name).is_file() for name in mapping)
