# How to help

You do not need to write code. Pick whichever fits.

## You spotted a mistake

Open your town, click the spot and press **Something wrong here?** It opens a form with the town and spot filled in. You need a free GitHub account.

Reports are public. Leave out names, phone numbers and anything private about a person or a home.

## You know your town

OpenNH draws buildings and ponds partly from [OpenStreetMap](https://www.openstreetmap.org), a public map anyone can edit. If your barn, shed, coop or pond is missing:

1. Make a free OpenStreetMap account.
2. Find the spot and press **Edit**. The editor teaches you in a few minutes.
3. Trace what you see in the air photo. Tag a building as `shed`, `barn`, `garage` or just `building`. Tag a pond as `water`.
4. Save. Only add what is really there, and never copy from Google Maps or a paid map.

Your additions do not show up here right away. They appear the next time we download the map and rebuild the town. Very small buildings, under about 85 square feet, are left out.

## You write code

1. Run it: `node tools/serve.mjs`, then open http://localhost:8800.
2. Pick something from the [starter tasks](docs/starter-tasks.md) or the open issues. For anything big, open an issue first so nobody wastes work.
3. Run the checks:

   ```
   node test/bill.mjs
   node test/report.mjs
   node test/pages.mjs dublin
   ```

   The last one opens Dublin in a hidden Chrome and tries every kind of change. If Chrome is somewhere unusual, set `CHROME` to its path.
4. Open a pull request. The same checks run by themselves. A maintainer reviews every change, and nothing reaches the live site until a maintainer publishes it.

## House rules

- **Every number needs a public source**, named beside it in the code. No made-up figures. If a figure is weak, say so on the page.
- **A missing town figure stops the page.** An estimate that leans on other towns is fine only if the page says so beside the number. Never fill a gap quietly.
- **No owner names or sale prices** on the map, and nothing that singles out one private home.
- **What visitors type stays on their screen.** No tracking, and nothing saved or sent.
- **Plain words.** Write for a neighbor, not a planner.
- **No side.** OpenNH shows what a change costs. It does not tell anyone what to want.

By sending a change you agree to share it under the project's AGPL-3.0 license.
