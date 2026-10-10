# 🛡️ BurnoutShield — Complete Deployment Guide

## Table of Contents
1. [Local Setup & Testing](#1-local-setup--testing)
2. [Deploy Server to Render (Free)](#2-deploy-server-to-render-free)
3. [Deploy Server to Railway](#3-deploy-server-to-railway)
4. [Deploy Server to VPS (Linux)](#4-deploy-server-to-vps-linux)
5. [Build Desktop Client (.exe)](#5-build-desktop-client-exe)
6. [Configure Clients to Use Server](#6-configure-clients-to-use-server)
7. [Multi-Machine Usage Flow](#7-multi-machine-usage-flow)
8. [Security Checklist](#8-security-checklist)

---

## 1. Local Setup & Testing

### Install Dependencies
```bash
cd burnout_v2/
pip install -r requirements.txt
```

### Run the Desktop App (standalone)
```bash
python main.py
```

### Run Server + Desktop Together (local distributed test)
```bash
# Terminal 1 — Start server
uvicorn server:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2 — Start client pointing to local server
BURNOUT_SERVER_URL=http://localhost:8000 python main.py
```

### Demo Credentials
| Role     | Username | Password  | Company   |
|----------|----------|-----------|-----------|
| Admin    | admin    | admin123  | DemoCorp  |
| Employee | alice    | emp123    | DemoCorp  |
| Guest    | (any name, no password needed) | — | — |

### API Explorer (Swagger UI)
While server is running: open `http://localhost:8000/docs`

---

## 2. Deploy Server to Render (Free)

Render offers a free tier — perfect for demos and small teams.

### Step-by-Step

**Step 1 — Push code to GitHub**
```bash
# Create a GitHub repository, then:
git init
git add .
git commit -m "BurnoutShield v2"
git remote add origin https://github.com/YOUR_USERNAME/burnoutshield.git
git push -u origin main
```

**Step 2 — Create Render account**
- Go to https://render.com → Sign Up (free)

**Step 3 — New Web Service**
- Dashboard → "New +" → "Web Service"
- Connect your GitHub repo
- Set these values:

| Field | Value |
|-------|-------|
| Name | `burnoutshield-api` |
| Region | Choose nearest |
| Branch | `main` |
| Build Command | `pip install fastapi uvicorn pydantic` |
| Start Command | `uvicorn server:app --host 0.0.0.0 --port $PORT` |
| Plan | Free |

**Step 4 — Set Environment Variables**
In Render → Environment tab:
```
BURNOUT_SECRET   =  your-secret-key-change-this
SERVER_DB_PATH   =  /tmp/burnout_server.db
```

**Step 5 — Deploy**
- Click "Create Web Service"
- Wait ~2 minutes for build
- Your URL will be: `https://burnoutshield-api.onrender.com`

**Step 6 — Test deployment**
```bash
curl https://burnoutshield-api.onrender.com/api/ping
# Response: {"status":"ok","version":"2.0.0",...}
```

> ⚠️ **Note**: Free Render instances sleep after 15 minutes of inactivity.
> For production, upgrade to Render Starter ($7/month) or use Railway.

---

## 3. Deploy Server to Railway

Railway provides a more reliable free tier with persistent storage.

### Step-by-Step

**Step 1 — Install Railway CLI**
```bash
npm install -g @railway/cli
railway login
```

**Step 2 — Create project**
```bash
cd burnout_v2/
railway init
railway up
```

**Step 3 — Set environment variables**
```bash
railway variables set BURNOUT_SECRET=your-secret-key
railway variables set SERVER_DB_PATH=/data/burnout.db
```

**Step 4 — Add persistent volume** (for database)
- Railway Dashboard → Your service → "Volumes"
- Add volume: Mount path `/data`

**Step 5 — Get your URL**
```bash
railway domain
# Prints: https://burnoutshield-production.up.railway.app
```

**Step 6 — Test**
```bash
curl https://burnoutshield-production.up.railway.app/api/ping
```

---

## 4. Deploy Server to VPS (Linux)

For full control (AWS EC2, DigitalOcean, Hetzner, etc.)

### Prerequisites
- Ubuntu 22.04 VPS
- Domain name (optional but recommended)

### Step-by-Step

**Step 1 — SSH into your server**
```bash
ssh ubuntu@YOUR_SERVER_IP
```

**Step 2 — Install dependencies**
```bash
sudo apt update && sudo apt install -y python3-pip python3-venv nginx certbot python3-certbot-nginx
```

**Step 3 — Upload and install app**
```bash
# Upload from local machine
scp -r burnout_v2/ ubuntu@YOUR_IP:~/burnoutshield/

# On server
cd ~/burnoutshield/
python3 -m venv venv
source venv/bin/activate
pip install fastapi uvicorn pydantic
```

**Step 4 — Create systemd service**
```bash
sudo nano /etc/systemd/system/burnoutshield.service
```
Paste:
```ini
[Unit]
Description=BurnoutShield API Server
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/burnoutshield
Environment="BURNOUT_SECRET=your-very-secret-key-change-this"
Environment="SERVER_DB_PATH=/home/ubuntu/burnoutshield/burnout.db"
ExecStart=/home/ubuntu/burnoutshield/venv/bin/uvicorn server:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

**Step 5 — Start service**
```bash
sudo systemctl daemon-reload
sudo systemctl enable burnoutshield
sudo systemctl start burnoutshield
sudo systemctl status burnoutshield
```

**Step 6 — Configure Nginx reverse proxy**
```bash
sudo nano /etc/nginx/sites-available/burnoutshield
```
Paste:
```nginx
server {
    listen 80;
    server_name YOUR_DOMAIN_OR_IP;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        client_max_body_size 10M;
    }
}
```
```bash
sudo ln -s /etc/nginx/sites-available/burnoutshield /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

**Step 7 — Add SSL (HTTPS)** (requires domain)
```bash
sudo certbot --nginx -d yourdomain.com
```

**Step 8 — Test**
```bash
curl http://YOUR_IP/api/ping
# or
curl https://yourdomain.com/api/ping
```

---

## 5. Build Desktop Client (.exe)

### Windows

**Step 1 — Install PyInstaller**
```bash
pip install pyinstaller
```

**Step 2 — Build**
```bash
cd burnout_v2/
pyinstaller --onefile --windowed --name BurnoutShield \
  --add-data "ml_model.pkl;." \
  --hidden-import sklearn.ensemble._forest \
  --hidden-import sklearn.tree._classes \
  main.py
```

**Step 3 — Output**
```
dist/BurnoutShield.exe
```

**Step 4 — Configure server URL**
Users set the server URL before running (or you bake it in):
```bash
# Option A: Environment variable (user sets it)
set BURNOUT_SERVER_URL=https://your-server.onrender.com
BurnoutShield.exe

# Option B: Create BurnoutShield.bat launcher
@echo off
set BURNOUT_SERVER_URL=https://your-server.onrender.com
start BurnoutShield.exe
```

### macOS
```bash
pyinstaller --onefile --windowed --name BurnoutShield \
  --add-data "ml_model.pkl:." \
  main.py
# Output: dist/BurnoutShield.app
```

### Linux
```bash
pyinstaller --onefile --name BurnoutShield \
  --add-data "ml_model.pkl:." \
  main.py
# Output: dist/BurnoutShield
```

---

## 6. Configure Clients to Use Server

Each machine that runs the desktop app needs to know the server URL.

### Method A: Environment Variable (Recommended)
```bash
# Windows (set permanently via System Properties → Advanced → Environment Variables)
BURNOUT_SERVER_URL = https://your-app.onrender.com

# macOS/Linux (~/.bashrc or ~/.zshrc)
export BURNOUT_SERVER_URL=https://your-app.onrender.com
```

### Method B: .env file (coming in v2.1)
Create `burnoutshield.env` next to the executable:
```ini
BURNOUT_SERVER_URL=https://your-app.onrender.com
```

### Method C: Launcher script
Create `launch.bat` (Windows):
```batch
@echo off
set BURNOUT_SERVER_URL=https://your-company-server.onrender.com
start "" "BurnoutShield.exe"
```

---

## 7. Multi-Machine Usage Flow

```
┌─────────────────────────────────────────────────────────────┐
│                    DEPLOYMENT TOPOLOGY                      │
│                                                             │
│  Machine A (Admin)            Cloud Server                  │
│  ┌──────────────────┐    ┌──────────────────────────┐       │
│  │  BurnoutShield   │───▶│  FastAPI + SQLite        │       │
│  │  (Admin Login)   │    │  /api/risk   (push)      │       │
│  │  Dashboard shows │◀───│  /api/company/employees  │       │
│  │  all employees   │    │  (admin pulls)           │       │
│  └──────────────────┘    └──────────────────────────┘       │
│                                    ▲  ▲  ▲                  │
│  Machine B (Employee 1)            │  │  │                  │
│  ┌──────────────────┐              │  │  │                  │
│  │  BurnoutShield   │──────────────┘  │  │                  │
│  │  (Employee Login)│                  │  │                  │
│  └──────────────────┘                  │  │                  │
│                                        │  │                  │
│  Machine C (Employee 2)                │  │                  │
│  ┌──────────────────┐                  │  │                  │
│  │  BurnoutShield   │──────────────────┘  │                  │
│  └──────────────────┘                     │                  │
│                                           │                  │
│  Machine D (Employee 3 — Remote)          │                  │
│  ┌──────────────────┐                     │                  │
│  │  BurnoutShield   │─────────────────────┘                  │
│  └──────────────────┘                                        │
└─────────────────────────────────────────────────────────────┘
```

### Setup Flow for a New Company
1. **Admin** → Register company at `/api/register/company` (or via app)
2. **Admin** → Login → Generate invite keys (one per employee)
3. **Employees** → Download `BurnoutShield.exe` + `launch.bat`
4. **Employees** → Run app → Employee tab → Register with their invite key
5. **Admin** → Dashboard shows all employees' risk scores in real-time
6. **Risk data** syncs from every machine to cloud every 30 seconds

---

## 8. Security Checklist

Before production deployment:

- [ ] Change `BURNOUT_SECRET` to a long random string (32+ chars)
- [ ] Use HTTPS (SSL certificate via Let's Encrypt / Cloudflare)
- [ ] Set `SERVER_DB_PATH` to a persistent volume (not `/tmp`)
- [ ] Enable Nginx rate limiting (prevent brute force)
- [ ] Set up database backups (daily cron job)
- [ ] Review CORS settings in `server.py` (restrict `allow_origins`)
- [ ] Use PostgreSQL instead of SQLite for high-traffic deployments
- [ ] Enable server-side logs monitoring (Render/Railway provide this)

### Nginx Rate Limiting (add to nginx.conf)
```nginx
http {
    limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;

    server {
        location /api/ {
            limit_req zone=api burst=20 nodelay;
            proxy_pass http://127.0.0.1:8000;
        }
    }
}
```

### PostgreSQL Migration (production)
```bash
pip install asyncpg databases psycopg2-binary
# Set env var:
DATABASE_URL=postgresql://user:pass@host:5432/burnoutshield
```

---

## Need Help?

- API docs: `https://your-server/docs` (Swagger UI auto-generated)
- Health check: `https://your-server/api/ping`
- Server logs: `journalctl -u burnoutshield -f` (VPS) or dashboard (Render/Railway)
