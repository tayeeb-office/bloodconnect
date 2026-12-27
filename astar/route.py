"""Shortest travel time between two Dhaka areas with A*, and Dijkstra to check it.

    python astar/route.py Uttara Dhanmondi      show the route and compare with Dijkstra

Road length = straight-line distance x DETOUR. Speeds are rough assumptions for city traffic,
not measurements, so the minutes are estimates.
"""
from __future__ import annotations

import csv
import heapq
import sys
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from astar.area_map import distance_km, load_nodes  # noqa: E402

ROADS = Path(__file__).resolve().parent / "roads.csv"
SPEED_KMH = {"highway": 30, "main": 18, "local": 12}
DETOUR = 1.25                      # roads are longer than a straight line
MAX_SPEED = max(SPEED_KMH.values())
START_MINUTES = 5                  # added to every trip: getting out and finding a ride


@dataclass(frozen=True)
class Route:
    minutes: float
    nodes: tuple[str, ...]         # node ids from start to goal
    expanded: int                  # how many nodes the search had to open


class RoadGraph:
    def __init__(self, nodes: list[dict], roads: list[dict]):
        self.nodes = {n["node_id"]: n for n in nodes}
        self.id_by_name = {n["name"]: n["node_id"] for n in nodes}
        self.roads = defaultdict(list)                       # node id -> [(neighbour id, minutes)]
        for road in roads:
            a, b = self.id_by_name[road["from"]], self.id_by_name[road["to"]]
            km = distance_km(self.nodes[a], self.nodes[b]) * DETOUR
            minutes = km / SPEED_KMH[road["road_type"]] * 60
            self.roads[a].append((b, minutes))
            self.roads[b].append((a, minutes))

    def straight_line_minutes(self, a: str, b: str) -> float:
        """A* heuristic: straight line at the top speed. A real route can never be faster."""
        return distance_km(self.nodes[a], self.nodes[b]) / MAX_SPEED * 60

    def a_star(self, start: str, goal: str) -> Optional[Route]:
        return self._search(start, goal, lambda node: self.straight_line_minutes(node, goal))

    def dijkstra(self, start: str, goal: str) -> Optional[Route]:
        return self._search(start, goal, lambda node: 0.0)

    def _search(self, start, goal, heuristic) -> Optional[Route]:
        best = {start: 0.0}
        came_from: dict[str, str] = {}
        queue = [(heuristic(start), start)]
        done = set()
        while queue:
            _, node = heapq.heappop(queue)
            if node in done:
                continue
            done.add(node)
            if node == goal:
                path = [goal]
                while path[-1] != start:
                    path.append(came_from[path[-1]])
                return Route(best[goal], tuple(reversed(path)), len(done))
            for neighbour, minutes in self.roads[node]:
                cost = best[node] + minutes
                if cost < best.get(neighbour, float("inf")):
                    best[neighbour] = cost
                    came_from[neighbour] = node
                    heapq.heappush(queue, (cost + heuristic(neighbour), neighbour))
        return None


@lru_cache(maxsize=1)
def dhaka() -> RoadGraph:
    with open(ROADS, newline="", encoding="utf-8") as f:
        return RoadGraph(load_nodes(), list(csv.DictReader(f)))


@lru_cache(maxsize=None)
def minutes_between(node_a: str, node_b: str) -> Optional[float]:
    """Cached A* time between two node ids, plus START_MINUTES. None if there is no known way."""
    graph = dhaka()
    if node_a not in graph.nodes or node_b not in graph.nodes:
        return None
    route = graph.a_star(node_a, node_b)
    return None if route is None else round(START_MINUTES + route.minutes, 1)


def travel_minutes(donor, hospital) -> Optional[float]:
    """For engine.model.Rules: donor area to hospital area. None = location unknown."""
    return None if donor.node_id is None else minutes_between(donor.node_id, hospital.node_id)


def main() -> int:
    graph = dhaka()
    if len(sys.argv) != 3 or any(name not in graph.id_by_name for name in sys.argv[1:]):
        print("Usage: python astar/route.py <from area> <to area>\nAreas: " + ", ".join(sorted(graph.id_by_name)))
        return 1
    start, goal = (graph.id_by_name[name] for name in sys.argv[1:])
    route, check = graph.a_star(start, goal), graph.dijkstra(start, goal)
    print(" -> ".join(graph.nodes[n]["name"] for n in route.nodes))
    print(f"A*       : {route.minutes:.1f} minutes, opened {route.expanded} nodes")
    print(f"Dijkstra : {check.minutes:.1f} minutes, opened {check.expanded} nodes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
