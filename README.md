# OpenNH

Every New Hampshire town in 3D. Pick a town, change a road, a sidewalk or a building, and see what it does to the property tax.

**Open it: https://opennh.github.io**

This is the source code. The finished town files are in the `nh-1` to `nh-11` repositories.

## Help out

- **Spotted a mistake?** Use the "Something wrong here?" button in any town.
- **Know your town?** Add missing sheds, barns and ponds to OpenStreetMap. [Here is how.](CONTRIBUTING.md#you-know-your-town)
- **Write code?** Start with [CONTRIBUTING.md](CONTRIBUTING.md) and the [starter tasks](docs/starter-tasks.md).

## Run it on your computer

You need [Node](https://nodejs.org) 22 or newer. Nothing else to install.

```
git clone https://github.com/OpenNH/opennh.git
cd opennh
node tools/serve.mjs
```

Then open http://localhost:8800. The page runs from your copy, and the town files come from the live site. Change a file in `site/` and reload to see it.

## What is where

| Folder | What it holds |
|---|---|
| `site/` | The page. Plain JavaScript and [three.js](https://threejs.org), with no build step. |
| `site/js/bill.js` | The tax math, with every starting figure and its source. |
| `site/js/map.js` | The 3D map of one town. |
| `site/js/whole.js` | The whole state on one map, for looking. Its files come from `build/state_bake.py` and `build/state_hills.py`, and `node test/whole.mjs` checks it. |
| `build/` | Python that turns public records into town files. |
| `towns/` | One small settings file per town. |
| `test/` | Checks for the tax math, the built towns and the page. |

To build a town from public records, see [docs/building-a-town.md](docs/building-a-town.md).

## What to know

- Costs are rough planning figures, not bids. Building values and town service costs start from the town's own figures, or from other New Hampshire towns where it has too few buildings to go by. Each one says which. Road and sidewalk costs are not town figures.
- Traffic is not modeled.
- Wall colors, windows and tree types are made up, except at colleges. There, outlines come from OpenStreetMap, heights and roof shapes from the state laser survey, and walls from building descriptions listed in `build/campus.json`. Each listed wall is marked sure, likely or guess, and almost half are guesses. Lot lines are for looking, not for legal use.
- Where towns share a school district, the school part of the tax is left out.

## License

The code is under the [GNU Affero General Public License, version 3](LICENSE). Copyright 2026 the OpenNH contributors. You can use it, change it and share it. If you run a changed version as a website, you have to offer its visitors your source code under the same license.

The data keeps its own terms:

- **Building outlines:** FEMA USA Structures, © OpenStreetMap contributors, and Microsoft US Building Footprints. The combined building files (`buildings.json`) are offered under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/).
- **Water, parks, paths, driveways, bridges and sidewalks:** © OpenStreetMap contributors, Open Database License. More ponds: U.S. Geological Survey, and U.S. Fish and Wildlife Service through NH GRANIT.
- **Town lines, lots and road lines:** NH GRANIT and the NH Department of Transportation. Lot data: NH Department of Revenue Administration and Axiomatic, Inc.
- **Assessed values:** NH GRANIT and NH Department of Revenue Administration, statewide parcel file. For planning only, not for legal use. In 41 towns the values are clearly old, so the page raises them all by the same share and calls them estimates. In 42 more it cannot tell, so it shows them untouched with a caution.
- **Zoning:** New Hampshire Zoning Atlas, Center for Ethics in Society at Saint Anselm College, as of June 1, 2023. For information only. The town's own ordinance decides.
- **Town spending:** U.S. Census Bureau, Census of Governments and Annual Survey, 2022 to 2024, only where the town reported it. **Home counts:** 2020 Census. **Cost per student:** NH Department of Education, 2023-24.
- **Tax rates and values:** NH Department of Revenue Administration, 2025 Municipal Tax Rates (`build/tax_2025.txt`).
- **Building heights:** University of New Hampshire lidar height map. **Ground height:** U.S. Geological Survey. **Air photos:** USDA.
