#!/bin/bash
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y docker.io docker-compose-v2 git curl

systemctl enable --now docker
usermod -aG docker ubuntu || true

APP_DIR="/opt/business-copilot"
if [ ! -d "$APP_DIR" ]; then
  git clone "${repo_url}" "$APP_DIR"
fi

cat > "$APP_DIR/.env.aws" <<EOF
# Non-secret environment template populated by Terraform user_data.
# Complete DB passwords and ECR registry values before starting docker-compose.prod.yml.
AWS_REGION=${aws_region}
API_DB_HOST=${db_endpoint}
API_DB_PORT=5432
PGDATABASE=${db_name}
COPILOT_DB_HOST=${db_endpoint}
COPILOT_DB_PORT=5432
APP_ENV=production
LOG_LEVEL=INFO
EOF

chown -R ubuntu:ubuntu "$APP_DIR"
