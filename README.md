# Weather-Aware Truck Routing

React + Django app that helps a truck driver pick the safest of three routes, using the forecast for the time the truck will actually be at each point, the load weight and travel time.

**Live demo:** https://weather-aware-truck-routing-bay-one.vercel.app · **Walkthrough:** _add Loom URL_


## What it does

1. You enter origin, destination, departure time, load weight and a checkpoint spacing (10, 25 or 50 mi).
2. The backend gets **3 route options** from OSRM.
3. For each route it works out **when the truck reaches every checkpoint**: car-profile times × 1.10 for a truck, plus hours-of-service stops (30 min break after 8 h driving, 10 h rest after 11 h).
4. It pulls the **hourly forecast for that exact hour at that exact spot** (Open-Meteo) and classifies it with the risk table and load rules.
5. It **ranks the routes**: fewest Severe miles → fewest High miles → lowest average risk → shortest time, and says why the winner won.
6. The map shows every route, checkpoint (hover for the numbers), HOS stop and ETA, plus a **weather heatmap over the trip corridor with a 0–48 h slider**. The truck marker moves along the selected route as you scrub, so you can see what weather it will be driving into.

## Risk logic

Each checkpoint takes the worst of wind, rain and snow:

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25–34 | 35–44 | 45–54 | ≥ 55 |
| Rain (in/hr) | < 0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | > 3.0 |

Load rules raise the level (never lower it): 45–54 mph with > 30,000 lb is **No Travel**; 35–44 mph with > 40,000 lb is **Severe**.

Decisions where the brief was open, all in [`risk.py`](backend/routing/services/risk.py) and covered by tests:

- **Boundaries** go to the higher band (25 mph is Moderate, 0.25 in/hr is High), except the strict `>` for No Travel (1.00 in/hr rain is Severe, 1.01 is No Travel). Load thresholds are strict too (30,000 lb exactly does not trigger).
- **Miles per level:** the stretch between two checkpoints takes the worse of its two ends. A storm at either end of a 50-mile gap could be anywhere in it, so it is not averaged away.
- **No Travel miles are compared before Severe miles.** The brief lists Severe first but does not mention No Travel; it is clearly worse.
- **Average risk** is distance-weighted (Low = 0 … No Travel = 4).
- Ties are compared after rounding (0.1 mi, 0.001 avg) so float noise never decides a route.

### Weather inputs

From Open-Meteo hourly forecast, imperial units:

- **wind** = sustained 10 m wind speed. Gusts are shown but not scored, since the table reads as sustained wind.
- **rain** = `rain + showers` (Open-Meteo splits stratiform and convective rain).
- **snow** = `snowfall`.

The value used is the forecast hour nearest the truck's ETA at that checkpoint.

## Why three routes are always three

The public OSRM server often returns only 1–2 alternatives. When it does, the planner asks for detours through via points pushed to either side of the straight line (in parallel), and keeps a candidate only if it leaves the existing routes for more than 25% of its length and takes less than 1.6× the fastest time.

## Heatmap and performance

- The corridor (a buffer around all three routes) is covered by a grid sized so a trip of any length has about 160 cells.
- Each cell gets 49 hourly risk levels plus wind, rain and snow, in one batched weather call.
- On the client each hour is a flat property (`h0…h48`, `w0…`). Moving the slider only swaps which property a MapLibre paint expression reads: no refetch, no data re-upload, so scrubbing and the play button stay at full frame rate.
- Hover any cell for its numbers at that hour. Layers: Risk, Wind, Rain, Snow.
- Weather is cached per location (snapped to ~5 km) for 15 min, so re-planning a trip or changing the interval is instant. Routes and geocoding are cached too, and responses are gzipped.
- The selected route draws on top with a casing; the other two are dimmed but clickable.

## APIs

All free, no keys:

- **Routes:** [OSRM](https://project-osrm.org/) public server (`OSRM_URL`).
- **Weather:** [Open-Meteo](https://open-meteo.com/) (`OPEN_METEO_URL`, optional `OPEN_METEO_API_KEY`).
- **Geocoding:** [Photon](https://photon.komoot.io/) (`PHOTON_URL`).
- **Base map:** OpenFreeMap tiles.

The free Open-Meteo tier counts each location as one call (600/min). A plan uses roughly 150–350, so several brand-new trips in one minute can hit the limit. The API then returns a 429 with a clear message, and the UI shows a retry countdown. A paid key removes this.

## Run locally

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt
cd frontend && npm ci && npm run build && cd ..
.venv/bin/python backend/manage.py runserver   # http://localhost:8000
```

For frontend work with hot reload, keep the Django server running and run `npm run dev` in `frontend/` (http://localhost:5173, `/api` is proxied).

Or with Docker:

```bash
docker build -t truck-routing . && docker run -p 8000:8000 truck-routing
```

### Deploy

- **Vercel:** `vercel.json` builds the frontend to the CDN and runs Django as one Python function (`api/index.py`) behind `/api/*`. Run `vercel --prod` from the repo root.
- **Docker** (Railway, Render, Fly): the image above serves both the API and the built app on `$PORT`.

## Tests

```bash
cd backend && ../.venv/bin/pytest -q      # risk bands, load rules, ranking, HOS ETAs, geometry, API validation
cd frontend && npm run lint && npm run build
```

## API

`POST /api/plan`

```json
{
  "origin": {"lat": 35.22, "lng": -101.83, "label": "Amarillo, TX"},
  "destination": {"lat": 39.74, "lng": -104.99, "label": "Denver, CO"},
  "departure": "2026-12-16T16:00:00Z",
  "load_lb": 45000,
  "interval_mi": 10
}
```

The response has `routes[]`, `recommendation` and `heatmap`:

- **`routes[]`** each have: distance, driving and total time, arrival, the timed track, checkpoints with ETA, weather and level, HOS stops, miles by level, average risk and rank.
- **`recommendation`** has `route_id` and a `reason`.
- **`heatmap`** has a GeoJSON grid with hourly arrays.

`GET /api/geocode?q=...` is the place search behind the inputs.

Validation:

- Departure must be between now and 7 days ahead, so the whole trip stays inside the forecast.
- Interval must be 10, 25 or 50.
- Origin and destination must differ.

## Structure

```
backend/routing/services/
  risk.py       thresholds, load rules, route scoring and ranking
  eta.py        truck speed factor + hours-of-service clock
  planner.py    routes -> checkpoints -> weather -> risk -> recommendation
  heatmap.py    corridor grid + hourly risk
  providers.py  OSRM / Open-Meteo / Photon clients with caching
  geo.py        haversine, interpolation, simplification, spatial index
frontend/src/
  components/MapView.tsx   MapLibre layers, popups, heatmap paint expressions, truck marker
  components/Timeline.tsx  0–48 h slider, play, layer switch, legend
  components/RouteCards.tsx, CheckpointTable.tsx, TripForm.tsx, PlaceInput.tsx
```

## Limits and next steps

- **Car routing.** OSRM's public server routes for cars and does not know truck restrictions (low bridges, hazmat). A truck profile (OSRM/Valhalla self-hosted, or a commercial truck router) would drop in behind `providers.route`.
- **Simplified HOS.** It models the 8 h break and 11 h driving limit only, not the 14 h on-duty window or 70 h cycle.
- **Hourly weather resolution.** Weather is resolved to the nearest hour and ~5 km. Short convective cells can fall between samples, which is why the 10 mi interval exists.
- **Forecast-based rerouting.** A route could be re-planned with a later departure when the best option still has Severe miles ("leave 3 h later and avoid it").
