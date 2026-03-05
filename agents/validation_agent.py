"""Validation Agent — Checks specs and scripts for manufacturability and correctness."""

import json
import logging
from pathlib import Path

from agents.base_agent import BaseAgent

logger = logging.getLogger("augm3nt")

# Manufacturing constraints
CONSTRAINTS = {
    "min_wall_thickness_mm": 0.6,
    "recommended_wall_thickness_mm": 0.8,
    "min_wire_diameter_mm": 0.8,
    "min_prong_section_mm": 0.8,
    "bezel_wall_min_mm": 0.3,
    "bezel_wall_standard_mm": 0.5,
    "bearing_depth_range_mm": (0.2, 0.4),
    "stone_clearance_range_mm": (0.05, 0.15),
    "max_unsupported_span_mm": 15.0,
    "shrinkage_factor_range": (1.03, 1.06),
}


class ValidationAgent(BaseAgent):
    """Validates jewelry specs against manufacturing constraints and structural rules."""

    AGENT_NAME = "validation"

    def run(self, *, spec_result: dict) -> dict:
        """
        Validate a CAD specification for manufacturability and completeness.

        Args:
            spec_result: Output from SpecAgent.run()

        Returns:
            Dict with validation results including issues list.
        """
        spec = spec_result.get("spec", {})
        if spec.get("parse_error"):
            return {"valid": False, "issues": [{"severity": "error", "message": "Spec has parse errors"}]}

        issues = []
        issues.extend(self._check_schema_completeness(spec))
        issues.extend(self._check_dimensions(spec))
        issues.extend(self._check_dependencies(spec))
        issues.extend(self._check_manufacturing(spec))

        # Also use LLM for deeper structural review
        llm_issues = self._llm_review(spec)
        issues.extend(llm_issues)

        errors = [i for i in issues if i["severity"] == "error"]
        warnings = [i for i in issues if i["severity"] == "warning"]
        infos = [i for i in issues if i["severity"] == "info"]

        self._log("validation_complete", {
            "errors": len(errors), "warnings": len(warnings), "infos": len(infos)
        })

        return {
            "valid": len(errors) == 0,
            "issues": issues,
            "summary": {
                "errors": len(errors),
                "warnings": len(warnings),
                "infos": len(infos),
                "total_components": len(spec.get("components", [])),
                "total_steps": len(spec.get("construction_sequence", [])),
            },
        }

    def _check_schema_completeness(self, spec: dict) -> list[dict]:
        """Check that all required schema sections are present."""
        issues = []
        required_sections = ["metadata", "overview", "components", "construction_sequence"]
        for section in required_sections:
            if section not in spec:
                issues.append({
                    "severity": "error",
                    "component_id": None,
                    "message": f"Missing required section: {section}",
                })

        if "components" in spec:
            for comp in spec["components"]:
                if "component_id" not in comp:
                    issues.append({
                        "severity": "error",
                        "component_id": None,
                        "message": f"Component missing component_id: {comp.get('name', 'unknown')}",
                    })

        return issues

    def _check_dimensions(self, spec: dict) -> list[dict]:
        """Check dimensions against manufacturing constraints."""
        issues = []
        for comp in spec.get("components", []):
            dims = comp.get("dimensions", {})
            profile = comp.get("profile", {})
            comp_id = comp.get("component_id", "unknown")

            # Check wall thickness
            for key in ["wall_thickness_mm", "thickness_mm"]:
                val = dims.get(key) or profile.get(key)
                if val is not None:
                    if val < CONSTRAINTS["min_wall_thickness_mm"]:
                        issues.append({
                            "severity": "error",
                            "component_id": comp_id,
                            "message": f"Wall thickness {val}mm below minimum {CONSTRAINTS['min_wall_thickness_mm']}mm",
                        })
                    elif val < CONSTRAINTS["recommended_wall_thickness_mm"]:
                        issues.append({
                            "severity": "warning",
                            "component_id": comp_id,
                            "message": f"Wall thickness {val}mm below recommended {CONSTRAINTS['recommended_wall_thickness_mm']}mm",
                        })

            # Check widths for very small features
            width = dims.get("width_mm") or profile.get("width_mm")
            if width is not None and width < 0.5:
                issues.append({
                    "severity": "warning",
                    "component_id": comp_id,
                    "message": f"Very narrow feature: {width}mm width may not cast reliably",
                })

        return issues

    def _check_dependencies(self, spec: dict) -> list[dict]:
        """Validate component dependency graph."""
        issues = []
        comp_ids = {c["component_id"] for c in spec.get("components", []) if "component_id" in c}

        for comp in spec.get("components", []):
            deps = comp.get("depends_on", [])
            comp_id = comp.get("component_id", "unknown")
            for dep in deps:
                if dep not in comp_ids:
                    issues.append({
                        "severity": "error",
                        "component_id": comp_id,
                        "message": f"Dependency '{dep}' not found in component list",
                    })
                if dep == comp_id:
                    issues.append({
                        "severity": "error",
                        "component_id": comp_id,
                        "message": "Component depends on itself (circular dependency)",
                    })

        # Check construction sequence references valid component_ids
        for step in spec.get("construction_sequence", []):
            for ref_id in step.get("component_ids", []):
                if ref_id not in comp_ids:
                    issues.append({
                        "severity": "warning",
                        "component_id": ref_id,
                        "message": f"Construction step '{step.get('step_id')}' references unknown component '{ref_id}'",
                    })

        return issues

    def _check_manufacturing(self, spec: dict) -> list[dict]:
        """Check manufacturing feasibility."""
        issues = []
        for stone in spec.get("stones", []):
            stone_id = stone.get("stone_id", "unknown")
            dims = stone.get("dimensions", {})

            # Stones with no dimensions are suspicious
            if not dims.get("length_mm") and not dims.get("width_mm"):
                issues.append({
                    "severity": "warning",
                    "component_id": stone_id,
                    "message": "Stone has no dimensions specified — may cause setting issues",
                })

        return issues

    def _llm_review(self, spec: dict) -> list[dict]:
        """Use LLM for deeper structural and design review."""
        prompt = (
            "Review this jewelry CAD specification for structural issues, design problems, "
            "and manufacturing concerns that rule-based checks might miss.\n\n"
            f"{json.dumps(spec, indent=2)}\n\n"
            "Output a JSON array of issues, each with: "
            '{"severity": "error|warning|info", "component_id": "...|null", "message": "..."}\n'
            "Only report genuine concerns. Output [] if no issues found. Output valid JSON only."
        )

        try:
            raw = self._call_llm(
                "You are a jewelry manufacturing QA expert. Review CAD specs for issues.",
                prompt,
                max_tokens=4096,
            )
            llm_issues = self._extract_json(raw)
            if isinstance(llm_issues, list):
                return llm_issues
        except Exception as e:
            logger.warning("[validation] LLM review failed: %s", e)

        return []
