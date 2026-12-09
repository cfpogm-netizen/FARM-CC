# Sections Architecture

Modular domain layout separating animals and crops into independent frontend and backend packages:

- `sections/Animals/_shared/`: Shared multi-species engine (`frontend/` views, helpers, modals, bindings; `backend/` queries, calculations, routes).
- `sections/Animals/Cows/`: Cattle section (`frontend/` 6-tab modules + `components/`; `backend/` queries, calculations, routes).
- `sections/Animals/Sheep/`: Sheep program extension (`frontend/` + `backend/`).
- `sections/Crops/`: Crop & forage section (`frontend/` + `backend/`).

All existing routes, database tables, and `preload/` helpers remain preserved.
