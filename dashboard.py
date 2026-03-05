"""
AUGM3NT Web Dashboard — Browser interface for the jewelry CAD pipeline.

Provides:
- Image upload and pipeline execution
- Live progress tracking
- Spec viewer/editor
- Validation results display
- Script preview and download
"""

import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, render_template, request, jsonify, send_file

from pipeline import Pipeline
from agents.spec_agent import METAL_DENSITIES, RING_SIZES

logger = logging.getLogger("augm3nt")

UPLOAD_DIR = Path("reference_images")
UPLOAD_DIR.mkdir(exist_ok=True)


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024  # 32MB max upload
    pipeline = Pipeline(config)

    @app.route("/")
    def index():
        return render_template("index.html",
                               metals=METAL_DENSITIES,
                               ring_sizes=sorted(RING_SIZES.keys()))

    @app.route("/api/run", methods=["POST"])
    def api_run():
        """Run the full pipeline on an uploaded image."""
        if "image" not in request.files:
            return jsonify({"error": "No image uploaded"}), 400

        image = request.files["image"]
        if not image.filename:
            return jsonify({"error": "Empty filename"}), 400

        # Save uploaded image
        safe_name = Path(image.filename).name
        image_path = UPLOAD_DIR / safe_name
        image.save(str(image_path))

        ring_size = float(request.form.get("ring_size", 7))
        metal = request.form.get("metal", "14k_yellow_gold")
        output_format = request.form.get("format", "rhinoscript")
        context = request.form.get("context", "")

        result = pipeline.run_full(
            image_path=str(image_path),
            ring_size=ring_size,
            metal=metal,
            output_format=output_format,
            context=context,
        )

        return jsonify(result)

    @app.route("/api/from-spec", methods=["POST"])
    def api_from_spec():
        """Generate CAD from an uploaded or existing spec."""
        if "spec_file" in request.files:
            spec_file = request.files["spec_file"]
            spec_data = json.load(spec_file)
            # Save temporarily
            tmp = tempfile.NamedTemporaryFile(suffix=".json", dir="analyses", delete=False)
            json.dump(spec_data, tmp)
            tmp.close()
            spec_path = tmp.name
        elif "spec_path" in request.form:
            spec_path = request.form["spec_path"]
        else:
            return jsonify({"error": "No spec provided"}), 400

        output_format = request.form.get("format", "rhinoscript")
        result = pipeline.run_from_spec(spec_path=spec_path, output_format=output_format)
        return jsonify(result)

    @app.route("/api/validate", methods=["POST"])
    def api_validate():
        """Validate spec JSON."""
        if "spec_file" in request.files:
            spec = json.load(request.files["spec_file"])
        elif request.is_json:
            spec = request.get_json()
        else:
            return jsonify({"error": "No spec provided"}), 400

        result = pipeline.validator.run(spec_result={"spec": spec})
        return jsonify(result)

    @app.route("/api/specs")
    def api_list_specs():
        """List available spec files."""
        analyses_dir = Path("analyses")
        specs = []
        if analyses_dir.exists():
            for f in sorted(analyses_dir.glob("*.json")):
                if "report" not in f.name:
                    try:
                        data = json.loads(f.read_text())
                        specs.append({
                            "filename": f.name,
                            "path": str(f),
                            "spec_id": data.get("metadata", {}).get("spec_id", f.stem),
                            "piece_type": data.get("overview", {}).get("piece_type", "unknown"),
                        })
                    except (json.JSONDecodeError, KeyError):
                        pass
        return jsonify(specs)

    @app.route("/api/scripts")
    def api_list_scripts():
        """List generated scripts."""
        scripts = []
        for folder in ["scripts/rhino", "scripts/grasshopper"]:
            d = Path(folder)
            if d.exists():
                for f in sorted(d.glob("*.py")):
                    scripts.append({
                        "filename": f.name,
                        "path": str(f),
                        "type": "rhinoscript" if "rhino" in folder else "ghpython",
                        "size_kb": f.stat().st_size / 1024,
                    })
        return jsonify(scripts)

    @app.route("/api/download/<path:filepath>")
    def api_download(filepath):
        """Download a generated file."""
        p = Path(filepath)
        if p.exists() and p.is_file():
            return send_file(str(p.resolve()), as_attachment=True)
        return jsonify({"error": "File not found"}), 404

    @app.route("/api/metals")
    def api_metals():
        return jsonify(METAL_DENSITIES)

    @app.route("/api/ring-sizes")
    def api_ring_sizes():
        return jsonify({str(k): {"diameter_mm": v[0], "circumference_mm": v[1]}
                        for k, v in RING_SIZES.items()})

    return app
