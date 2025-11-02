"""
Utility functions for procedural city map generation.
Contains geometry helpers, zoning, simple building placement.
"""

import random
import math
from shapely.geometry import Point, Polygon, LineString, box
from shapely.ops import unary_union
import numpy as np

ZONE_TYPES = ["residential", "commercial", "industrial", "park", "public"]

def jitter(point, amount):
    return (point[0] + random.uniform(-amount, amount), point[1] + random.uniform(-amount, amount))

def make_grid_roads(bounds, cell_size, grid_jitter=0.0):
    """
    Create a simple orthogonal grid road network as LineStrings inside `bounds`.
    bounds: (minx, miny, maxx, maxy)
    cell_size: approximate spacing between major streets
    grid_jitter: fraction of cell_size to jitter interior roads (0..1)
    """
    minx, miny, maxx, maxy = bounds
    xs = np.arange(minx, maxx + cell_size, cell_size)
    ys = np.arange(miny, maxy + cell_size, cell_size)
    roads = []
    for x in xs:
        jitter_amount = grid_jitter * cell_size
        xj = x + random.uniform(-jitter_amount, jitter_amount)
        roads.append(LineString([(xj, miny), (xj, maxy)]))
    for y in ys:
        jitter_amount = grid_jitter * cell_size
        yj = y + random.uniform(-jitter_amount, jitter_amount)
        roads.append(LineString([(minx, yj), (maxx, yj)]))
    return roads

def make_organic_roads(bounds, attempts=80, step=0.02):
    """
    Make an organic, village-like road network by random walks seeded across bounds.
    step: average step size relative to bounding box diagonal.
    """
    minx, miny, maxx, maxy = bounds
    width = maxx - minx
    height = maxy - miny
    diag = math.hypot(width, height)
    step_len = step * diag
    roads = []
    centers = []
    for i in range(int(attempts/8)):
        cx = random.uniform(minx + width*0.2, maxx - width*0.2)
        cy = random.uniform(miny + height*0.2, maxy - height*0.2)
        centers.append((cx, cy))
    for c in centers:
        num_paths = random.randint(3, 8)
        for _ in range(num_paths):
            pts = [c]
            for _s in range(random.randint(4, 18)):
                ang = random.uniform(0, 2*math.pi)
                r = random.gauss(step_len, step_len*0.4)
                nx = pts[-1][0] + math.cos(ang)*r
                ny = pts[-1][1] + math.sin(ang)*r
                nx = min(max(nx, minx), maxx)
                ny = min(max(ny, miny), maxy)
                pts.append((nx, ny))
                if random.random() < 0.12:
                    break
            roads.append(LineString(pts))
    return roads

def bounding_box_from_center(center, size_km=2.0):
    """
    Returns bounds around center (x,y) in planar coordinates.
    For procedural mode we assume simple cartesian units; for real-mode osmnx returns proper coords.
    """
    cx, cy = center
    half = size_km * 500  # arbitrary scale to create area (~kilometers -> units)
    return (cx-half, cy-half, cx+half, cy+half)

def compute_parcels(roads, bounds, parcel_size_mean=2000):
    """
    Create parcel polygons by buffering roads and splitting the remaining space.
    This is a basic approach: create a network of road buffers, subtract from bounding box,
    and split remaining polygons into approximate parcels.
    Returns list of Polygons (parcels).
    """
    minx, miny, maxx, maxy = bounds
    area_poly = box(minx, miny, maxx, maxy)
    # buffer roads to form the road network area
    buffered = unary_union([r.buffer(6) for r in roads]) if len(roads) else None
    if buffered is None:
        land = area_poly
    else:
        land = area_poly.difference(buffered)
    parcels = []
    if land.geom_type == 'Polygon':
        land_polys = [land]
    else:
        land_polys = list(land.geoms)
    for p in land_polys:
        # split by grid inside polygon roughly proportional to parcel_size_mean
        area = p.area
        if area < parcel_size_mean*0.2:
            continue
        n = max(1, int(area / parcel_size_mean))
        minx2, miny2, maxx2, maxy2 = p.bounds
        cols = int(math.sqrt(n))
        rows = max(1, int(math.ceil(n / cols)))
        dx = (maxx2 - minx2) / cols
        dy = (maxy2 - miny2) / rows
        for i in range(cols):
            for j in range(rows):
                cell = box(minx2 + i*dx, miny2 + j*dy, minx2 + (i+1)*dx, miny2 + (j+1)*dy)
                inter = p.intersection(cell)
                if not inter.is_empty and inter.area > 10:
                    parcels.append(inter)
    return parcels

def assign_zones(parcels, center=None):
    """
    Assign zone types to parcels based on proximity to center and randomness.
    """
    zones = []
    cx, cy = (0,0) if center is None else center
    for p in parcels:
        centroid = p.centroid
        dist = math.hypot(centroid.x - cx, centroid.y - cy)
        # heuristic: closer to center => commercial/public; farther => residential/industrial
        score = dist
        r = random.random()
        if r < 0.06:
            zone = "park"
        elif r < 0.16:
            zone = "public"
        elif score < 0.4*max(1, math.hypot(cx, cy)+1):
            # inner area
            if random.random() < 0.6:
                zone = "commercial"
            else:
                zone = "residential"
        else:
            if random.random() < 0.85:
                zone = "residential"
            else:
                zone = "industrial"
        zones.append(zone)
    return zones

def place_buildings(parcels, zones, density=0.6):
    """
    For each parcel produce building footprints (smaller polygons) and attributes:
    - use (residential, retail, industrial, public)
    - floors (approx)
    - name (simple id)
    """
    buildings = []
    for i, p in enumerate(parcels):
        z = zones[i]
        # decide number of buildings per parcel by area and density
        area = p.area
        target_building_area = 200 + (0 if z == "park" else (50 if z == "industrial" else 150))
        max_buildings = max(1, int((area * density) / max(1, target_building_area)))
        if z == "park":
            # parks typically no buildings (maybe a pavilion)
            if random.random() < 0.12:
                # one small public building
                geom = p.buffer(-2).simplify(1.0)
                if geom.is_empty:
                    continue
                buildings.append({
                    "geom": geom,
                    "use": "public",
                    "floors": 1,
                    "name": f"park-build-{i}"
                })
            continue
        # split parcel centroid into points for building placement
        minx, miny, maxx, maxy = p.bounds
        for b in range(max_buildings):
            # pick a small random box in parcel
            bw = (maxx - minx) * random.uniform(0.15, 0.6) * (1.0/max(1, max_buildings))
            bh = (maxy - miny) * random.uniform(0.15, 0.6) * (1.0/max(1, max_buildings))
            cx = random.uniform(minx + bw/2, maxx - bw/2)
            cy = random.uniform(miny + bh/2, maxy - bh/2)
            rect = box(cx-bw/2, cy-bh/2, cx+bw/2, cy+bh/2)
            geom = rect.intersection(p).buffer(-0.5)
            if geom.is_empty or geom.area < 5:
                continue
            use = z
            if z == "residential":
                use = "house" if random.random() < 0.7 else "apartment"
            elif z == "commercial":
                use = "retail" if random.random() < 0.6 else "office"
            elif z == "industrial":
                use = "factory"
            floors = max(1, int(random.gauss(2 if use in ("house","retail") else 4, 1)))
            buildings.append({
                "geom": geom,
                "use": use,
                "floors": floors,
                "name": f"bldg-{i}-{b}"
            })
    return buildings