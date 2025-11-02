# Procedural City Map Generator

A simple procedural city/town/village map generator in Python with an optional "base on real city" mode using OpenStreetMap data (via osmnx). Generates:
- Road networks (grid or organic)
- Zoning (residential, commercial, industrial, park)
- Buildings with types/uses and sizes
- Outputs: PNG image preview and GeoJSON with features

This project is meant as a starter — easily extended to add more realism, richer building footprints, POIs, and export formats.

Features
- Procedural generation for:
  - Village (small, organic roads)
  - Town (mixed)
  - City (larger, grid + metro-like arteries)
- Optional: seed with real-world city/town name (via osmnx) to base road network and bounding box
- Assigns building types/uses (housing, apartments, retail, offices, factories, public)
- Exports GeoJSON with building use metadata

Getting started
1. Install dependencies:
   pip install -r requirements.txt

2. Run example procedural generation:
   python generator.py --mode procedural --size 3 --seed 42 --output out/

3. Run example using a real place as base (optional):
   python generator.py --mode real --place "Vienna, Austria" --output out/

Files
- generator.py — main generator CLI and logic
- utils.py — helper functions: geometry, zoning, building placement
- requirements.txt — Python packages
- README.md — this file

Notes
- Real-mode requires access to OpenStreetMap via osmnx; may take longer and requires internet.
- Outputs a preview PNG and GeoJSON files into the output directory.

License: MIT