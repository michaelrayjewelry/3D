#!/usr/bin/env python3
"""
AUGM3NT Jewelry CAD Agent — Command Line Interface.

Usage:
    python cli.py run <image_path> [options]     Full pipeline: image → CAD script
    python cli.py from-spec <spec.json> [options] Generate CAD from existing spec
    python cli.py validate <spec.json>            Validate a spec file
    python cli.py estimate-weight                 Interactive weight calculator
    python cli.py serve [--port PORT]             Launch web dashboard
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from pipeline import Pipeline
from agents.spec_agent import METAL_DENSITIES, RING_SIZES


def setup_logging(verbose: bool = False):
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def cmd_run(args):
    """Run the full pipeline on a jewelry image."""
    pipeline = Pipeline({"model": args.model} if args.model else {})
    result = pipeline.run_full(
        image_path=args.image,
        ring_size=args.ring_size,
        metal=args.metal,
        output_format=args.format,
        context=args.context or "",
        save_outputs=not args.no_save,
    )

    print("\n" + "=" * 60)
    print(f"  Pipeline {result['status'].upper()}")
    print("=" * 60)

    if result.get("saved_files"):
        print("\n  Saved files:")
        for f in result["saved_files"]:
            print(f"    → {f}")

    validation = result.get("stages", {}).get("validation", {})
    if validation:
        summary = validation.get("summary", {})
        print(f"\n  Validation: {summary.get('errors', 0)} errors, "
              f"{summary.get('warnings', 0)} warnings, {summary.get('infos', 0)} info")
        for issue in validation.get("issues", []):
            icon = {"error": "!!!", "warning": " ! ", "info": " i "}[issue["severity"]]
            print(f"    [{icon}] {issue.get('component_id', '-')}: {issue['message']}")

    if result["status"] == "error":
        print(f"\n  Error: {result.get('error', 'Unknown')}")
        return 1
    return 0


def cmd_from_spec(args):
    """Generate CAD scripts from an existing spec file."""
    pipeline = Pipeline({"model": args.model} if args.model else {})
    result = pipeline.run_from_spec(
        spec_path=args.spec,
        output_format=args.format,
        save_outputs=not args.no_save,
    )

    print(f"\nStatus: {result['status']}")
    if result.get("saved_files"):
        for f in result["saved_files"]:
            print(f"  → {f}")
    return 0


def cmd_validate(args):
    """Validate a spec JSON file."""
    pipeline = Pipeline()
    result = pipeline.validate_spec_file(args.spec)

    print(f"\nValidation: {'PASS' if result['valid'] else 'FAIL'}")
    print(f"  {result['summary']['errors']} errors, "
          f"{result['summary']['warnings']} warnings, "
          f"{result['summary']['infos']} info")

    for issue in result.get("issues", []):
        icon = {"error": "!!!", "warning": " ! ", "info": " i "}[issue["severity"]]
        print(f"  [{icon}] {issue.get('component_id', '-')}: {issue['message']}")

    return 0 if result["valid"] else 1


def cmd_estimate_weight(_args):
    """Interactive metal weight calculator."""
    print("\n  Metal Weight Calculator")
    print("  " + "-" * 40)

    print("\n  Available metals:")
    for i, (key, density) in enumerate(METAL_DENSITIES.items(), 1):
        print(f"    {i}. {key.replace('_', ' ').title()} ({density} g/mm3)")

    try:
        choice = int(input("\n  Select metal [1-7]: ")) - 1
        metal_key = list(METAL_DENSITIES.keys())[choice]
        density = METAL_DENSITIES[metal_key]
    except (ValueError, IndexError):
        print("  Invalid selection")
        return 1

    try:
        volume = float(input("  Volume in mm3 (or 0 to estimate): "))
    except ValueError:
        print("  Invalid number")
        return 1

    if volume <= 0:
        try:
            ring_size = float(input("  Ring size (US): "))
            band_width = float(input("  Band width (mm): "))
            band_thickness = float(input("  Band thickness (mm): "))
        except ValueError:
            print("  Invalid number")
            return 1

        inner_d = RING_SIZES.get(ring_size, RING_SIZES[7])[0]
        outer_d = inner_d + 2 * band_thickness
        import math
        volume = (math.pi / 4) * (outer_d**2 - inner_d**2) * band_width
        print(f"\n  Estimated volume: {volume:.1f} mm3")

    weight_g = volume * density
    weight_dwt = weight_g / 1.555

    shrinkage = float(input("  Shrinkage factor [1.0 = none, 1.05 = typical]: ") or "1.0")
    weight_g *= shrinkage
    weight_dwt *= shrinkage

    print(f"\n  Metal: {metal_key.replace('_', ' ').title()}")
    print(f"  Volume: {volume:.1f} mm3")
    print(f"  Weight: {weight_g:.2f} g ({weight_dwt:.2f} dwt)")
    if shrinkage > 1:
        print(f"  (includes {shrinkage}x shrinkage factor)")
    return 0


def cmd_serve(args):
    """Launch the web dashboard."""
    from dashboard import create_app
    app = create_app()
    print(f"\n  AUGM3NT Dashboard running at http://localhost:{args.port}")
    app.run(host="0.0.0.0", port=args.port, debug=args.debug)


def main():
    parser = argparse.ArgumentParser(
        prog="augm3nt",
        description="AUGM3NT Jewelry CAD Agent — Image to CAD Pipeline",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose logging")
    sub = parser.add_subparsers(dest="command")

    # run
    p_run = sub.add_parser("run", help="Full pipeline: image → CAD script")
    p_run.add_argument("image", help="Path to jewelry reference image")
    p_run.add_argument("--ring-size", type=float, default=7, help="US ring size (default: 7)")
    p_run.add_argument("--metal", default="14k_yellow_gold", choices=list(METAL_DENSITIES.keys()))
    p_run.add_argument("--format", choices=["rhinoscript", "ghpython"], default="rhinoscript")
    p_run.add_argument("--context", help="Additional context about the piece")
    p_run.add_argument("--model", help="Claude model to use")
    p_run.add_argument("--no-save", action="store_true", help="Don't save output files")

    # from-spec
    p_spec = sub.add_parser("from-spec", help="Generate CAD from existing spec JSON")
    p_spec.add_argument("spec", help="Path to spec JSON file")
    p_spec.add_argument("--format", choices=["rhinoscript", "ghpython"], default="rhinoscript")
    p_spec.add_argument("--model", help="Claude model to use")
    p_spec.add_argument("--no-save", action="store_true")

    # validate
    p_val = sub.add_parser("validate", help="Validate a spec JSON file")
    p_val.add_argument("spec", help="Path to spec JSON file")

    # estimate-weight
    sub.add_parser("estimate-weight", help="Interactive metal weight calculator")

    # serve
    p_serve = sub.add_parser("serve", help="Launch web dashboard")
    p_serve.add_argument("--port", type=int, default=5000)
    p_serve.add_argument("--debug", action="store_true")

    args = parser.parse_args()
    setup_logging(args.verbose)

    if not args.command:
        parser.print_help()
        return 0

    commands = {
        "run": cmd_run,
        "from-spec": cmd_from_spec,
        "validate": cmd_validate,
        "estimate-weight": cmd_estimate_weight,
        "serve": cmd_serve,
    }
    return commands[args.command](args)


if __name__ == "__main__":
    sys.exit(main() or 0)
