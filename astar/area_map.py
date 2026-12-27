"""Map every donor area to the nearest node of the Dhaka graph.

    python astar/area_map.py      write data/area_node_map.csv and print a summary

Steps for one area name:
  1. fix the spelling with area_aliases.csv
  2. if it is a graph node, use that node
  3. if it is in places.csv, use the nearest node by straight-line distance (max 5 km)
Areas we cannot place get an empty node_id, never a made-up one.
"""
import csv
import math
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MAX_KM = 5.0

# Districts covered by the graph -> node to use when only the district is known.
# Dhaka has none: "somewhere in Dhaka" is too vague for a travel time.
DISTRICT_NODE = {"Dhaka": None, "Savar": "Savar", "Gazipur": "Gazipur", "Narayanganj": "Narayanganj"}


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_nodes():
    return [{**r, "lat": float(r["lat"]), "lon": float(r["lon"])} for r in _read(HERE / "nodes.csv")]


def load_places():
    return [{**r, "lat": float(r["lat"]), "lon": float(r["lon"])} for r in _read(HERE / "places.csv")]


def distance_km(a, b):
    """Straight-line (haversine) distance. Also the base of the A* heuristic."""
    lat1, lat2 = math.radians(a["lat"]), math.radians(b["lat"])
    dlat, dlon = lat2 - lat1, math.radians(b["lon"] - a["lon"])
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def nearest_node(point, nodes):
    node = min(nodes, key=lambda n: distance_km(point, n))
    return node, distance_km(point, node)


def area_locator():
    """Return locate(district, area) -> (node or None, method, km to the node)."""
    nodes = load_nodes()
    node_by_name = {n["name"].lower(): n for n in nodes}
    place_by_name = {p["place"].lower(): p for p in load_places()}
    alias = {r["area"].lower(): r["place"] for r in _read(HERE / "area_aliases.csv")}

    def locate(district, area):
        if district not in DISTRICT_NODE:
            return None, "outside_graph", ""
        if area == "Unknown":
            name = DISTRICT_NODE[district]
            if name is None:
                return None, "unknown_area", ""
            return node_by_name[name.lower()], "district_only", ""
        name = alias.get(area.lower(), area)
        if name == "OUTSIDE":
            return None, "outside_graph", ""
        if name.lower() in node_by_name:
            return node_by_name[name.lower()], "node", "0.00"
        if name.lower() in place_by_name:
            node, km = nearest_node(place_by_name[name.lower()], nodes)
            return (node, "nearest", f"{km:.2f}") if km <= MAX_KM else (None, "outside_graph", "")
        return None, "not_recognised", ""

    return locate


def build_area_map(donor_rows):
    """One row per (district, area): node_id, method and distance to the node."""
    locate = area_locator()
    counts = Counter((r["district"], r["area"]) for r in donor_rows)
    rows = []
    for (district, area), donors in sorted(counts.items()):
        node, method, km = locate(district, area)
        rows.append({"district": district, "area": area, "donors": donors,
                     "node_id": node["node_id"] if node else "", "node_name": node["name"] if node else "",
                     "method": method, "km_to_node": km})
    return rows


def main():
    rows = build_area_map(_read(ROOT / "data" / "raw" / "bd_donor_pool_full.csv"))
    with open(ROOT / "data" / "area_node_map.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(load_nodes())} nodes, {len(rows)} different district + area names")
    for method in ("node", "nearest", "district_only", "unknown_area", "outside_graph", "not_recognised"):
        matching = [r for r in rows if r["method"] == method]
        print(f"  {method:<15}{len(matching):>4} names {sum(r['donors'] for r in matching):>4} donors")


if __name__ == "__main__":
    main()
