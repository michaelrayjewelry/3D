#!/bin/bash
# ============================================================
# AUGM3NT Jewelry CAD Agent — Claude Code Project Bootstrap
# ============================================================
# Run this script to set up a Claude Code project with full
# context from the jewelry image-to-CAD analysis conversation.
#
# Usage:
#   chmod +x setup_jewelry_cad_project.sh
#   ./setup_jewelry_cad_project.sh
#   cd jewelry-cad-agent
#   claude
# ============================================================

set -e

PROJECT_DIR="jewelry-cad-agent"
echo "🔧 Creating project directory: $PROJECT_DIR"
mkdir -p "$PROJECT_DIR"
cd "$PROJECT_DIR"

# --- Directory Structure ---
mkdir -p .claude/commands
mkdir -p schemas
mkdir -p analyses
mkdir -p scripts/rhino
mkdir -p scripts/grasshopper
mkdir -p reference_images
mkdir -p docs

# ============================================================
# CLAUDE.md — This is the persistent memory file that Claude
# Code reads at the start of every session. It contains all
# the domain knowledge from our conversation.
# ============================================================
cat > CLAUDE.md << 'CLAUDE_EOF'
# AUGM3NT Jewelry CAD Agent

## Project Purpose

This project builds an AI agent pipeline that:
1. Accepts a reference image of a jewelry piece
2. Performs visual decomposition and dimensional analysis
3. Outputs a structured JSON specification (conforming to our schema)
4. Translates that spec into executable CAD commands for Rhino 3D
5. Optionally drives Rhino/Grasshopper directly via RhinoMCP or Hops

The owner is Michael Ray, jewelry designer and founder of AUGM3NT (ZipJeweler.com, CryptoJeweler.io, MichaelRayJewelry.com, AU3X).

## Architecture Overview

```
Reference Image
      │
      ▼
┌─────────────────┐
│  Vision Agent    │  Analyzes image, segments components,
│  (Claude/GPT-V)  │  extracts proportions, identifies style
└────────┬────────┘
         │ Visual decomposition
         ▼
┌─────────────────┐
│  Spec Agent      │  Maps observations to dimensional spec,
│  (Jewelry LLM)   │  selects construction strategy, outputs
│                   │  JSON conforming to jewelry_cad_schema.json
└────────┬────────┘
         │ Structured JSON
         ▼
┌─────────────────┐
│  CAD Agent       │  Translates JSON spec into ordered
│  (Rhino bridge)  │  Rhino commands / RhinoScript / GHPython
└────────┬────────┘
         │ Commands
         ▼
┌─────────────────┐
│  Rhino 3D        │  Executes via:
│  (Grasshopper)   │  - RhinoMCP (Claude ↔ Rhino socket bridge)
│                   │  - Hops (Grasshopper ↔ Flask API)
│                   │  - Direct RhinoScript execution
└────────┬────────┘
         │ 3D Model
         ▼
┌─────────────────┐
│  Validation      │  Wall thickness, stone fit, castability,
│  Agent           │  weight estimate, naked edge check
└─────────────────┘
```

## Key Files

- `schemas/jewelry_cad_schema.json` — The master JSON schema defining the contract between agents
- `analyses/*.json` — Completed ring/jewelry analyses (filled-in schema instances)
- `scripts/rhino/*.py` — RhinoScript/RhinoCommon Python scripts for Rhino execution
- `scripts/grasshopper/*.py` — GHPython components for Grasshopper
- `.claude/commands/` — Custom slash commands for common workflows

## Jewelry CAD Domain Knowledge

### Ring Size Reference
| US Size | Inner Diameter (mm) | Circumference (mm) |
|---------|--------------------|--------------------|
| 5       | 15.70              | 49.32              |
| 6       | 16.51              | 51.87              |
| 7       | 17.35              | 54.51              |
| 8       | 18.19              | 57.15              |
| 9       | 18.89              | 59.34              |

### Standard Stone Dimensions (Oval Brilliant)
| Carat Weight | Length×Width (mm) | Depth (mm) |
|-------------|-------------------|------------|
| 0.50        | 6.0 × 4.0        | 2.6        |
| 0.75        | 7.0 × 5.0        | 3.3        |
| 1.00        | 7.7 × 5.7        | 3.6        |
| 1.25        | 8.0 × 6.0        | 3.9        |
| 1.50        | 8.5 × 6.5        | 4.1        |
| 2.00        | 9.0 × 7.0        | 4.4        |

### Metal Densities (g/mm³)
- 10k Yellow Gold: 0.01164
- 14k Yellow Gold: 0.01301
- 14k White Gold: 0.01293
- 18k Yellow Gold: 0.01532
- 18k White Gold: 0.01593
- Platinum 950: 0.02041
- Sterling Silver: 0.01034

### Manufacturing Minimums (Lost Wax Casting)
- Minimum wall thickness: 0.6mm (0.8mm recommended)
- Minimum wire diameter: 0.8mm
- Minimum prong cross-section: 0.8mm × 0.8mm
- Bezel wall thickness: 0.3mm minimum, 0.5mm standard
- Bearing cut depth: 0.2–0.4mm
- Stone clearance in setting: 0.05–0.15mm per side
- Shrinkage factor: typically 1.03–1.06 (alloy dependent)
- Maximum unsupported span: ~15mm before structural concern

### Cross-Section Profile Types
- **Round**: Wire/tube rings. Profile is a circle.
- **Half-Round**: Domed exterior, flat interior. Classic comfort band.
- **D-Shape**: Like half-round but with more height.
- **Comfort Fit**: Interior has a gentle dome for finger comfort.
- **Flat**: Rectangular cross-section, sharp edges.
- **Knife Edge**: Triangular, pointed crown.
- **Rounded Rectangle / Cushion**: Rectangular with filleted corners. Common in modern designs.
- **Euro Shank**: Squared bottom, rounded top.

### Rhino CAD Construction Strategies

#### Build-Flat-Then-Flow (Preferred for complex ring shanks)
1. Create ring rail circle (inner diameter)
2. Extrude ring rail to create cylinder surface
3. UnrollSrf to get flat reference rectangle
4. Design all shank curves in flat layout space
5. Sweep profiles along flat curves
6. FlowAlongSrf from flat reference → ring cylinder
7. Build bezel/setting separately at ring apex
8. BlendSrf to join shank to setting
9. BooleanUnion final assembly

#### Build-Half-Then-Mirror (For bilaterally symmetric pieces)
1. Model one half of the design
2. Mirror across symmetry axis
3. Join halves

#### Direct Build on Ring (For simple bands)
1. Create ring rail circle
2. Create profile at start point
3. Sweep1 around ring rail
4. Done — single operation

### Common Rhino Commands for Jewelry
- `Circle` — Ring rail
- `Ellipse` — Stone outlines, bezel curves
- `Rectangle` + `FilletCorners` — Shank profiles
- `InterpCrv` — Freeform curves (split shank paths)
- `Sweep1` — Profile along one rail
- `Sweep2` — Profile along two rails
- `Loft` — Surface between multiple profiles
- `ExtrudeCrv` — Bezel walls, straight extrusions
- `FlowAlongSrf` — Flat-to-ring transformation
- `OffsetCrv` — Bezel inner from outer
- `BlendSrf` — G2-continuous surface transitions
- `BooleanUnion` — Join solids
- `BooleanDifference` — Stone cavities, gallery openings
- `FilletEdge` — Micro-fillets for realism/castability
- `Check` — Geometry validation
- `ShowEdges` — Find naked edges
- `EMap` — Zebra stripe analysis for surface quality
- `Volume` — Metal weight calculation

### Integration Tools Available
- **RhinoMCP** (REER, Inc.): Claude ↔ Rhino via MCP protocol. Socket on port 9876 (Rhino), HTTP on port 9999 (Grasshopper).
- **GH_mcp_server** (CMU): Claude Desktop ↔ Grasshopper, generates GHPython.
- **Raven**: Grasshopper-native AI copilot. Generates native GH node graphs from text/images. Supports 928+ plugins including Peacock.
- **Ant**: Surgical GH definition editor — modifies existing definitions.
- **Swiftlet**: REST API connections inside Grasshopper canvas.
- **Hops**: Grasshopper ↔ external Python functions via Flask HTTP server.
- **Peacock GH Plugin**: Jewelry-specific components (bezel, prong, channel, pave settings, gem models).
- **Zoo Text-to-CAD API**: Text prompt → STEP/GLTF geometry via ML. Python/TS/Go/Rust clients.
- **Rhino.Compute**: Headless Grasshopper evaluation server.
- **ShapeDiver**: Cloud-hosted Grasshopper definitions with web API.

## Code Conventions
- Python 3.10+ for all scripts
- RhinoScriptSyntax (`import rhinoscriptsyntax as rs`) for simple Rhino operations
- RhinoCommon (`import Rhino.Geometry as rg`) for complex geometry operations
- GHPython for Grasshopper components
- JSON for all data exchange between agents
- All dimensions in millimeters unless explicitly stated
- Ring orientation: XY plane, 12 o'clock = +Y, Z = up from finger

## Current Status
- [x] Schema v1.0 defined (`schemas/jewelry_cad_schema.json`)
- [x] First analysis complete: split-shank bezel oval ring
- [ ] RhinoScript generator (JSON spec → .py script)
- [ ] GHPython generator (JSON spec → GH components)
- [ ] Vision agent prompt engineering
- [ ] RhinoMCP integration testing
- [ ] Validation agent implementation
- [ ] End-to-end pipeline test
CLAUDE_EOF

echo "✅ Created CLAUDE.md"

# ============================================================
# Custom Slash Commands
# ============================================================

# /analyze-ring — Analyze a ring image
cat > .claude/commands/analyze-ring.md << 'CMD_EOF'
Analyze the provided ring image and produce a complete JSON specification conforming to `schemas/jewelry_cad_schema.json`.

Follow this workflow:
1. **Visual Decomposition**: Identify all discrete components (shank, setting, rails, transitions, stones, decorative elements)
2. **Dimensional Extraction**: Using any known dimensions as anchors, derive all measurements via proportional analysis
3. **Construction Strategy**: For each component, determine the optimal Rhino CAD build approach (build-flat-then-flow, direct build, mirror, etc.)
4. **Command Mapping**: Map each construction step to specific Rhino commands with exact parameters
5. **Validation Planning**: Define the QA checks for geometry integrity, manufacturability, and stone fit

Output the complete analysis as a JSON file saved to `analyses/` with a descriptive filename.

Reference the schema at `schemas/jewelry_cad_schema.json` for the required structure.
Reference `CLAUDE.md` for jewelry domain knowledge (ring sizes, stone dimensions, metal densities, manufacturing minimums).
CMD_EOF

# /generate-rhinoscript — Convert analysis JSON to executable RhinoScript
cat > .claude/commands/generate-rhinoscript.md << 'CMD_EOF'
Read the specified analysis JSON file from `analyses/` and generate an executable RhinoScriptSyntax Python script that will build the jewelry piece in Rhino 3D.

The script should:
1. Follow the construction_sequence phases in order
2. Use `rhinoscriptsyntax` (rs) for all operations
3. Include clear comments referencing the step_id from the analysis
4. Add verification checks after critical steps (naked edges, measurements)
5. Group geometry onto named layers (e.g., "Shank", "Bezel", "Stone", "Construction_Curves")
6. Handle errors gracefully (failed booleans, etc.)
7. Print a summary at the end (object count, total volume, estimated weight)

Save the script to `scripts/rhino/` with a matching filename.
CMD_EOF

# /generate-ghpython — Convert analysis JSON to GHPython components
cat > .claude/commands/generate-ghpython.md << 'CMD_EOF'
Read the specified analysis JSON file from `analyses/` and generate GHPython code for building the piece in Grasshopper.

For each construction phase, create a separate GHPython script component with:
- Clear input/output parameter definitions
- RhinoCommon (Rhino.Geometry) operations
- Peacock plugin integration where applicable (bezel settings, gem models)
- Type hints and docstrings

Also generate a Grasshopper definition description (component placement guide) so a user could wire the components together.

Save scripts to `scripts/grasshopper/`.
CMD_EOF

# /validate-spec — Check a JSON analysis against the schema
cat > .claude/commands/validate-spec.md << 'CMD_EOF'
Validate the specified JSON analysis file against `schemas/jewelry_cad_schema.json`.

Check for:
1. Schema conformance (all required fields present, correct types)
2. Dimensional consistency (do derived dimensions match their stated derivation methods?)
3. Construction sequence completeness (does every component have a build path?)
4. Dependency graph validity (no circular dependencies, all referenced component_ids exist)
5. Manufacturing feasibility (wall thicknesses above minimums, stone clearances in range)
6. Proportional reasonableness (are ratios within typical jewelry design ranges?)

Report any issues found with severity levels: ERROR (blocks manufacturing), WARNING (may cause problems), INFO (suggestion for improvement).
CMD_EOF

# /estimate-weight — Quick metal weight calculator
cat > .claude/commands/estimate-weight.md << 'CMD_EOF'
Calculate the estimated metal weight for a jewelry piece.

Ask for or use the provided:
- Approximate volume in mm³ (or help estimate from dimensions)
- Metal type and karat/purity
- Whether to account for casting shrinkage

Use the metal density table from CLAUDE.md. Show the calculation and provide weight in grams and pennyweight (dwt). 1 dwt = 1.555g.
CMD_EOF

echo "✅ Created custom slash commands"

# ============================================================
# Copy schema and analysis files (placeholders if not present)
# ============================================================

echo "📋 Place your schema and analysis JSON files:"
echo "   → schemas/jewelry_cad_schema.json"
echo "   → analyses/split_shank_bezel_ring_analysis.json"
echo ""
echo "   If you downloaded them from the Claude.ai conversation,"
echo "   copy them into these directories now."

# Create placeholder README
cat > README.md << 'README_EOF'
# AUGM3NT Jewelry CAD Agent

AI-powered pipeline for converting jewelry reference images into production-ready CAD models.

## Quick Start

```bash
# Install Claude Code (if not already installed)
# See: https://docs.claude.com/en/docs/claude-code

# Start Claude Code in this project
cd jewelry-cad-agent
claude

# Analyze a ring image
> /analyze-ring @reference_images/my_ring.png

# Generate Rhino build script from analysis
> /generate-rhinoscript @analyses/my_ring_analysis.json

# Validate an analysis spec
> /validate-spec @analyses/my_ring_analysis.json
```

## Project Structure

```
jewelry-cad-agent/
├── CLAUDE.md                  # Project memory (domain knowledge, architecture)
├── .claude/
│   └── commands/              # Custom slash commands
│       ├── analyze-ring.md
│       ├── generate-rhinoscript.md
│       ├── generate-ghpython.md
│       ├── validate-spec.md
│       └── estimate-weight.md
├── schemas/
│   └── jewelry_cad_schema.json   # Master JSON schema
├── analyses/                     # Completed analysis specs
├── scripts/
│   ├── rhino/                    # RhinoScript Python output
│   └── grasshopper/              # GHPython component output
├── reference_images/             # Source images for analysis
└── docs/                         # Additional documentation
```

## Integration Options

| Method | Best For | Setup |
|--------|----------|-------|
| RhinoMCP | Direct Claude ↔ Rhino control | `pip install rhinomcp` + Rhino plugin |
| Raven | AI copilot inside Grasshopper | Install via Rhino Package Manager |
| Hops + Flask | Custom Python ↔ Grasshopper bridge | Flask server + Hops GH component |
| Zoo Text-to-CAD | Quick concept generation | `pip install kittycad` + API key |
| Rhino.Compute | Headless GH evaluation | Windows server + Rhino license |

## Schema Version

Current: v1.0.0 (`schemas/jewelry_cad_schema.json`)
README_EOF

echo "✅ Created README.md"

# ============================================================
# Summary
# ============================================================
echo ""
echo "============================================================"
echo "  ✅ Project scaffolded: $PROJECT_DIR/"
echo "============================================================"
echo ""
echo "  Next steps:"
echo ""
echo "  1. Copy your files into the project:"
echo "     cp jewelry_cad_schema.json $PROJECT_DIR/schemas/"
echo "     cp split_shank_bezel_ring_analysis.json $PROJECT_DIR/analyses/"
echo ""
echo "  2. Start Claude Code:"
echo "     cd $PROJECT_DIR"
echo "     claude"
echo ""
echo "  3. Claude will automatically read CLAUDE.md and have full"
echo "     context about the jewelry CAD agent architecture."
echo ""
echo "  4. Try these commands:"
echo "     /analyze-ring      — Analyze a new ring image"
echo "     /generate-rhinoscript — Generate Rhino build script"
echo "     /generate-ghpython — Generate Grasshopper components"
echo "     /validate-spec     — Validate an analysis JSON"
echo "     /estimate-weight   — Calculate metal weight"
echo ""
echo "  5. Reference files with @:"
echo "     > Read @schemas/jewelry_cad_schema.json and explain the"
echo "       component structure"
echo ""
echo "============================================================"
