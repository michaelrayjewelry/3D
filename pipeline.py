"""
AUGM3NT Unified Pipeline — Connects Vision, Spec, CAD, and Validation agents
into a single end-to-end workflow: Image → Analysis → Spec → CAD Script → Validation.
"""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from agents.vision_agent import VisionAgent
from agents.spec_agent import SpecAgent
from agents.cad_agent import CADAgent
from agents.validation_agent import ValidationAgent

logger = logging.getLogger("augm3nt")


class Pipeline:
    """
    Unified pipeline orchestrating the full jewelry image-to-CAD workflow.

    Stages:
        1. Vision  — Analyze reference image, extract components and proportions
        2. Spec    — Convert visual analysis into dimensional CAD specification
        3. CAD     — Generate executable Rhino scripts (RhinoScript or GHPython)
        4. Validate — Check spec and scripts for manufacturing feasibility

    Each stage can be run independently or as part of the full pipeline.
    """

    def __init__(self, config: dict | None = None):
        self.config = config or {}
        self.vision = VisionAgent(self.config)
        self.spec = SpecAgent(self.config)
        self.cad = CADAgent(self.config)
        self.validator = ValidationAgent(self.config)
        self.run_history: list[dict] = []

    def run_full(
        self,
        image_path: str,
        *,
        ring_size: float = 7,
        metal: str = "14k_yellow_gold",
        output_format: str = "rhinoscript",
        context: str = "",
        user_overrides: dict | None = None,
        save_outputs: bool = True,
    ) -> dict:
        """
        Execute the complete pipeline: Image → Vision → Spec → CAD → Validation.

        Args:
            image_path: Path to jewelry reference image.
            ring_size: US ring size (default 7).
            metal: Metal type key (e.g., "14k_yellow_gold").
            output_format: "rhinoscript" or "ghpython".
            context: Optional text context about the piece.
            user_overrides: Optional dimension overrides.
            save_outputs: Whether to save intermediate files to disk.

        Returns:
            Complete pipeline result dict with all stage outputs.
        """
        run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        result = {
            "run_id": run_id,
            "image": image_path,
            "stages": {},
            "status": "running",
        }

        try:
            # Stage 1: Vision
            logger.info("=" * 60)
            logger.info("STAGE 1: Vision Analysis")
            logger.info("=" * 60)
            vision_result = self.vision.run(
                image_path=image_path, context=context, ring_size=ring_size
            )
            result["stages"]["vision"] = vision_result
            logger.info("Vision complete — %d components identified",
                        len(vision_result.get("vision_analysis", {}).get("components_identified", [])))

            # Stage 2: Specification
            logger.info("=" * 60)
            logger.info("STAGE 2: Specification Generation")
            logger.info("=" * 60)
            spec_result = self.spec.run(
                vision_result=vision_result,
                ring_size=ring_size,
                metal=metal,
                user_overrides=user_overrides,
            )
            result["stages"]["spec"] = spec_result

            if save_outputs and not spec_result.get("spec", {}).get("parse_error"):
                spec_path = self.spec.save_spec(spec_result)
                result["saved_files"] = result.get("saved_files", [])
                result["saved_files"].append(spec_path)
                logger.info("Spec saved to %s", spec_path)

            # Stage 3: CAD Generation
            logger.info("=" * 60)
            logger.info("STAGE 3: CAD Script Generation (%s)", output_format)
            logger.info("=" * 60)
            cad_result = self.cad.run(spec_result=spec_result, output_format=output_format)
            result["stages"]["cad"] = {
                "format": cad_result["format"],
                "script_preview": (cad_result.get("script", "")[:500] + "..."
                                   if output_format == "rhinoscript"
                                   else f"{len(cad_result.get('components', []))} GHPython components"),
            }

            if save_outputs:
                script_paths = self.cad.save_scripts(cad_result)
                result["saved_files"] = result.get("saved_files", [])
                result["saved_files"].extend(script_paths)
                logger.info("Scripts saved: %s", script_paths)

            # Stage 4: Validation
            logger.info("=" * 60)
            logger.info("STAGE 4: Validation")
            logger.info("=" * 60)
            validation_result = self.validator.run(spec_result=spec_result)
            result["stages"]["validation"] = validation_result
            logger.info("Validation: %s — %d errors, %d warnings, %d info",
                        "PASS" if validation_result["valid"] else "FAIL",
                        validation_result["summary"]["errors"],
                        validation_result["summary"]["warnings"],
                        validation_result["summary"]["infos"])

            result["status"] = "complete" if validation_result["valid"] else "complete_with_issues"

        except FileNotFoundError as e:
            result["status"] = "error"
            result["error"] = str(e)
            logger.error("Pipeline error: %s", e)
        except Exception as e:
            result["status"] = "error"
            result["error"] = str(e)
            logger.exception("Pipeline error")

        # Collect agent logs
        result["agent_logs"] = (
            self.vision.run_log + self.spec.run_log +
            self.cad.run_log + self.validator.run_log
        )

        self.run_history.append(result)

        if save_outputs:
            self._save_run_report(result, run_id)

        return result

    def run_from_spec(
        self,
        spec_path: str,
        *,
        output_format: str = "rhinoscript",
        save_outputs: bool = True,
    ) -> dict:
        """
        Run CAD generation + validation from an existing spec JSON file.
        Skips vision and spec stages.
        """
        with open(spec_path) as f:
            spec = json.load(f)

        spec_result = {"spec": spec, "source_image": spec.get("metadata", {}).get("source_image", "unknown")}

        cad_result = self.cad.run(spec_result=spec_result, output_format=output_format)
        validation_result = self.validator.run(spec_result=spec_result)

        result = {
            "stages": {
                "cad": {"format": cad_result["format"]},
                "validation": validation_result,
            },
            "status": "complete" if validation_result["valid"] else "complete_with_issues",
        }

        if save_outputs:
            script_paths = self.cad.save_scripts(cad_result)
            result["saved_files"] = script_paths

        return result

    def validate_spec_file(self, spec_path: str) -> dict:
        """Validate an existing spec JSON file without generating CAD output."""
        with open(spec_path) as f:
            spec = json.load(f)
        return self.validator.run(spec_result={"spec": spec})

    def _save_run_report(self, result: dict, run_id: str):
        """Save a pipeline run report to the analyses directory."""
        report_dir = Path("analyses")
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / f"run_{run_id}_report.json"

        # Make a serializable copy (trim large script content)
        report = json.loads(json.dumps(result, default=str))
        with open(report_path, "w") as f:
            json.dump(report, f, indent=2)
        logger.info("Run report saved to %s", report_path)
