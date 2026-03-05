"""CAD Agent — Translates JSON specs into executable Rhino scripts and GHPython components."""

import json
import logging
from pathlib import Path

from agents.base_agent import BaseAgent

logger = logging.getLogger("augm3nt")

RHINOSCRIPT_SYSTEM_PROMPT = """\
You are an expert Rhino 3D CAD scripter specializing in jewelry. You generate production-ready \
RhinoScriptSyntax Python scripts from JSON specifications.

Your scripts must:
1. Use `import rhinoscriptsyntax as rs` for all operations
2. Follow the construction_sequence phases in exact order
3. Include clear comments referencing each step_id
4. Organize geometry onto named layers: "Shank", "Setting", "Stones", "Gallery", \
   "Construction_Curves", "Accents"
5. Add verification after critical steps (rs.IsPolysurfaceClosed, rs.SurfaceArea, measurement checks)
6. Handle boolean operation failures gracefully with fallback approaches
7. Print a summary at the end: object count, total volume, estimated weight
8. Use `rs.EnableRedraw(False)` at start and `rs.EnableRedraw(True)` at end for performance

Important: Do NOT use the Peacock plugin — it is not available. Build all jewelry-specific \
geometry using native Rhino commands:
- Bezels: ExtrudeCrv + OffsetCrv + BooleanDifference for bearing cuts
- Prongs: Cylinder/Cone + ArrayPolar around stone center
- Channel settings: Sweep2 between two rail curves
- Pave layouts: Compute grid/hex positions mathematically, create spheres for stone cuts

Construction orientation:
- Ring rail in XY plane
- 12 o'clock = +Y direction
- Z axis = up from finger
- All dimensions in millimeters

Output a complete, executable Python script — no markdown, no commentary outside the script.
"""

GHPYTHON_SYSTEM_PROMPT = """\
You are an expert Grasshopper/GHPython developer specializing in parametric jewelry design.
You generate modular GHPython components from JSON specifications.

Each component should:
1. Use RhinoCommon (`import Rhino.Geometry as rg`) for all geometry operations
2. Have clearly defined input/output parameters with type hints
3. Be self-contained and connectable to other components via standard Grasshopper data flow
4. Include docstrings explaining what the component builds
5. Output geometry to the 'a' output parameter (Grasshopper convention)
6. Use Rhino.Geometry types: Point3d, Curve, Brep, Surface, etc.

Important: Do NOT reference the Peacock plugin — it is not available. Build all jewelry \
geometry using native RhinoCommon:
- rg.Brep.CreateFromSweep for sweeps
- rg.Brep.CreateFromLoft for lofts
- rg.Brep.CreateBooleanUnion / CreateBooleanDifference for booleans
- rg.Circle, rg.Ellipse for ring rails and stone outlines
- rg.Transform for positioning and arrays

Output a Python script for each construction phase, separated by the marker: ### COMPONENT_BREAK ###
"""


class CADAgent(BaseAgent):
    """Generates executable Rhino scripts and GHPython components from CAD specs."""

    AGENT_NAME = "cad"

    def run(self, *, spec_result: dict, output_format: str = "rhinoscript") -> dict:
        """
        Generate CAD scripts from a specification.

        Args:
            spec_result: Output from SpecAgent.run()
            output_format: "rhinoscript" or "ghpython"
        """
        spec = spec_result.get("spec", {})
        if spec.get("parse_error"):
            raise ValueError("Cannot generate CAD from a spec with parse errors")

        spec_json = json.dumps(spec, indent=2)

        if output_format == "rhinoscript":
            return self._generate_rhinoscript(spec_json, spec)
        elif output_format == "ghpython":
            return self._generate_ghpython(spec_json, spec)
        else:
            raise ValueError(f"Unknown output format: {output_format}")

    def _generate_rhinoscript(self, spec_json: str, spec: dict) -> dict:
        prompt = (
            f"Generate a complete RhinoScriptSyntax Python script for this jewelry specification:\n\n"
            f"{spec_json}\n\n"
            f"The script should build the entire piece when executed in Rhino's Python editor."
        )

        self._log("cad_rhinoscript_start")
        raw = self._call_llm(RHINOSCRIPT_SYSTEM_PROMPT, prompt, max_tokens=16384)

        # Strip any markdown fencing
        script = raw.strip()
        if script.startswith("```"):
            lines = script.split("\n")
            lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            script = "\n".join(lines)

        self._log("cad_rhinoscript_complete", {"script_lines": script.count("\n") + 1})
        return {"format": "rhinoscript", "script": script, "spec": spec}

    def _generate_ghpython(self, spec_json: str, spec: dict) -> dict:
        prompt = (
            f"Generate GHPython components for this jewelry specification:\n\n"
            f"{spec_json}\n\n"
            f"Create a separate component for each construction phase."
        )

        self._log("cad_ghpython_start")
        raw = self._call_llm(GHPYTHON_SYSTEM_PROMPT, prompt, max_tokens=16384)

        # Split into individual components
        components = []
        if "### COMPONENT_BREAK ###" in raw:
            parts = raw.split("### COMPONENT_BREAK ###")
        else:
            parts = [raw]

        for i, part in enumerate(parts):
            part = part.strip()
            if part.startswith("```"):
                lines = part.split("\n")
                lines = lines[1:]
                if lines and lines[-1].strip() == "```":
                    lines = lines[:-1]
                part = "\n".join(lines)
            if part:
                components.append({"index": i, "script": part})

        self._log("cad_ghpython_complete", {"components": len(components)})
        return {"format": "ghpython", "components": components, "spec": spec}

    def save_scripts(self, cad_result: dict, output_dir: str | None = None) -> list[str]:
        """Save generated scripts to disk. Returns list of file paths."""
        fmt = cad_result["format"]
        spec = cad_result.get("spec", {})
        spec_id = spec.get("metadata", {}).get("spec_id", "output")

        if fmt == "rhinoscript":
            base_dir = Path(output_dir or "scripts/rhino")
            base_dir.mkdir(parents=True, exist_ok=True)
            filepath = base_dir / f"{spec_id}_build.py"
            with open(filepath, "w") as f:
                f.write(cad_result["script"])
            logger.info("[cad] Saved RhinoScript to %s", filepath)
            return [str(filepath)]

        elif fmt == "ghpython":
            base_dir = Path(output_dir or "scripts/grasshopper")
            base_dir.mkdir(parents=True, exist_ok=True)
            paths = []
            for comp in cad_result["components"]:
                filepath = base_dir / f"{spec_id}_phase{comp['index']:02d}.py"
                with open(filepath, "w") as f:
                    f.write(comp["script"])
                paths.append(str(filepath))
            logger.info("[cad] Saved %d GHPython components to %s", len(paths), base_dir)
            return paths

        return []
