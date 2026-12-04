# Deploy BurnoutShield with Streamlit

The Streamlit entry point is `streamlit_app.py`. The root `requirements.txt`
installs the Streamlit runtime dependencies; the legacy desktop/API dependencies
are kept separately in `requirements-desktop.txt`.

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Open `http://localhost:8501`. On a fresh database the app seeds demo accounts:

- Employee: `alice` / `emp123`
- Admin: `DemoCorp` / `admin` / `admin123`
- Guest: choose **Personal Guest**

Change or remove demo credentials before exposing a deployment publicly.

## Streamlit Community Cloud

1. Push the repository to GitHub.
2. In [Streamlit Community Cloud](https://share.streamlit.io), create an app from
   the repository and select `streamlit_app.py` as the main file.
3. Deploy. Streamlit installs dependencies from the root `requirements.txt`.

The app also works on other Streamlit hosts that install `requirements.txt` and
start `streamlit run streamlit_app.py --server.address 0.0.0.0 --server.port $PORT`.

## Runtime data

By default, the SQLite database is `burnout.db` in the project directory. Set
`BURNOUT_DB_PATH` to use another writable path. Local SQLite files are ignored by
Git. Many hosted app filesystems are ephemeral, so use a persistent volume or a
managed database if records must survive redeployments or restarts.

The deployment needs `streamlit_app.py`, `database.py`, `config.py`,
`ml_engine.py`, `ml_model.pkl`, `requirements.txt`, and
`requirements_streamlit.txt`. Keep `.streamlit/config.toml` for the supplied
theme and server configuration.
