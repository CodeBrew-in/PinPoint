# Map pictures: "API key required" and the library detour

## Error / Problem

The maps looked pale and yellow, and later showed a blank map or the words **API KEY REQUIRED** on every tile.

1.  The first look (OpenStreetMap tiles plus a sepia filter in our CSS) was not what I wanted. I asked for a Google-Maps-like look.
2.  I switched to CARTO "Voyager" tiles. My command-line check returned 200, but in the browser every tile was a watermark saying an API key is required: the provider answers differently when a website asks.
3.  I tried a vector map (OpenFreeMap through `maplibre-gl` inside Leaflet). The CI dependency audit failed on `maplibre-gl` 5.x (a critical advisory), and version 6 drew a blank map in my browser test.
4.  After each change the live site still showed the old behaviour: our security header (`Content-Security-Policy`) lives in `render.yaml` and Render had not applied it, so the browser blocked the new tile host.

## Solution

-   Went back to tiles that need no key and moved the choice into one file, `frontend-redesign/src/lib/tiles.ts`, used by a single `BaseMap` component.
-   Final choice: **Esri World Street Map** for "Street" and **Esri World Imagery** for "Satellite", with a switch in the corner. No new dependencies.
-   Dropped MapLibre completely instead of pinning an old, flagged version.
-   Updated the allowed image hosts in `render.yaml` and `nginx.conf`, and tested with a local copy of the site that sends the same security header as production.

### Result

Both views load on the live site, the switch remembers each person's choice, and the pins stay in place when zooming.

### Lessons

-   Test a map provider from a real browser page, not with `curl`.
-   A new image or script host needs two changes: the code and the security header.
-   If a screenshot looks blank, wait for the tiles and check the browser console before changing code.
-   A passing audit gate is a feature: it stopped a flagged library from reaching the live site.
