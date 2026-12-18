By default, the bootstrap downloads the daily peak of gross electricity consumption in France (RTE, via
ODRÉ, Licence Ouverte 2.0): see `rte_peak` in `src/data_module/energy_data.py`.

To use another series, drop it here as `energy.csv` (a date column + a numeric consumption column, hourly or
daily) before the first `./start.sh`. Column names are set at the top of `src/data_module/energy_data.py`
(`DATE_COL`, `TARGET`). Offline, the bootstrap generates a synthetic daily series.
