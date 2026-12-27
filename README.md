# Factory monitoring project

This folder contains two independent workflows. The original files in the
parent `D:\Factory.rtsp` folder are not changed.

## Setup

From PowerShell in this folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set `FACTORY_RTSP_URL` and `ASBESTOS_RTSP_URL` to the
appropriate camera streams. Keep camera credentials in this local file; do
not commit or share it.

## Factory monitoring dashboard

Open two PowerShell windows in this folder. In the first:

```powershell
.\.venv\Scripts\Activate.ps1
python .\FactoryMonitoring\app.py
```

In the second:

```powershell
.\.venv\Scripts\Activate.ps1
python .\FactoryMonitoring\cuttingmachine2_copy.py
```

Open `http://127.0.0.1:5000` for the dashboard. The detector sends status to
that local API. Its database and generated `cut_log.json` are in
`FactoryMonitoring\data`.

## Asbestos cutting workflow

Run the API and detector in separate PowerShell windows:

```powershell
.\.venv\Scripts\Activate.ps1
python .\AsbestosCutting\api.py
```

```powershell
.\.venv\Scripts\Activate.ps1
python .\AsbestosCutting\cutting_rtsp.py
```

The API listens on `http://127.0.0.1:5001`; its database is in
`AsbestosCutting\data`.

`cutting_rtsp.py` is configured to use the included `segmentation.pt` because
the referenced `machineBest.pt` was not included. The model loads, but its
detection classes and counting accuracy may differ from the original model.

## JSON import utility

Run `FactoryMonitoring\json_to_db.py` only after a `cut_log.json` has been
created. It clears the `cutting_events` and `monitoring_summary` tables before
importing, so back up `FactoryMonitoring\data\factory_monitoring.db` first if
you need to preserve its current records.
