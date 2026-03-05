"""Vision Agent — Analyzes jewelry reference images and extracts visual decomposition."""

import json
import logging
from pathlib import Path

from agents.base_agent import BaseAgent

logger = logging.getLogger("augm3nt")

VISION_SYSTEM_PROMPT = """\
You are an expert jewelry designer and CAD modeler with 20+ years of experience.
You analyze reference images of jewelry pieces and produce detailed visual decompositions.

Your analysis must identify:
1. **Component Inventory** — Every discrete part: shank, setting, bezels, prongs, rails, \
   gallery, bridge, decorative elements, accent stones
2. **Proportional Analysis** — Relative sizes of all components, using any known dimension \
   as an anchor (e.g., a standard stone size or ring width)
3. **Profile Descriptions** — Cross-section shapes at key points (shank bottom, shank sides, \
   near setting, at setting)
4. **Style Classification** — Vintage, modern, art deco, nature-inspired, geometric, etc.
5. **Construction Notes** — How a CAD modeler would approach building this (split shank flow, \
   direct sweep, mirror strategy, etc.)
6. **Stone Identification** — Approximate cut, carat, setting type for each visible stone
7. **Surface Details** — Texture, milgrain, engraving, brushed/polished finish

Output your analysis as valid JSON with this structure:
{
  "image_observations": {
    "overall_description": "...",
    "style_classification": ["..."],
    "estimated_complexity": "low|medium|high|very_high"
  },
  "components_identified": [
    {
      "component_id": "comp_001",
      "name": "...",
      "type": "shank|setting|bezel|prong|gallery|bridge|rail|accent|decorative|structural",
      "visual_description": "...",
      "estimated_proportions": { "width_ratio": 0.0, "height_ratio": 0.0 },
      "construction_notes": "..."
    }
  ],
  "stones_identified": [
    {
      "stone_id": "stone_001",
      "position": "center|side|accent|halo",
      "estimated_cut": "...",
      "estimated_carat": 0.0,
      "setting_type": "bezel|prong|channel|pave|flush|tension|bar",
      "notes": "..."
    }
  ],
  "dimensional_anchors": [
    { "reference": "...", "known_value_mm": 0.0, "source": "standard|user_provided|estimated" }
  ],
  "recommended_construction_strategy": "build_flat_then_flow|build_half_then_mirror|direct_build_on_ring|hybrid",
  "construction_rationale": "..."
}

Be precise and thorough. Every observation should be grounded in what you can see in the image.
"""


class VisionAgent(BaseAgent):
    """Analyzes jewelry reference images using Claude Vision."""

    AGENT_NAME = "vision"

    def run(self, *, image_path: str, context: str = "", ring_size: float | None = None) -> dict:
        """
        Analyze a jewelry image and return a structured visual decomposition.

        Args:
            image_path: Path to the reference image file.
            context: Optional additional context (e.g., "This is a split-shank oval ring").
            ring_size: Optional US ring size to use as dimensional anchor.
        """
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"Image not found: {image_path}")

        prompt_parts = ["Analyze this jewelry piece image and produce your JSON decomposition."]
        if context:
            prompt_parts.append(f"\nAdditional context from the user: {context}")
        if ring_size:
            prompt_parts.append(
                f"\nThe target ring size is US {ring_size}. Use the corresponding inner diameter "
                f"as a dimensional anchor for proportional analysis."
            )

        text_prompt = "\n".join(prompt_parts)
        self._log("vision_start", {"image": image_path})

        raw = self._call_llm_with_image(VISION_SYSTEM_PROMPT, str(path), text_prompt, max_tokens=8192)

        try:
            analysis = self._extract_json(raw)
        except json.JSONDecodeError:
            logger.warning("[vision] Failed to parse JSON, returning raw text")
            analysis = {"raw_response": raw, "parse_error": True}

        self._log("vision_complete", {"components_found": len(analysis.get("components_identified", []))})
        return {"vision_analysis": analysis, "source_image": str(path)}
