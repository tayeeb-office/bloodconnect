"""A* on the Dhaka road graph."""
import itertools

import pytest

from astar.route import MAX_SPEED, START_MINUTES, RoadGraph, dhaka, minutes_between
from engine.loader import load_rows, to_donor, to_hospital
from engine.smart import travel_minutes

GRAPH = dhaka()
PAIRS = list(itertools.combinations(GRAPH.nodes, 2))


def test_every_area_can_be_reached():
    assert all(GRAPH.a_star("N30", node) for node in GRAPH.nodes)


def test_a_star_is_as_short_as_dijkstra_and_opens_fewer_nodes():
    routes = [(GRAPH.a_star(a, b), GRAPH.dijkstra(a, b)) for a, b in PAIRS]
    assert all(star.minutes == pytest.approx(dijkstra.minutes) for star, dijkstra in routes)
    assert all(star.expanded <= dijkstra.expanded for star, dijkstra in routes)
    assert sum(s.expanded for s, _ in routes) < 0.7 * sum(d.expanded for _, d in routes)


def test_heuristic_never_says_more_than_the_real_time():
    assert all(GRAPH.straight_line_minutes(a, b) <= GRAPH.a_star(a, b).minutes for a, b in PAIRS)


def test_route_minutes_are_the_sum_of_its_roads():
    route = GRAPH.a_star("N02", "N30")
    legs = [dict(GRAPH.roads[a])[b] for a, b in zip(route.nodes, route.nodes[1:])]
    assert route.nodes[0] == "N02" and route.nodes[-1] == "N30" and sum(legs) == pytest.approx(route.minutes)


def test_detour_is_taken_when_it_is_faster():
    nodes = [{"node_id": i, "name": i, "lat": 23.7, "lon": lon} for i, lon in (("A", 90.0), ("B", 90.05), ("C", 90.1))]
    roads = [{"from": "A", "to": "C", "road_type": "local"}, {"from": "A", "to": "B", "road_type": "highway"},
             {"from": "B", "to": "C", "road_type": "highway"}]
    assert RoadGraph(nodes, roads).a_star("A", "C").nodes == ("A", "B", "C")
    assert RoadGraph(nodes, roads[1:2]).a_star("A", "C") is None


def test_travel_time_for_donors():
    assert MAX_SPEED > 0 and minutes_between("N30", "N30") == START_MINUTES
    assert minutes_between("N30", "NOPE") is None
    donor_rows, hospital_rows, _ = load_rows("large")
    hospital = to_hospital(hospital_rows[0])
    for donor in map(to_donor, donor_rows):
        assert (travel_minutes(donor, hospital) is None) == (donor.node_id is None)
