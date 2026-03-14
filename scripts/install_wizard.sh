#!/usr/bin/env bash

# Streamgatekeeper Installation Wizard
# Supported distros: Ubuntu 22.04+ (Debian), RHEL 9+ (Rocky, Alma, Fedora)
# This script performs a full server deployment from DEPLOYMENT.md.

set -e # Exit on error

# Ensure we're running with sudo/root
if [[ $EUID -ne 0 ]]; then
   echo "This script must be run as root (use sudo)."
   exit 1
fi

# Detect Distro
if [ -f /etc/os-release ]; then
    . /etc/os-release
    OS=$ID
    VERSION_ID=$VERSION_ID
else
    echo "Unsupported OS: could not detect distro."
    exit 1
fi

# Color helpers
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${BLUE}======================================================"
echo -e "   Streamgatekeeper Server Installation Wizard"
echo -e "======================================================${NC}"
echo ""

# --- 1. Prompts ---

# Deploy user
DEFAULT_USER=$SUDO_USER
if [ -z "$DEFAULT_USER" ]; then
    if [ "$OS" == "ubuntu" ] || [ "$OS" == "debian" ]; then DEFAULT_USER="ubuntu"; else DEFAULT_USER="ec2-user"; fi
fi
read -p "Deploy user (owner of app files) [$DEFAULT_USER]: " APP_USER
APP_USER=${APP_USER:-$DEFAULT_USER}

# App directory
DEFAULT_DIR="/opt/streamgatekeeper"
read -p "Installation directory [$DEFAULT_DIR]: " INSTALL_DIR
INSTALL_DIR=${INSTALL_DIR:-$DEFAULT_DIR}

# Domain / IP
read -p "Server domain or IP (for Nginx/Certs) [127.0.0.1]: " SERVER_DOMAIN
SERVER_DOMAIN=${SERVER_DOMAIN:-"127.0.0.1"}

# PostgreSQL parameters
DEFAULT_DB_NAME="appdb"
read -p "PostgreSQL database name [$DEFAULT_DB_NAME]: " DB_NAME
DB_NAME=${DB_NAME:-$DEFAULT_DB_NAME}

DEFAULT_DB_USER="appuser"
read -p "PostgreSQL database user [$DEFAULT_DB_USER]: " DB_USER
DB_USER=${DB_USER:-$DEFAULT_DB_USER}

read -s -p "PostgreSQL user password: " DB_PASSWORD
echo ""

# SECRET_KEY
GEN_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))" 2>/dev/null || openssl rand -hex 32 2>/dev/null || echo "fallback-key-$(date +%s)")
read -p "SECRET_KEY (press Enter to generate a new one): " SECRET_KEY
SECRET_KEY=${SECRET_KEY:-$GEN_KEY}

# Admin User
DEFAULT_ADMIN="admin"
read -p "Initial admin username [$DEFAULT_ADMIN]: " ADMIN_USERNAME
ADMIN_USERNAME=${ADMIN_USERNAME:-$DEFAULT_ADMIN}

read -p "Initial admin email [admin@example.com]: " ADMIN_EMAIL
ADMIN_EMAIL=${ADMIN_EMAIL:-"admin@example.com"}

read -s -p "Initial admin password: " ADMIN_PASSWORD
echo ""

# Tuning
DEFAULT_FLASK_PORT=5001
read -p "Flask port [$DEFAULT_FLASK_PORT]: " FLASK_PORT
FLASK_PORT=${FLASK_PORT:-$DEFAULT_FLASK_PORT}

DEFAULT_STREAMLIT_PORT=8501
read -p "Streamlit port [$DEFAULT_STREAMLIT_PORT]: " STREAMLIT_PORT
STREAMLIT_PORT=${STREAMLIT_PORT:-$DEFAULT_STREAMLIT_PORT}

DEFAULT_WORKERS=4
read -p "Gunicorn workers [$DEFAULT_WORKERS]: " GUNICORN_WORKERS
GUNICORN_WORKERS=${GUNICORN_WORKERS:-$DEFAULT_WORKERS}

# Nginx/HTTPS
read -p "Configure Nginx and HTTPS (via Certbot)? [y/N]: " INSTALL_NGINX
INSTALL_NGINX=${INSTALL_NGINX:-"n"}

echo -e "\n${YELLOW}Starting installation on $ID $VERSION_ID...${NC}\n"

# --- 2. Install Prerequisites ---

if [ "$OS" == "ubuntu" ] || [ "$OS" == "debian" ]; then
    echo "Installing Ubuntu/Debian packages..."
    apt update
    apt install -y nginx postgresql python3.11 python3.11-venv python3-pip git curl
    SERVICE_USER="www-data"
elif [ "$OS" == "rhel" ] || [ "$OS" == "rocky" ] || [ "$OS" == "almalinux" ] || [ "$OS" == "fedora" ]; then
    echo "Installing RHEL/Rocky packages..."
    dnf install -y nginx postgresql-server postgresql python3.11 python3-pip git curl
    if [ ! -d /var/lib/pgsql/data/base ]; then
        postgresql-setup --initdb
    fi
    systemctl enable --now postgresql
    SERVICE_USER="nginx"
else
    echo "OS $OS not explicitly supported by this script, but proceeding with 'dnf' guess..."
    dnf install -y nginx postgresql-server postgresql python3.11 python3-pip git curl
    SERVICE_USER="nginx"
fi

# --- 3. Configure PostgreSQL ---

echo "Creating database and user..."
sudo -u postgres psql -c "CREATE USER $DB_USER WITH PASSWORD '$DB_PASSWORD';" || true
sudo -u postgres psql -c "ALTER USER $DB_USER WITH PASSWORD '$DB_PASSWORD';"
sudo -u postgres psql -c "CREATE DATABASE $DB_NAME OWNER $DB_USER;" || true

# --- 4. Deploy App and Venv ---

echo "Setting up app directory at $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR"
chown "$APP_USER":"$APP_USER" "$INSTALL_DIR"

# If we're already in a repo, copy files; otherwise clone (if URL provided)
# For now, we assume we are run from the repo root or copy from current directory
if [ -f "run.py" ]; then
    echo "Copying application files from current directory..."
    cp -r . "$INSTALL_DIR/"
    chown -R "$APP_USER":"$APP_USER" "$INSTALL_DIR"
else
    echo "Could not find run.py in current directory. Please run this script from the repo root."
    exit 1
fi

cd "$INSTALL_DIR"
echo "Creating virtual environment..."
sudo -u "$APP_USER" python3.11 -m venv .venv
sudo -u "$APP_USER" .venv/bin/pip install --upgrade pip
sudo -u "$APP_USER" .venv/bin/pip install -r requirements.txt

# --- 5. Environment File ---

echo "Creating environment file at /etc/streamgatekeeper/..."
mkdir -p /etc/streamgatekeeper
ENV_FILE="/etc/streamgatekeeper/streamgatekeeper.env"

cat <<EOF > "$ENV_FILE"
DATABASE_URL=postgresql+psycopg2://$DB_USER:$DB_PASSWORD@127.0.0.1:5432/$DB_NAME
SECRET_KEY=$SECRET_KEY
FLASK_PORT=$FLASK_PORT
STREAMLIT_PORT=$STREAMLIT_PORT
GUNICORN_WORKERS=$GUNICORN_WORKERS
EOF

chown root:root "$ENV_FILE"
chmod 600 "$ENV_FILE"

# --- 6. systemd Service ---

echo "Creating systemd unit..."
SERVICE_FILE="/etc/systemd/system/streamgatekeeper.service"

cat <<EOF > "$SERVICE_FILE"
[Unit]
Description=Streamlit Gatekeeper (Gunicorn + Streamlit)
After=network.target postgresql.service

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=$ENV_FILE
ExecStart=$INSTALL_DIR/.venv/bin/python3 $INSTALL_DIR/run.py --prod
Restart=always
RestartSec=5
KillMode=control-group
TimeoutStopSec=30
StandardOutput=append:/var/log/streamgatekeeper/application.log
StandardError=append:/var/log/streamgatekeeper/error.log

[Install]
WantedBy=multi-user.target
EOF

mkdir -p /var/log/streamgatekeeper
touch /var/log/streamgatekeeper/application.log /var/log/streamgatekeeper/error.log
chown -R "$SERVICE_USER":"$SERVICE_USER" /var/log/streamgatekeeper
chmod 640 /var/log/streamgatekeeper/application.log /var/log/streamgatekeeper/error.log

# Ensure the app dir is readable by the service user
chown -R "$SERVICE_USER":"$SERVICE_USER" "$INSTALL_DIR"

# --- 7. Admin User ---

echo "Creating initial admin user..."
export $(grep -v '^#' "$ENV_FILE" | xargs)
sudo -u "$SERVICE_USER" "$INSTALL_DIR/.venv/bin/python3" "$INSTALL_DIR/scripts/manage_admin.py" create "$ADMIN_USERNAME" "$ADMIN_EMAIL" "$ADMIN_PASSWORD"

# --- 8. Nginx (Optional) ---

if [[ "$INSTALL_NGINX" =~ ^[Yy]$ ]]; then
    echo "Configuring Nginx..."
    
    if [ "$OS" == "ubuntu" ] || [ "$OS" == "debian" ]; then
        NGINX_CONF="/etc/nginx/sites-available/streamgatekeeper"
        ln -sf "$NGINX_CONF" "/etc/nginx/sites-enabled/"
    else
        NGINX_CONF="/etc/nginx/conf.d/streamgatekeeper.conf"
    fi

    cat <<EOF > "$NGINX_CONF"
# Redirect HTTP to HTTPS
server {
    listen 80;
    server_name $SERVER_DOMAIN;
    return 301 https://\$server_name\$request_uri;
}

# HTTPS
server {
    listen 443 ssl;
    server_name $SERVER_DOMAIN;

    # SSL Certs (Certbot will fill these if run)
    # ssl_certificate     /etc/letsencrypt/live/$SERVER_DOMAIN/fullchain.pem;
    # ssl_certificate_key /etc/letsencrypt/live/$SERVER_DOMAIN/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:$FLASK_PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }

    location = /auth-check {
        internal;
        proxy_pass http://127.0.0.1:$FLASK_PORT/auth-check;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
    }

    location /streamlit/ {
        auth_request /auth-check;
        proxy_pass http://127.0.0.1:$STREAMLIT_PORT/streamlit/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host \$host;
    }
}
EOF

    # Install Certbot and try to get cert if not localhost
    if [[ "$SERVER_DOMAIN" != "127.0.0.1" && "$SERVER_DOMAIN" != "localhost" ]]; then
        echo "Installing Certbot and attempting to get SSL certificate..."
        if [ "$OS" == "ubuntu" ] || [ "$OS" == "debian" ]; then
            apt install -y certbot python3-certbot-nginx
        else
            dnf install -y certbot python3-certbot-nginx
        fi
        # This might fail if the domain is not yet pointed or firewall is closed
        certbot --nginx -d "$SERVER_DOMAIN" --non-interactive --agree-tos -m "$ADMIN_EMAIL" || echo -e "${YELLOW}Certbot failed. Please check your domain DNS and firewall, then run 'certbot --nginx' manually.${NC}"
    fi

    nginx -t
    systemctl reload nginx
fi

# --- 9. Finalize ---

echo "Reloading systemd and starting service..."
systemctl daemon-reload
systemctl enable streamgatekeeper
systemctl start streamgatekeeper

echo -e "\n${GREEN}======================================================"
echo -e "   Installation Complete!"
echo -e "======================================================${NC}"
echo -e "App URL:    http://$SERVER_DOMAIN"
if [[ "$INSTALL_NGINX" =~ ^[Yy]$ ]]; then
    echo -e "Nginx URL:  https://$SERVER_DOMAIN"
fi
echo -e "Admin User: $ADMIN_USERNAME"
echo -e "Admin Pass: (the one you provided)"
echo ""
echo -e "Logs:       /var/log/streamgatekeeper/application.log"
echo -e "Service:    systemctl status streamgatekeeper"
echo -e "======================================================\n"
