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

## Zoom-adaptive named square grid

32/16/8/4/2/1 km map cells (64 km legacy API support), aligned to a fixed EPSG:5179 origin. Each cell is named for the legal eup/myeon/dong with the largest positive polygon intersection area. For repeated winning names within the same legal-dong identity and scale, stable north-to-south, west-to-east numbering is assigned across the entire boundary grid, not the viewport, month or filter. Cells without published boundary intersection are marked with a district and grid coordinate fallback. The displayed names use the original boundary snapshot, not current administrative-code names. Labels at grid centers, ranked cells, region/metric/month filters and drilldown are supported.

Trades are located first by exact current district code, legal dong/ri and normalized parcel number matched to public store records (coordinates from the same parcel, not surveyed apartment positions; ambiguous coordinate clusters more than 120 m apart on either axis are excluded). Missing matches use a legal-dong representative point or public store centroid; remaining unmatched trades use the district representative point. Counts for all three precision levels are explicitly shown. This is **not** an apartment-level surveyed map. Every trade is assigned once; cancellations are retained but excluded from active medians. Grid values are computed from complete cells and actual trades, never medians of medians. Region drilldown displays the whole district trend separately from its cell-specific count.

Sources:
- [MOLIT legal boundary standard data](https://www.data.go.kr/data/15029173/standard.do), KOGL Type 1; 2023-07-29 VWorld polygons transformed and simplified in [pinned public GeoJSON](https://github.com/KnellBalm/kr-admin-geojson/tree/3a859f2a45be8acf8237d9eefd9565f99cc603da). Later administrative changes are not reflected in these boundary names.
- [SEMAS public store file](https://www.data.go.kr/data/15083033/fileData.do), 2026-09 snapshot, for parcel and dong representative coordinates.
- [MOLIT apartment trade API](https://www.data.go.kr/data/15126469/openapi.do), address and transaction amounts.

Reproduce location references using the source ZIP and pinned GeoJSON (save as ignored files under data/raw):
1. Run python -m app.parcel_source <store.zip> <candidates.csv> to extract only parcel/coordinate columns.
2. Apply sql/spatial.sql to an existing database, then run python -m app.spatial_seed --boundary /srv/data/raw/legal-emd.geojson --parcels /srv/data/raw/estate-parcel-candidates-202609.csv --backfill as the owner inside the ETL container.
3. Apply sql/grid.sql, restart API, and verify monthly totals and labels at all scales before deploying frontend. Fresh databases initialize both schema files; reference loading is an explicit setup step.
4. Scheduled MOLIT ingestion preserves the normalized parcel number for new records, and the fixed reference tables are reused. Refresh references when newer authoritative data is available.

The API reader executes a fixed parameterized aggregate function; it cannot read individual trade or parcel records.