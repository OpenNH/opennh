# Building a town from public records

You only need this to change how the town files are made. To work on the page, use `node tools/serve.mjs`.

**You need:** Python 3.9 to 3.12, Node 22, the `cwebp` program (`brew install webp`, or `apt install webp`), and at least 25 GB of free disk. The builder stops below that.

```
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 build/setup.py          # once: statewide outlines, ponds and the OpenStreetMap file (about 75 MB)
python3 build/all.py dublin     # one town
node tools/serve.mjs            # shows your built town instead of the live one
```

Please build only the towns you need. The state, USGS and Microsoft map servers are free public services.

| Step | What it does |
|---|---|
| `fetch.py` | Gets the town's public records into `raw/<town>/`. |
| `small.py --get` | Gets Microsoft's building outlines. |
| `town.py` | Makes lots, roads, junctions, buildings and water. |
| `ground.py` | Makes the air photo tiles and trees. |
| `roads.py` | Shapes the roads for drawing. |
| `surface.py` | Marks what is pavement, woods, water and lawn. |

Files land in `site/towns/<town>/`. Check them with `python3 test/towns.py`, then `node test/pages.mjs dublin`.

`towns/<town>.json` holds the settings for one town. Town-specific fixes go there, never in the code.

`python3 build/setup.py --fresh` hands every town the newest OpenStreetMap data after you delete `raw/osm_nh/nh.osm.pbf`.

Only maintainers publish. `build/where.json` says which repository holds each town, and a town never moves.

## Values, zoning and budget

1. `python3 build/values_get.py values` and `python3 build/values_get.py zoning` download the two statewide files into `raw/`. Owner names and mailing addresses are never requested.
2. `python3 build/values.py [town]` ties values and zoning to the lots. `python3 build/local.py [town]` works out the town's starting numbers. Run `values.py` for every town first, because small towns borrow from their neighbors.
3. `node test/values.mjs` adds up what the page would show and compares it with the state's certified total.

Set `NH_VALUES` to a folder to write and test there instead of in `site/towns`.
