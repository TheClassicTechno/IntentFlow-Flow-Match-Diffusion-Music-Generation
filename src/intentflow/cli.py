"""Command-line interface.

Real model inference only happens with an explicit ``--real`` flag. ``--mock`` uses
the test-only fake generator and every artifact it produces is labeled as mock.

  python -m intentflow.cli state "add strings at 100 bpm" "make it nostalgic"
  python -m intentflow.cli make-original --out examples/synthetic_melody_100bpm.wav
  python -m intentflow.cli smoke --real
  python -m intentflow.cli edit --session results/sessions/demo --request "add strings" --real \
      --create --original examples/synthetic_melody_100bpm.wav
  python -m intentflow.cli pilot --config experiments/pilot.json             # dry run
  python -m intentflow.cli pilot --config experiments/pilot.json --real --max-edits 6
  python -m intentflow.cli summarize results/runs/<run>
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .generator import GenerationRequest, GenerationSettings, Generator, MockGenerator
from .memory import apply_patch, new_state
from .planner import RuleParser
from .prompting import PromptMode

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ORIGINAL = REPO_ROOT / "examples" / "synthetic_melody_100bpm.wav"


def _make_generator(args: argparse.Namespace, run_dir: Path) -> Generator:
    if args.real and args.mock:
        raise SystemExit("choose either --real or --mock, not both")
    if args.mock:
        return MockGenerator()
    if args.real:
        from .ace_backend import AceStepBackend

        return AceStepBackend(model=args.model, stderr_log=run_dir / "worker_stderr.log")
    raise SystemExit("refusing to generate without --real (model) or --mock (test fake)")


def _close(generator: Generator) -> None:
    close = getattr(generator, "close", None)
    if callable(close):
        close()


def cmd_state(args: argparse.Namespace) -> int:
    """Show how requests update the creative state (no audio, no model)."""
    parser = RuleParser()
    state = new_state("cli", "none", "none")
    for text in args.requests:
        outcome = apply_patch(state, parser.parse(text))
        print(f"\n> {text}\n  status: {outcome.status}")
        if outcome.message:
            print(f"  message: {outcome.message}")
        print(f"  changes: {json.dumps(outcome.summary())}")
        state = outcome.state
        for c in state.constraints:
            print(f"    {c.key} = {c.value!r} [{c.priority.value}, turn {c.provenance_turn}]")
    return 0


def cmd_make_original(args: argparse.Namespace) -> int:
    from .audio_fixtures import render_melody, write_wav

    path = write_wav(Path(args.out), render_melody(bpm=args.bpm))
    print(f"wrote synthetic original (not a human performance): {path}")
    return 0


def cmd_smoke(args: argparse.Namespace) -> int:
    """One real generation from the original, to verify the backend end to end."""
    from .pilot import new_run_dir
    from .workflow import atomic_write_json

    run_dir = new_run_dir(REPO_ROOT / "results" / "smoke", "smoke")
    run_dir.mkdir(parents=True)
    generator = _make_generator(args, run_dir)
    try:
        req = GenerationRequest(
            caption="instrumental solo piano piece, with strings",
            source_path=Path(args.original),
            seed=args.seed,
            settings=GenerationSettings(model=args.model),
            output_dir=run_dir,
        )
        result = generator.generate(req)
    finally:
        _close(generator)
    atomic_write_json(run_dir / "smoke_result.json", {"request_caption": req.caption,
                      "seed": req.seed, "result": result.to_dict()})  # fmt: skip
    print(json.dumps(result.to_dict(), indent=2))
    return 0 if result.ok else 1


def cmd_edit(args: argparse.Namespace) -> int:
    from .workflow import Session

    root = Path(args.session)
    if args.create:
        settings = GenerationSettings(model=args.model)
        arm = PromptMode(args.arm)
        Session.create(root, Path(args.original), args.base, arm, settings, args.seed, args.mock)
    session = Session.load(root)
    generator = _make_generator(args, root)
    try:
        record = session.step(args.request, generator)
    finally:
        _close(generator)
    print(json.dumps({k: record.to_dict()[k] for k in
                      ("turn", "outcome_status", "message", "changes", "prompt")},
                     indent=2, default=str))  # fmt: skip
    if record.generation:
        print(json.dumps(record.generation, indent=2))
    print("active constraints:")
    for c in session.state.constraints:
        print(f"  {c.key} = {c.value!r} [{c.priority.value}, turn {c.provenance_turn}]")
    return 0 if record.generated or record.outcome_status == "clarification" else 1


def cmd_pilot(args: argparse.Namespace) -> int:
    from .pilot import PilotConfig, new_run_dir, plan_text, run_pilot

    config = PilotConfig.load(Path(args.config))
    print(plan_text(config, args.seconds_per_edit))
    if not (args.real or args.mock):
        print("\nDry run only. Re-run with --real --max-edits N to generate.")
        return 0
    if args.max_edits is None:
        raise SystemExit("--max-edits is required for --real/--mock pilot runs")
    label = config.label + ("-MOCK" if args.mock else "")
    run_dir = new_run_dir(REPO_ROOT / "results" / "runs", label)
    generator = _make_generator(args, run_dir)
    try:
        start = getattr(generator, "start", None)
        if callable(start):
            run_dir.mkdir(parents=True, exist_ok=True)
            start()
        info = getattr(generator, "ready_info", {})
        out = run_pilot(config, generator, run_dir, args.max_edits, backend_info=info,
                        allow_existing_dir=True)  # fmt: skip
    finally:
        _close(generator)
    print(f"\nrun directory: {out}\nsummary: {out / 'pilot_summary.md'}")
    return 0


def cmd_summarize(args: argparse.Namespace) -> int:
    from .pilot import write_summary

    _, md = write_summary(Path(args.run_dir))
    print(md.read_text())
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    from .pilot import export_run

    dest = export_run(Path(args.run_dir), Path(args.dest))
    print(f"exported sanitized artifacts to {dest}")
    return 0


def cmd_listen(args: argparse.Namespace) -> int:
    from .pilot import listening_sheet

    sheet, key = listening_sheet(Path(args.run_dir), seed=args.seed)
    print(f"blinded sheet: {sheet}\nkey (open only after listening): {key}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="intentflow", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="command", required=True)

    def gen_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument("--real", action="store_true", help="run real ACE-Step inference")
        p.add_argument("--mock", action="store_true", help="TEST-ONLY fake generator")
        p.add_argument("--model", default="acestep-v15-turbo")

    p = sub.add_parser("state", help="show creative-state updates for requests (no audio)")
    p.add_argument("requests", nargs="+")
    p.set_defaults(func=cmd_state)

    p = sub.add_parser("make-original", help="write the synthetic original melody")
    p.add_argument("--out", default=str(DEFAULT_ORIGINAL))
    p.add_argument("--bpm", type=float, default=100.0)
    p.set_defaults(func=cmd_make_original)

    p = sub.add_parser("smoke", help="one generation from the original")
    gen_flags(p)
    p.add_argument("--original", default=str(DEFAULT_ORIGINAL))
    p.add_argument("--seed", type=int, default=1234)
    p.set_defaults(func=cmd_smoke)

    p = sub.add_parser("edit", help="apply one request to a persistent session")
    gen_flags(p)
    p.add_argument("--session", required=True)
    p.add_argument("--request", required=True)
    p.add_argument("--create", action="store_true")
    p.add_argument("--original", default=str(DEFAULT_ORIGINAL))
    p.add_argument("--base", default="instrumental solo piano piece")
    p.add_argument("--arm", default=PromptMode.STRUCTURED.value,
                   choices=[m.value for m in PromptMode])  # fmt: skip
    p.add_argument("--seed", type=int, default=20261204)
    p.set_defaults(func=cmd_edit)

    p = sub.add_parser("pilot", help="matched multi-arm pilot (dry run by default)")
    gen_flags(p)
    p.add_argument("--config", default=str(REPO_ROOT / "experiments" / "pilot.json"))
    p.add_argument("--max-edits", type=int)
    p.add_argument("--seconds-per-edit", type=float, default=None)
    p.set_defaults(func=cmd_pilot)

    p = sub.add_parser("summarize", help="rebuild results.csv and pilot_summary.md")
    p.add_argument("run_dir")
    p.set_defaults(func=cmd_summarize)

    p = sub.add_parser("listening-sheet", help="blinded manual-evaluation sheet for a run")
    p.add_argument("run_dir")
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(func=cmd_listen)

    p = sub.add_parser("export", help="copy a run's metadata with absolute paths removed")
    p.add_argument("run_dir")
    p.add_argument("dest")
    p.set_defaults(func=cmd_export)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")  # fmt: skip
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
