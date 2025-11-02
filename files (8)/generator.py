#!/usr/bin/env python3
"""
City/Town/Village Map Generator

Usage examples:
  python generator.py --mode procedural --size 2 --seed 42 --output out/
  python generator.py --mode real --place "Portland, Oregon, USA" --output out/

Modes:
- procedural: create synthetic layout (village/town/city) controlled by --size (1=small village, 2=small town, 3=city)
- real: use OpenStreetMap data to get street network and bounding box (place name required)

Outputs:
- out/preview.png
- out/buildings.geojson
- out/roads.geojson
- out/parcels.geojson
"""

import os
import json
import random
import click
import matplotlib.pyplot as plt
from shapely.geometry import mapping, box, LineString
import geopandas as gpd

import utils

try:
    import osmnx as ox
    OSMNX_AVAILABLE = True
except Exception:
    OSMNX_AVAILABLE = False

@click.command()
@click.option("--mode", type=click.Choice(["procedural","real"]), default="procedural", help="Generation mode")
@click.option("--place", default="", help="Place name for real-mode (e.g., 'Vienna, Austria')")
@click.option("--size", type=int, default=2, help="Scale: 1=village,2=town,3=city (procedural only)")
@click.option("--seed", type=int, default=None, help="Random seed")
@click.option("--output", default="out", help="Output directory")
def main(mode, place, size, seed, output):
    if seed is not None:
        random.seed(seed)
    os.makedirs(output, exist_ok=True)

    if mode == "real":
        if not OSMNX_AVAILABLE:
            raise RuntimeError("osmnx is required for real mode. Install requirements and try again.")
        if not place:
            raise click.UsageError("Please provide --place for real mode.")
        print(f"Loading street network for place: {place} (this may take a while)...")
        try:
            graph = ox.graph_from_place(place, network_type="drive")
            gdf_nodes, gdf_edges = ox.graph_to_gdfs(graph)
            # compute bounding box from edges
            bounds = gdf_edges.unary_union.bounds
            roads = []
            for _, row in gdf_edges.iterrows():
                geom = row.geometry
                if geom is None:
                    continue
                if geom.geom_type == 'MultiLineString':
                    for ls in geom.geoms:
                        roads.append(LineString(ls))
                else:
                    roads.append(LineString(geom))
            center = ((bounds[0]+bounds[2])/2, (bounds[1]+bounds[3])/2)
        except Exception as e:
            raise RuntimeError(f"osmnx error: {e}")
    else:
        # procedural
        center = (0,0)
        # size mapping:
        # 1 -> village: organic small
        # 2 -> town: mixed
        # 3 -> city: strong grid
        if size <= 1:
            bounds = utils.bounding_box_from_center(center, size_km=1.2)
            roads = utils.make_organic_roads(bounds, attempts=30, step=0.015)
        elif size == 2:
            bounds = utils.bounding_box_from_center(center, size_km=3.0)
            roads = utils.make_grid_roads(bounds, cell_size=200, grid_jitter=0.15)
            roads += utils.make_organic_roads(bounds, attempts=40, step=0.02)
        else:
            bounds = utils.bounding_box_from_center(center, size_km=6.0)
            roads = utils.make_grid_roads(bounds, cell_size=300, grid_jitter=0.08)
            # add some larger arterial roads
            roads += utils.make_grid_roads(bounds, cell_size=900, grid_jitter=0.0)
            roads += utils.make_organic_roads(bounds, attempts=60, step=0.03)

    print("Computing parcels...")
    parcels = utils.compute_parcels(roads, bounds, parcel_size_mean=2000)
    print(f"Created {len(parcels)} parcels")
    zones = utils.assign_zones(parcels, center=center)
    buildings = utils.place_buildings(parcels, zones, density=0.75)

    # Save GeoJSONs
    print("Exporting GeoJSON...")
    # roads
    roads_gdf = gpd.GeoDataFrame([{"geometry": r, "type": "road"} for r in roads], geometry="geometry", crs="EPSG:4326")
    # parcels
    parcels_gdf = gpd.GeoDataFrame([{"geometry": p, "zone": z} for p, z in zip(parcels, zones)], geometry="geometry", crs="EPSG:4326")
    # buildings
    bldg_records = []
    for b in buildings:
        rec = {"geometry": b["geom"], "use": b["use"], "floors": b["floors"], "name": b["name"]}
        bldg_records.append(rec)
    bldg_gdf = gpd.GeoDataFrame(bldg_records, geometry="geometry", crs="EPSG:4326")

    # Try to set crs based on real-data if used
    if mode == "real" and OSMNX_AVAILABLE:
        # osmnx returns geometries in lat/lng by default
        roads_gdf.crs = gdf_edges.crs
        parcels_gdf.crs = gdf_edges.crs
        bldg_gdf.crs = gdf_edges.crs

    roads_path = os.path.join(output, "roads.geojson")
    parcels_path = os.path.join(output, "parcels.geojson")
    bldg_path = os.path.join(output, "buildings.geojson")
    roads_gdf.to_file(roads_path, driver="GeoJSON")
    parcels_gdf.to_file(parcels_path, driver="GeoJSON")
    bldg_gdf.to_file(bldg_path, driver="GeoJSON")
    print(f"Wrote: {roads_path}, {parcels_path}, {bldg_path}")

    # Create a simple preview PNG
    print("Rendering preview image...")
    fig, ax = plt.subplots(figsize=(10,10))
    parcels_gdf.plot(ax=ax, column="zone", cmap="tab20c", edgecolor='none', alpha=0.9)
    if not roads_gdf.empty:
        roads_gdf.plot(ax=ax, color="#222222", linewidth=0.8)
    if not bldg_gdf.empty:
        # overlay buildings with uses
        use_colors = {
            "house": "#f8d5c4",
            "apartment": "#e6a7ff",
            "retail": "#ffb347",
            "office": "#a6cee3",
            "factory": "#bdbdbd",
            "public": "#98fb98"
        }
        for use, grp in bldg_gdf.groupby("use"):
            color = use_colors.get(use, "#cccccc")
            grp.plot(ax=ax, color=color, edgecolor="#333333", linewidth=0.2)
    ax.set_axis_off()
    preview_path = os.path.join(output, "preview.png")
    plt.savefig(preview_path, dpi=200, bbox_inches='tight')
    plt.close(fig)
    print(f"Preview saved to {preview_path}")
    print("Done.")

if __name__ == "__main__":
    main()