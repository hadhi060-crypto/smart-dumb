# Frontend apps

| App | Folder | Dev URL | For | Needs permission |
|---|---|---|---|---|
| AI Review Portal | frontend/ai-review | http://localhost:5173 | AI reviewers | events.view |
| Corporation Dashboard | frontend/corporation | http://localhost:5174 | municipal officers | incidents.view (actions need cases.* / incidents.manage / reports.manage) |
| Public site (PWA) | frontend/public | http://localhost:5175 | citizens, no account | none |

Run one: `cd frontend && npm install && cd <app> && npm run dev` (backend must be running on port 5000; Vite proxies /api to it).
Test: `npm test` inside the app. Build: `npm run build`.
Apps import only from `frontend/shared`. The UI never decides approval, acceptance or verification; it renders what the API returns.
Map: Leaflet + OpenStreetMap tiles (internet needed). Centre: VITE_MAP_LAT / VITE_MAP_LON / VITE_MAP_ZOOM.
Public PWA: manifest + service worker in frontend/public/public; the worker never caches /api and reports are not queued offline.
