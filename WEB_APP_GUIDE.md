# BurnoutShield Web App

The existing PyQt desktop application remains available through `main.py`. The browser application is a separate FastAPI entry point in `web_app.py` with static assets in `web/`.

## Run locally

Install the web dependencies, then start the web entry point from this directory. The web-specific dependency file pins scikit-learn to the version recorded in the shipped model; the original desktop requirements file is unchanged.

```powershell
python -m pip install -r web-requirements.txt
python -m uvicorn web_app:app --host 127.0.0.1 --port 8010
```

Open `http://127.0.0.1:8010`. The existing API server can continue to run separately as `uvicorn server:app`; it is not required by this browser app.

Demo accounts are seeded by the original database initializer when its local database is first created:

- Employee: `alice` / `emp123`
- Admin: company `DemoCorp`, username `admin`, password `admin123`
- Personal: enter a display name; no password is required

## Preserved behavior

- The shipped `ml_model.pkl` is loaded directly and used with `BurnoutMLEngine.predict_risk`; the web entry point does not invoke the existing training fallback.
- All nine original features, feature order, prediction defaults, scoring, and risk thresholds are retained.
- Accounts, invite keys, risk history, alerts, and summary calculations use the existing `database.py` module and its SQLite store.
- Employee invite registration, company/admin registration, personal guest access, role-specific dashboards, trend history, alerts, employee details, invite generation, and CSV/HTML exports are available in the browser.
- Existing desktop source, model, deployment files, database file, and Git metadata in this output copy are preserved. New web files are added alongside them.

## Browser monitoring scope

Monitoring starts only after the user presses **Start monitoring**. The page counts browser-observable keyboard and pointer events while it is open and creates the same nine feature names expected by the model. It never stores or sends the typed characters. Password-field keystrokes are excluded. Aggregated feature values are sent to the local Python backend every five seconds; each score is stored in the existing risk history.

The browser cannot observe activity in other applications or while the user is away from this page. The original feature called `app_switch_count` counts input gaps of at least two seconds (rather than actual OS app changes); the web app retains that calculation and labels it “Activity gaps.” Browser key timing and pointer movement also come from the page context, so their distributions can differ from desktop-wide measurements. The model and scoring code are unchanged, but prediction inputs can differ because the collection scope is narrower.

## Storage and deployment notes

`web_app.py` uses the existing `config.DB_PATH`, which points to the current operating-system user's `.burnoutshield/burnout.db`. A local desktop run therefore shares its account and risk history with the desktop app. Set `BURNOUT_WEB_DB_PATH` to choose a separate persistent SQLite file; this is also useful for a fresh deployment or test run. On a hosted service, the default path resolves under the service account, so that host's database and model file must be persisted and deployed with the application.

Sessions are held in the single Uvicorn process and expire in the browser cookie after 12 hours; a server restart signs users out. Run one worker for this SQLite/in-memory-session setup. For an internet-facing deployment, use HTTPS and a reverse proxy configured so the application can detect the HTTPS scheme, and use persistent storage for the SQLite database. The included `server.py` remains a separate sync API with its own database; this new web entry point does not silently merge the two databases.
