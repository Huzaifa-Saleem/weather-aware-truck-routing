# Loom walkthrough (target 7–8 min)

Talk loosely; these are beats, not lines to read. Before recording, open the app and the repo, and run one trip once so caches are warm.

**Demo trip:** pick one that has weather *today*. Amarillo → Denver at ~45,000 lb worked well on 16 Dec (wind on I-25). If it is calm, try a couple of corridors with the Wind layer on and pick the one with colour.

---

## 1. What it is (30 s)
- React + Django app. Pick the safest of 3 truck routes using weather *at the time the truck gets there*, the load and travel time.
- Free APIs: OSRM for routes, Open-Meteo hourly forecast, Photon for place search.

## 2. Run a trip (1 min)
- Type origin and destination (autocomplete), set departure, set load to 45,000, choose 10 mi checkpoints, then click Find safest route.
- Point out the recommendation line at the top: it says *why* it won ("wins on Severe miles: 0 vs 20 for Route A").

## 3. Route cards (1 min)
- Each card shows distance, driving time, arrival, worst level, and the risk bar (miles per level).
- Note "+10h 30m HOS stops". ETAs include a truck speed factor and hours-of-service: a 30 min break after 8 h, a 10 h rest after 11 h. That matters because it changes *which* forecast hour applies down the road.
- Click another card: the map and checkpoint table switch to that route.

## 4. Map and checkpoints (1 min)
- Hover a checkpoint to see mile, ETA, wind, gusts, rain, snow, the level and the reason ("wind 38 mph with load over 40,000 lb").
- Break and rest stops are marked on the route.
- The checkpoint table in the sidebar has the same data for the whole route.

## 5. Heatmap and slider (1.5 min) — this is 40% of the grade, take your time
- The corridor grid covers all 3 routes. Drag the slider from 0 to 48 h: it is smooth because each cell already holds all 49 hours. Moving the slider only changes which value the map paints, with no refetch.
- Hit play. The truck marker drives the selected route in sync with the forecast, so you can see what it drives into. It turns amber when it is on a break.
- Switch the layers: Risk, Wind, Rain, Snow. Hover a cell for its numbers.

## 6. Logic in code (1.5 min)
Open `backend/routing/services/risk.py`:
- Bands and the boundary choice: values on a boundary go up a band; No Travel uses the strict `>`.
- Load rules only raise the level.
- Ranking `sort_key`: No Travel miles, then Severe, High, average risk, time. Mention you put No Travel first because the brief did not list it but it is clearly the worst.

Open `planner.py`:
- Checkpoints every N miles, ETA from the HOS clock, then the forecast hour nearest the ETA.
- A stretch between checkpoints takes the *worse* end, so a storm is not averaged away.
- OSRM often gives only 2 alternatives, so the planner adds detours via side waypoints and keeps them only if they are actually different and not much slower.

## 7. Quality and trade-offs (1 min)
- 57 backend tests: risk bands, load rules, ranking order, HOS timing, geometry, API validation. Show `pytest -q` passing.
- Caching per weather location, so re-planning is instant. Gzipped responses. One Dockerfile serves both the API and the built app.
- Limits, said honestly:
  - OSRM is car routing, so it has no truck restrictions.
  - HOS is simplified (no 14 h window).
  - The free weather tier has a per-minute cap, which the UI handles with a retry.
- Next step I'd add: suggesting a later departure when every route has Severe miles.

## 8. Close (15 s)
- Links are in the README. Thanks.
