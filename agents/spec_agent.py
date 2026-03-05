"""Spec Agent — Converts vision analysis into a dimensional CAD specification."""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from agents.base_agent import BaseAgent

logger = logging.getLogger("augm3nt")

# Ring size lookup table: US size -> (inner_diameter_mm, circumference_mm)
RING_SIZES = {
    4: (14.86, 46.68), 4.5: (15.27, 47.97), 5: (15.70, 49.32),
    5.5: (16.10, 50.58), 6: (16.51, 51.87), 6.5: (16.92, 53.16),
    7: (17.35, 54.51), 7.5: (17.75, 55.76), 8: (18.19, 57.15),
    8.5: (18.53, 58.21), 9: (18.89, 59.34), 9.5: (19.41, 60.98),
    10: (19.84, 62.33), 10.5: (20.20, 63.46), 11: (20.68, 64.97),
}

METAL_DENSITIES = {
    "10k_yellow_gold": 0.01164,
    "14k_yellow_gold": 0.01301,
    "14k_white_gold": 0.01293,
    "18k_yellow_gold": 0.01532,
    "18k_white_gold": 0.01593,
    "platinum_950": 0.02041,
    "sterling_silver": 0.01034,
}

OVAL_STONE_SIZES = {
    0.50: {"length": 6.0, "width": 4.0, "depth": 2.6},
    0.75: {"length": 7.0, "width": 5.0, "depth": 3.3},
    1.00: {"length": 7.7, "width": 5.7, "depth": 3.6},
    1.25: {"length": 8.0, "width": 6.0, "depth": 3.9},
    1.50: {"length": 8.5, "width": 6.5, "depth": 4.1},
    2.00: {"length": 9.0, "width": 7.0, "depth": 4.4},
}

SPEC_SYSTEM_PROMPT = """\
You are an expert jewelry CAD specification engineer. You take visual analyses of jewelry \
pieces and convert them into precise, dimensional CAD specifications.

You have deep knowledge of:
- Jewelry construction techniques and manufacturing constraints
- Ring sizes, stone dimensions, metal properties
- Rhino 3D CAD commands and construction strategies
- Lost wax casting requirements and tolerances

Manufacturing minimums (lost wax casting):
- Minimum wall thickness: 0.6mm (0.8mm recommended)
- Minimum wire diameter: 0.8mm
- Minimum prong cross-section: 0.8mm x 0.8mm
- Bezel wall thickness: 0.3mm minimum, 0.5mm standard
- Bearing cut depth: 0.2-0.4mm
- Stone clearance: 0.05-0.15mm per side
- Maximum unsupported span: ~15mm

Given a vision analysis, produce a complete CAD specification as JSON conforming to the \
AUGM3NT jewelry_cad_schema v1.0.0. The spec must include:

1. **metadata** — spec_id, timestamps, source reference
2. **overview** — piece type, style, ring size, metal, construction strategy
3. **stones** — exact dimensions, setting types, positions
4. **components** — every part with precise dimensions, profiles, and Rhino construction steps
5. **construction_sequence** — ordered build phases with specific Rhino commands
6. **validation** — planned quality checks

All dimensions must be in millimeters. Ensure all component dependencies are valid.
Map each construction step to specific Rhino commands with parameters.

Use these Rhino construction strategies:
- **Build-Flat-Then-Flow**: For complex ring shanks — design flat, then FlowAlongSrf to ring cylinder
- **Build-Half-Then-Mirror**: For bilaterally symmetric pieces
- **Direct-Build-on-Ring**: For simple bands — Sweep1 around ring rail

Important: Do NOT reference the Peacock plugin — it is not available. Instead, build all \
jewelry-specific geometry (bezels, prongs, channels, pave layouts) using native Rhino commands \
(Sweep1, Sweep2, Loft, ExtrudeCrv, BooleanDifference, ArrayPolar, etc.).

Output valid JSON only — no markdown fences, no commentary outside the JSON.
"""


class SpecAgent(BaseAgent):
    """Converts vision analysis into a precise CAD specification."""

    AGENT_NAME = "spec"

    def run(self, *, vision_result: dict, ring_size: float = 7, metal: str = "14k_yellow_gold",
            user_overrides: dict | None = None) -> dict:
        """
        Generate a full CAD spec from vision analysis.

        Args:
            vision_result: Output from VisionAgent.run()
            ring_size: US ring size (default 7)
            metal: Metal key from METAL_DENSITIES
            user_overrides: Optional dict of user-specified dimensions to override
        """
        vision_analysis = vision_result.get("vision_analysis", {})
        source_image = vision_result.get("source_image", "unknown")

        ring_dims = RING_SIZES.get(ring_size, RING_SIZES[7])
        metal_density = METAL_DENSITIES.get(metal, METAL_DENSITIES["14k_yellow_gold"])

        context = json.dumps({
            "vision_analysis": vision_analysis,
            "ring_size_us": ring_size,
            "ring_inner_diameter_mm": ring_dims[0],
            "ring_circumference_mm": ring_dims[1],
            "metal_type": metal,
            "metal_density_g_per_mm3": metal_density,
            "user_overrides": user_overrides or {},
            "source_image": source_image,
            "spec_id": f"spec_{uuid4().hex[:8]}",
        }, indent=2)

        prompt = (
            f"Convert this vision analysis into a complete CAD specification:\n\n{context}\n\n"
            f"Remember: output valid JSON only conforming to the AUGM3NT schema v1.0.0."
        )

        self._log("spec_start", {"ring_size": ring_size, "metal": metal})
        raw = self._call_llm(SPEC_SYSTEM_PROMPT, prompt, max_tokens=16384)

        try:
            spec = self._extract_json(raw)
        except json.JSONDecodeError:
            logger.warning("[spec] Failed to parse JSON response")
            spec = {"raw_response": raw, "parse_error": True}

        self._log("spec_complete", {
            "components": len(spec.get("components", [])),
            "steps": len(spec.get("construction_sequence", [])),
        })
        return {"spec": spec, "source_image": source_image}

    def save_spec(self, spec_result: dict, output_dir: str = "analyses") -> str:
        """Save the spec JSON to the analyses directory. Returns the file path."""
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        spec = spec_result["spec"]
        spec_id = spec.get("metadata", {}).get("spec_id", f"spec_{uuid4().hex[:8]}")
        filename = f"{spec_id}.json"
        filepath = Path(output_dir) / filename
        with open(filepath, "w") as f:
            json.dump(spec, f, indent=2)
        logger.info("[spec] Saved specification to %s", filepath)
        return str(filepath)
