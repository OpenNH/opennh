# OpenNH

Every New Hampshire town in 3D. Pick a town, change a road, a sidewalk or a building, and see what it does to the property tax.

Open it at **https://opennh.github.io**

## Where the data comes from

- Town lines, lots and road lines: NH GRANIT and the NH Department of Transportation. Lot data: NH Department of Revenue Administration and Axiomatic, Inc.
- Tax rates and values: NH Department of Revenue Administration, 2025 Municipal Tax Rates.
- Building outlines: FEMA USA Structures, © OpenStreetMap contributors, and Microsoft US Building Footprints. The combined building files (`buildings.json`) are offered under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). Building heights: University of New Hampshire lidar height map.
- Ground height: U.S. Geological Survey. Air photos: USDA.
- Water, parks, paths, driveways, bridges and sidewalks: © OpenStreetMap contributors, Open Database License.

## What to know

- Costs are rough planning figures, not bids. Many starting figures come from Salem, NH, and are marked on the page.
- Traffic is not modeled.
- Wall colors, windows and tree types are made up. Lot lines are for looking, not for legal use.
- Where towns share a school district, the school part of the tax is left out.
- Nothing you type on the page is saved or sent. The report button gives GitHub only the town and a spot on the map.

This repository holds the finished page. The source code, and how to help, are at [OpenNH/opennh](https://github.com/OpenNH/opennh). The town files are in the `nh-1`, `nh-2` and following repositories.

The code is under the [GNU Affero General Public License, version 3](https://github.com/OpenNH/opennh/blob/main/LICENSE).
