# Dhaka area graph

20% stage: nodes only. Roads and A* come at the 50% stage.

| File | What it is |
|---|---|
| `nodes.csv` | 60 areas with approximate lat/lon |
| `places.csv` | Smaller places that are mapped to their nearest node |
| `area_aliases.csv` | Different spellings in the donor file, for example Shamoli = Shyamoli |
| `area_map.py` | Builds `data/area_node_map.csv` |

## How good are the coordinates?

They are approximate area centres typed by hand, not survey data. We compared 30 nodes and places with
market locations from OpenStreetMap (through the npm package `bangladesh-geojson`): the middle
difference was about 0.2 km and the largest 0.9 km. The others were not checked.
Look at them on a map before building the roads.

## Which donors can be placed

| Method | Donors | Meaning |
|---|---|---|
| node | 372 | The area is a node |
| nearest | 57 | Mapped to the nearest node, at most 5 km away |
| district_only | 35 | Only Savar, Gazipur or Narayanganj is known, so the town centre is used |
| unknown_area | 236 | In Dhaka, but the area is not given |
| outside_graph | 211 | Too far, or another district |

So 464 of 911 donors have a node. When the travel limit is switched on, the other 447 are left out,
because their travel time cannot be known.
