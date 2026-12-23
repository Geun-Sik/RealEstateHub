# RealEstateHub | 전국 부동산 데이터 허브

국토교통부 아파트 매매 실거래 계약 자료 → Airflow → XML 수집/원천 보존 → PostgreSQL/PostGIS → FastAPI → Leaflet.
거래가 중위값, 면적당 중위값(만원/㎡), 거래량과 해제 거래를 분리하고 지역/계약월별 수집 완료 여부를 표시한다. 시세 예측이나 공식 통계가 아니다.

## Data and reproducibility
- [MOLIT apartment trade API](https://www.data.go.kr/data/15126469/openapi.do): API access approval required. LAWD_CD first five digits, DEAL_YMD contract month.
- Region dimension: public SEMAS store-data 2026-09 snapshot (https://www.data.go.kr/data/15083033/fileData.do). 5-digit district codes; shop-count-weighted representative coordinates, not apartment locations. Geography follows this snapshot; historical administrative-code changes require an explicit versioned crosswalk, so backfill initially starts 2026-09.
- Raw response pages compressed with SHA256. Pagination totals and region/month checked. Every district/month is an atomic replacement, not append-only; cancelled contracts retained but excluded from active-price metrics. Identical records are preserved as occurrences because the API has no guaranteed unique contract ID. Same normalized multiset is idempotent; failed extraction leaves prior data intact.
- Public view only aggregates, never individual contract rows. No API key or database connection exposed. Partial coverage and no-data states are distinct from a genuine zero.

## Run
1. Copy .env.example to .env and insert approved MOLIT_API_KEY; choose a unique DB password for real deployment. Never commit .env.
2. docker compose up -d db api
3. docker compose --profile worker run --rm worker python -m app.pipeline --seed
4. docker compose --profile worker run --rm worker python -m app.pipeline --month 202611 --code 11110
5. Use --all instead of --code for the entire region dimension.
6. Optional scheduler: docker compose --profile airflow up -d airflow. Verify permission for data/raw, then unpause realestatehub_apartment_contracts. Refresh current and previous month daily; older historical backfills separately. Keep API/DB/Airflow private.

Local map http://localhost:8097/ ; Airflow http://localhost:8087/ (optional).
Run unit tests in worker container with the tests directory mounted read-only. Do not expose administrative services.

## Verified integration 2026-12-23
Four contract months (Sep–Dec 2026), 256 regions × 4 = 1,024 successful partitions, 128,044 received rows, 4,078 cancelled, 123,966 active. Database total and each partition match the source counts. Dec is incomplete and report delay can revise prior months. API runs under a read-only database role without permission to read the individual silver.trade table.

Live demo: https://gsleelab.com/realestate/ (read-only aggregate API; no raw records or management endpoints exposed).

## Zoom-adaptive square grid
Grid mode uses a fixed EPSG:5179 origin and 32/16/8/4 km map cells (the API also supports 64 km for compatibility). Each district representative point is assigned to exactly one half-open cell. Every cell contains all transactions for included districts, regardless of the clipped viewport; medians are recomputed from actual active transactions, not from district median values. Grid cells are district-level aggregate proxies, not apartment-level geocoding. Region/metric/month filters, zoom subdivision, ranked cells and drill-down into districts are supported. The API reader executes a fixed, parameterized aggregate function; it cannot read individual raw trades.
Validated November 2026: 37/98/166/208/247 cells across the five scales, all 256 districts and exactly 33,798 active trades at every scale. Median differences against raw-transaction regrouping: zero. Evidence: evidence/grid-2026-12-23.json.
