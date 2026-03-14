# Production Deployment Guide

This guide covers deploying the app on a **Linux server** behind Nginx, with systemd. For **development** on your PC (Windows, Linux, or macOS), see **[../README.md](../README.md)** — Quick Start (Development).

---

## Table of Contents

1. [Conventions and placeholders](#1-conventions-and-placeholders)
2. [Prerequisites](#2-prerequisites)
3. [Server (Production) Deployment](#3-server-production-deployment)
4. [Docker (Production) Deployment](#4-docker-production-deployment)
5. [One-line / Wizard Install](#5-one-line--wizard-install)
6. [Environment Variables Reference](#6-environment-variables-reference)
7. [Troubleshooting](#7-troubleshooting)

---

## 1. Conventions and placeholders

### Users and privileges


| Context                                           | User                                                  | How to run                                   |
| ------------------------------------------------- | ----------------------------------------------------- | -------------------------------------------- |
| **Initial setup** (install packages, create dirs) | `root` or your user with `sudo`                       | `sudo <command>`                             |
| **Deploy app** (clone, pip install)               | Your deploy user (e.g. `ubuntu`, `ec2-user`, `admin`) | Run as yourself; use `sudo` only when needed |
| **Service runtime**                               | `www-data` (Ubuntu/Debian) or `nginx` (RHEL/Rocky)    | systemd runs the app as this user            |


**Replace in this guide:**

- `YOUR_USER` — Your SSH/deploy username (e.g. `ubuntu` on Ubuntu, `ec2-user` on Amazon Linux)
- `your-domain.example.com` — Your actual domain or server IP
- `appuser` / `strongpassword` — Your PostgreSQL user and password
- `appdb` — Your PostgreSQL database name

### Paths used (adjust if you change them)


| Path                                         | Purpose                                    |
| -------------------------------------------- | ------------------------------------------ |
| `/opt/streamgatekeeper`                      | App installation directory                 |
| `/etc/streamgatekeeper/streamgatekeeper.env` | Environment variables (secrets)            |
| `/var/log/streamgatekeeper/`                 | Log files (`application.log`, `error.log`) |


### Supported distros

- **Ubuntu 22.04 / Debian 12** — Uses `www-data` for the service user, `apt` for packages
- **RHEL 9 / Rocky Linux 9 / Fedora** — Uses `nginx` for the service user, `dnf` for packages

---

## 2. Prerequisites

Install Nginx, PostgreSQL, and Python on your server. Use the commands for your distro.

### Ubuntu 22.04 / Debian 12

```bash
# Run as root or with sudo
sudo apt update
sudo apt install -y nginx postgresql python3.11 python3.11-venv python3-pip git
```

### RHEL 9 / Rocky Linux 9 / Fedora

```bash
# Run as root or with sudo
sudo dnf install -y nginx postgresql-server postgresql python3.11 python3-pip git
sudo postgresql-setup --initdb   # RHEL/Rocky only: initialize PostgreSQL
sudo systemctl enable --now postgresql
```

### Create PostgreSQL database and user

```bash
# Switch to postgres user and create DB + user
sudo -u postgres psql -c "CREATE USER appuser WITH PASSWORD 'strongpassword';"
sudo -u postgres psql -c "CREATE DATABASE appdb OWNER appuser;"
```

Replace `appuser`, `strongpassword`, and `appdb` with your values.

---

## 3. Server (Production) Deployment

The app runs with `python3 run.py --prod` and expects Nginx to proxy Flask and Streamlit (under `/streamlit/`). In production mode, **Flask is served by Gunicorn** (WSGI) with multiple workers; Streamlit runs via its own server.

### 3.1 Install app and dependencies

**Who:** Log in as `YOUR_USER` (e.g. `ubuntu`, `ec2-user`). Use `sudo` only where shown.

```bash
# 1. Create app directory (root owns it, then give it to your user)
sudo mkdir -p /opt/streamgatekeeper
sudo chown YOUR_USER:YOUR_USER /opt/streamgatekeeper
# Example: sudo chown ubuntu:ubuntu /opt/streamgatekeeper

# 2. Clone and install
cd /opt/streamgatekeeper
git clone https://github.com/ramadlana/streamlit-starter .
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3.2 Environment file (production)

**Who:** Run with `sudo` to create and edit the env file.

```bash
sudo mkdir -p /etc/streamgatekeeper
sudo nano /etc/streamgatekeeper/streamgatekeeper.env
```

Paste this and replace the placeholders:

```bash
DATABASE_URL=postgresql+psycopg2://appuser:strongpassword@127.0.0.1:5432/appdb
SECRET_KEY=replace-with-a-long-random-secret
FLASK_PORT=5001
STREAMLIT_PORT=8501
GUNICORN_WORKERS=4
```

`GUNICORN_WORKERS` controls the number of Gunicorn worker processes (default: 4). Adjust to 2–4 × CPU cores for your server.

Generate a strong `SECRET_KEY` (e.g. `python3 -c "import secrets; print(secrets.token_hex(32))"`) and paste it in place of `replace-with-a-long-random-secret`.

Secure the file:

```bash
sudo chown root:root /etc/streamgatekeeper/streamgatekeeper.env
sudo chmod 600 /etc/streamgatekeeper/streamgatekeeper.env
```

**Important:** The app will not start in production without a valid `SECRET_KEY`.

### 3.3 Create admin user (once)

**Who:** As `YOUR_USER`, with venv activated and env loaded.

```bash
cd /opt/streamgatekeeper
source .venv/bin/activate
export $(grep -v '^#' /etc/streamgatekeeper/streamgatekeeper.env | xargs)
python3 scripts/manage_admin.py create admin admin@example.com YourSecurePassword123
```

Replace `admin`, `admin@example.com`, and `YourSecurePassword123` with your admin credentials.

### 3.4 systemd unit

**Who:** Run with `sudo`. Create the service file so the app runs on boot and restarts on failure.

**Service user by distro:**

- **Ubuntu/Debian:** `www-data`
- **RHEL/Rocky/Fedora:** `nginx`

Create the file:

```bash
sudo nano /etc/systemd/system/streamgatekeeper.service
```

Paste the contents below. **If you use RHEL/Rocky/Fedora**, change `User=www-data` and `Group=www-data` to `User=nginx` and `Group=nginx`.

```ini
[Unit]
Description=Streamlit Gatekeeper (Gunicorn + Streamlit)
After=network.target

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/opt/streamgatekeeper
EnvironmentFile=/etc/streamgatekeeper/streamgatekeeper.env
ExecStart=/opt/streamgatekeeper/.venv/bin/python3 /opt/streamgatekeeper/run.py --prod
Restart=always
RestartSec=5
KillMode=control-group
TimeoutStopSec=30

# Log to separate files (Gunicorn/Flask, Streamlit, and run.py; children inherit parent stdout/stderr)
StandardOutput=append:/var/log/streamgatekeeper/application.log
StandardError=append:/var/log/streamgatekeeper/error.log

[Install]
WantedBy=multi-user.target
```

**Create log directory and files** (use `www-data` on Ubuntu/Debian, `nginx` on RHEL/Rocky/Fedora):

```bash
# Ubuntu/Debian
sudo mkdir -p /var/log/streamgatekeeper
sudo touch /var/log/streamgatekeeper/application.log /var/log/streamgatekeeper/error.log
sudo chown -R www-data:www-data /var/log/streamgatekeeper
sudo chmod 640 /var/log/streamgatekeeper/application.log /var/log/streamgatekeeper/error.log

# RHEL/Rocky/Fedora: use nginx instead of www-data
# sudo chown -R nginx:nginx /var/log/streamgatekeeper
```

**Ensure the service user can read the app.** On first install, the app is owned by `YOUR_USER`. Either:

```bash
# Option A: Give service user read access (recommended)
sudo chown -R www-data:www-data /opt/streamgatekeeper
# RHEL/Rocky/Fedora: sudo chown -R nginx:nginx /opt/streamgatekeeper

# Option B: Add service user to your group and make dir group-readable
# sudo usermod -a -G YOUR_USER www-data
# chmod -R g+rX /opt/streamgatekeeper
```

**Enable and start:**

```bash
sudo systemctl daemon-reload
sudo systemctl enable streamgatekeeper
sudo systemctl start streamgatekeeper
sudo systemctl status streamgatekeeper
```

You should see `active (running)`. If not, check `sudo journalctl -u streamgatekeeper -n 50` or `tail -f /var/log/streamgatekeeper/error.log`.

### 3.4.1 Optional: logrotate

To prevent unbounded log growth, create `/etc/logrotate.d/streamgatekeeper`. For example:

```bash
sudo nano /etc/logrotate.d/streamgatekeeper
```

Paste the configuration below, save, and exit:

```conf
/var/log/streamgatekeeper/application.log
/var/log/streamgatekeeper/error.log {
    daily
    rotate 14
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
}
```

- **daily** — rotate every day
- **rotate 14** — keep 14 days of logs
- **compress** — gzip rotated files
- **delaycompress** — compress on next rotation (keeps current rotated file readable)
- **copytruncate** — copy then truncate in place (no service restart needed)
- **missingok** — do not error if log file is missing
- **notifempty** — skip rotation if log is empty

To test the config (dry run): `sudo logrotate -d /etc/logrotate.d/streamgatekeeper`

### 3.5 Nginx configuration (HTTPS)

**Who:** Run with `sudo`. Nginx serves the app over HTTPS and proxies to Flask and Streamlit. HTTP is redirected to HTTPS.

**Step 1 — Install certbot** (if not installed):

```bash
# Ubuntu/Debian
sudo apt install -y certbot python3-certbot-nginx

# RHEL/Rocky/Fedora
sudo dnf install -y certbot python3-certbot-nginx
```

**Step 2 — Obtain TLS certificate** (replace `your-domain.example.com`):

```bash
sudo certbot certonly --nginx -d your-domain.example.com
```

Certificates are saved under `/etc/letsencrypt/live/your-domain.example.com/`.

**Step 3 — Create Nginx config file:** Ubuntu/Debian: `sudo nano /etc/nginx/sites-available/streamgatekeeper` then `sudo ln -sf /etc/nginx/sites-available/streamgatekeeper /etc/nginx/sites-enabled/`. RHEL/Rocky/Fedora: `sudo nano /etc/nginx/conf.d/streamgatekeeper.conf`. Replace every `your-domain.example.com` in the config below with your domain.

```nginx
# Redirect HTTP to HTTPS
server {
    listen 80;
    server_name your-domain.example.com;
    return 301 https://$server_name$request_uri;
}

# HTTPS
server {
    listen 443 ssl;
    server_name your-domain.example.com;

    ssl_certificate     /etc/letsencrypt/live/your-domain.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.example.com/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;
    ssl_ciphers         ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384;

    location / {
        proxy_pass http://127.0.0.1:5001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location = /auth-check {
        internal;
        proxy_pass http://127.0.0.1:5001/auth-check;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
    }

    location /streamlit/ {
        auth_request /auth-check;
        proxy_pass http://127.0.0.1:8501/streamlit/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
}
```

**Step 4 — Test and reload Nginx:**

```bash
sudo nginx -t
sudo systemctl reload nginx
```

### 3.6 Production checklist

(See [Server Deployment](#3-server-production-deployment) above for manual steps, or use the [Docker](#4-docker-production-deployment) or [Wizard](#5-one-line--wizard-install) options below.)

| Step | Action                                                                                   |
| ---- | ---------------------------------------------------------------------------------------- |
| 1    | Install Nginx, PostgreSQL, Python 3.10+ (see [Prerequisites](#2-prerequisites))          |
| 2    | Create PostgreSQL user and database                                                      |
| 3    | Deploy app to `/opt/streamgatekeeper`, create venv, `pip install -r requirements.txt`    |
| 4    | Create env file at `/etc/streamgatekeeper/streamgatekeeper.env`; secure with `chmod 600` |
| 5    | Create first admin: `python3 scripts/manage_admin.py create admin ...`                   |
| 6    | Create systemd unit, log dirs, enable and start `streamgatekeeper`                       |
| 7    | Obtain TLS certs (certbot), configure Nginx, reload Nginx                                |
| 8    | Open [https://your-domain.example.com](https://your-domain.example.com) and log in       |


---

## 4. Docker (Production) Deployment

This is the recommended way to deploy if you want a reproducible environment and easy management of dependencies.

### 4.1 Quick Start (Docker)

1. **Clone the repository** to your server.
2. **Copy the environment template**:
   ```bash
   cp .env.example .env
   ```
3. **Configure `.env`**: Generate a `SECRET_KEY` and set your `POSTGRES_PASSWORD`.
   ```bash
   # Generate a secret key
   python3 -c "import secrets; print(secrets.token_hex(32))"
   ```
4. **Run the stack**:
   ```bash
   docker compose up -d
   ```
5. **Create the first admin user**:
   ```bash
   docker compose exec app python3 scripts/manage_admin.py create admin admin@example.com YourSecurePassword123
   ```

### 4.2 Production Nginx Integration

For production, you **must** use Nginx as a reverse proxy to handle HTTPS and to protect the Streamlit dashboard via Flask authentication.

#### Option A: Host Nginx (Recommended)

Use this if you already have Nginx installed on your server or want to manage it outside of Docker.

1. **Run Docker Compose** as described in 4.1. Only port 5001 (Flask) is published to the host by default.
2. **Install Nginx** on the host:
   - **Ubuntu/Debian**: `sudo apt install nginx`
   - **RHEL/Rocky**: `sudo dnf install nginx`
3. **Create Nginx config**: Create `/etc/nginx/sites-available/streamgatekeeper` (Ubuntu) or `/etc/nginx/conf.d/streamgatekeeper.conf` (RHEL).
   ```nginx
   server {
       listen 80;
       server_name your-domain.com;

       location / {
           proxy_pass http://127.0.0.1:5001;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
       }

       location = /auth-check {
           internal;
           proxy_pass http://127.0.0.1:5001/auth-check;
           proxy_pass_request_body off;
           proxy_set_header Content-Length "";
       }

       location /streamlit/ {
           auth_request /auth-check;
           proxy_pass http://127.0.0.1:8501/streamlit/;
           proxy_http_version 1.1;
           proxy_set_header Upgrade $http_upgrade;
           proxy_set_header Connection "upgrade";
           proxy_set_header Host $host;
       }
   }
   ```
4. **Enable and Reload**: `sudo nginx -t && sudo systemctl reload nginx`.
5. **HTTPS**: Use `sudo certbot --nginx -d your-domain.com` to add TLS.

#### Option B: Nginx as a Compose Service

Use this if you want everything managed by Docker.

1. **Use the Nginx override file**:
   Instead of just `docker-compose.yml`, use both the base file and the Nginx override:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.nginx.yml up -d
   ```
2. **Configure `nginx/streamgatekeeper.conf`**: The template in the `nginx/` directory is already pre-configured to work with the Docker service name `app`.
3. **Summary**: Port 80 (and 443) will be exposed by the Nginx container, which will then route traffic to the app container.

---

## 5. One-line / Wizard Install

For bare-metal installs on **Ubuntu** or **RHEL-based** systems (Rocky, Alma, Fedora), we provide an interactive installation wizard that handles everything: packages, database, venv, environment, systemd, and Nginx.

### How to use

1. **Clone the repo** to your server.
2. **Run the wizard** as root:
   ```bash
   sudo ./scripts/install_wizard.sh
   ```
3. **Follow the prompts**: The script will ask for:
   - Deploy user and installation path.
   - Database name and password.
   - Initial admin credentials.
   - Domain name for Nginx and SSL.

The script is idempotent and can be safely re-run to update the configuration or the admin user.

---

## 6. Environment Variables Reference


| Variable           | Required   | Default         | Description                                                                  |
| ------------------ | ---------- | --------------- | ---------------------------------------------------------------------------- |
| `DATABASE_URL`     | Yes*       | —               | Full PostgreSQL URL, e.g. `postgresql+psycopg2://user:pass@host:5432/dbname` |
| `DB_USER`          | Yes*       | —               | PostgreSQL user (if not using `DATABASE_URL`)                                |
| `DB_PASSWORD`      | Yes*       | —               | PostgreSQL password                                                          |
| `DB_HOST`          | Yes*       | —               | PostgreSQL host                                                              |
| `DB_PORT`          | Yes*       | —               | PostgreSQL port                                                              |
| `DB_NAME`          | Yes*       | —               | Database name                                                                |
| `SECRET_KEY`       | Yes (prod) | —               | Flask secret; **must** set in production                                     |
| `FLASK_PORT`       | No         | `5001`          | Port for Flask (Gunicorn bind address)                                       |
| `STREAMLIT_PORT`   | No         | `8501`          | Port for Streamlit                                                           |
| `GUNICORN_WORKERS` | No         | `4`             | Number of Gunicorn worker processes (prod only)                              |
| `FLASK_DEBUG`      | No         | Set by run mode | `False` for `run.py --prod`                                                  |


 Provide either `DATABASE_URL` or all of `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME`.

---

## 7. Troubleshooting

### Missing PostgreSQL configuration

Set either `DATABASE_URL` or all of `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME`. Ensure the database and user exist and the server is reachable.

### SECRET_KEY / production boot error

In production (`run.py --prod`), `FLASK_DEBUG` is off and `SECRET_KEY` is required. Set a long random value in your env file.

### Session resets or “session expired” on forms

Use a stable `SECRET_KEY` across restarts. For forms, ensure every POST form includes the CSRF token:  
`<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`.

### Streamlit not loading in production

- Ensure Nginx is proxying `/streamlit/` to `http://127.0.0.1:8501/streamlit/` with WebSocket headers (`Upgrade`, `Connection`).
- Ensure the app is started with `run.py --prod` so Streamlit uses `--server.baseUrlPath /streamlit/`.
- Check that the systemd service is running: `sudo systemctl status streamgatekeeper`.

### 502 Bad Gateway

Flask or Streamlit is not listening. Check:

- `systemctl status streamgatekeeper`
- Ports 5001 and 8501: `ss -tlnp | grep -E '5001|8501'` (Linux)
- Logs: `journalctl -u streamgatekeeper -f` (systemd journal), `tail -f /var/log/streamgatekeeper/application.log` (stdout), or `tail -f /var/log/streamgatekeeper/error.log` (stderr)

### After code or env changes

```bash
cd /opt/streamgatekeeper
source .venv/bin/activate
git pull
pip install -r requirements.txt   # if deps changed
sudo systemctl restart streamgatekeeper
```

If the app dir is owned by `www-data` (see [3.4](#34-systemd-unit)), run `git pull` and `pip install` with `sudo -u www-data` or switch to that user first.

---

## See also

- [../README.md](../README.md) — development quick start, routes, project layout
- [AGENTS.md](AGENTS.md) — repo map and playbooks for contributors
- [FRAMEWORK_REFERENCE.md](FRAMEWORK_REFERENCE.md) — auth, roles, adding pages, architecture, design system

