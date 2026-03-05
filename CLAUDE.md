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
      |
      v
+-------------------+
|  Vision Agent      |  Analyzes image, segments components,
|  (Claude Vision)   |  extracts proportions, identifies style
+--------+----------+
         | Visual decomposition (JSON)
         v
+-------------------+
|  Spec Agent        |  Maps observations to dimensional spec,
|  (Claude)          |  selects construction strategy, outputs
|                    |  JSON conforming to jewelry_cad_schema.json
+--------+----------+
         | Structured JSON spec
         v
+-------------------+
|  CAD Agent         |  Translates JSON spec into ordered
|  (Claude)          |  Rhino commands / RhinoScript / GHPython
+--------+----------+
         | Scripts
         v
+-------------------+
|  Rhino 3D          |  Executes via:
|  (Grasshopper)     |  - RhinoMCP (Claude <-> Rhino socket bridge)
|                    |  - Hops (Grasshopper <-> Flask API)
|                    |  - Direct RhinoScript execution
+--------+----------+
         | 3D Model
         v
+-------------------+
|  Validation        |  Wall thickness, stone fit, castability,
|  Agent             |  weight estimate, naked edge check
+-------------------+
```

## Key Files

- `pipeline.py` — Unified pipeline connecting all agents end-to-end
- `cli.py` — Command-line interface for running the pipeline
- `dashboard.py` — Flask web dashboard for browser-based interaction
- `agents/` — Individual agent modules (vision, spec, cad, validation, rhino_bridge)
- `schemas/jewelry_cad_schema.json` — The master JSON schema defining the contract between agents
- `analyses/*.json` — Completed ring/jewelry analyses (filled-in schema instances)
- `scripts/rhino/*.py` — RhinoScript/RhinoCommon Python scripts for Rhino execution
- `scripts/grasshopper/*.py` — GHPython components for Grasshopper
- `templates/index.html` — Web dashboard frontend

## Running

```bash
# Full pipeline: image -> CAD script
python cli.py run reference_images/ring.png --ring-size 7 --metal 14k_yellow_gold

# From existing spec
python cli.py from-spec analyses/my_spec.json --format ghpython

# Validate a spec
python cli.py validate analyses/my_spec.json

# Weight calculator
python cli.py estimate-weight

# Web dashboard
python cli.py serve --port 5000
```

## Jewelry CAD Domain Knowledge

### Ring Size Reference
| US Size | Inner Diameter (mm) | Circumference (mm) |
|---------|--------------------|--------------------|
| 5       | 15.70              | 49.32              |
| 6       | 16.51              | 51.87              |
| 7       | 17.35              | 54.51              |
| 8       | 18.19              | 57.15              |
| 9       | 18.89              | 59.34              |

### Metal Densities (g/mm3)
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
- Minimum prong cross-section: 0.8mm x 0.8mm
- Bezel wall thickness: 0.3mm minimum, 0.5mm standard
- Bearing cut depth: 0.2-0.4mm
- Stone clearance in setting: 0.05-0.15mm per side
- Maximum unsupported span: ~15mm before structural concern

### Rhino CAD Construction Strategies

#### Build-Flat-Then-Flow (Preferred for complex ring shanks)
1. Create ring rail circle (inner diameter)
2. Extrude ring rail to create cylinder surface
3. UnrollSrf to get flat reference rectangle
4. Design all shank curves in flat layout space
5. Sweep profiles along flat curves
6. FlowAlongSrf from flat reference -> ring cylinder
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

### Jewelry Geometry Without Peacock (Native Rhino Approach)

Since the Peacock plugin is not available, all jewelry-specific geometry is built
with native Rhino commands:

- **Bezels**: OffsetCrv for inner/outer curves, ExtrudeCrv for walls, BooleanDifference for bearing cuts
- **Prongs**: Cylinder or Cone primitives, ArrayPolar around stone center
- **Channel Settings**: Sweep2 between two rail curves with rectangular profile
- **Pave Layouts**: Mathematical grid/hex position computation, sphere cuts for stone seats
- **Gallery/Cutouts**: Closed curves on gallery surface, BooleanDifference to cut
- **Milgrain**: ArrayAlongCrv with small spheres

### Integration Tools Available
- **RhinoMCP** (REER, Inc.): Claude <-> Rhino via MCP protocol. Socket on port 9876.
- **GH_mcp_server** (CMU): Claude Desktop <-> Grasshopper, generates GHPython.
- **Raven**: Grasshopper-native AI copilot. Generates native GH node graphs from text/images.
- **Ant**: Surgical GH definition editor — modifies existing definitions.
- **Swiftlet**: REST API connections inside Grasshopper canvas.
- **Hops**: Grasshopper <-> external Python functions via Flask HTTP server (port 9999).
- **Zoo Text-to-CAD API**: Text prompt -> STEP/GLTF geometry via ML.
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
