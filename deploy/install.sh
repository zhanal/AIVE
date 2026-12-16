#!/usr/bin/env bash
# Native Linux deployment, after provisioning the VM and DNS separately.
# Checkout: /opt/aive/app. Prerequisites: Python >=3.12 with venv, Node >=22,
# npm, FFmpeg (libx264 + libass), Caddy >=2.8, systemd, curl, util-linux.
# Configure /etc/aive/{backend,caddy}.env from the examples before running.
# A hosted Google OAuth web client must allow https://DOMAIN/oauth/youtube/callback.
set -euo pipefail
umask 077
[[ $EUID -eq 0 ]] || { echo "Run as root on the deployment server." >&2; exit 1; }
app=/opt/aive/app
[[ "$(realpath "$(dirname "$0")/..")" == "$app" ]] || { echo "Place this checkout at $app first." >&2; exit 1; }
for executable in python3 npm ffmpeg ffprobe caddy systemctl curl runuser; do
    command -v "$executable" >/dev/null || { echo "Missing prerequisite: $executable" >&2; exit 1; }
done
[[ -x /usr/bin/node ]] || { echo "Install Node at /usr/bin/node." >&2; exit 1; }
python3 -c 'import sys; assert sys.version_info >= (3,12), "Python >=3.12 required"'
/usr/bin/node -e 'if (+process.versions.node.split(".")[0] < 22) process.exit(1)'
for service in aive-api aive-worker aive-web; do
    if systemctl is-active --quiet "$service"; then
        echo "Initial installation only: $service is running. Schedule a stopped-worker deployment before updating." >&2; exit 1
    fi
done
for config in /etc/aive/backend.env /etc/aive/caddy.env; do
    [[ -s "$config" ]] || { echo "Configure $config first, using deploy/*.env.example." >&2; exit 1; }
    chmod 600 "$config"
    chown root:root "$config"
done
if grep -q 'editor.example.com' /etc/aive/backend.env /etc/aive/caddy.env; then
    echo "Replace the example hostname in both environment files." >&2; exit 1
fi
grep -qE '^AIVE_PASSWORD_HASH=.+$' /etc/aive/caddy.env || { echo "Set a Caddy password hash first." >&2; exit 1; }
caddy validate --config "$app/deploy/Caddyfile" --adapter caddyfile --envfile /etc/aive/caddy.env
id aive >/dev/null 2>&1 || useradd --system --home-dir /var/lib/aive --shell /usr/sbin/nologin aive
install -d -o aive -g aive -m 700 /var/lib/aive /var/lib/aive/private /var/lib/aive/cache
chown -R aive:aive /opt/aive/app
python3 -m venv /opt/aive/venv
chown -R aive:aive /opt/aive/venv
runuser -u aive -- /opt/aive/venv/bin/python -m pip install -r "$app/backend/requirements.txt"
runuser -u aive -- bash -c 'cd /opt/aive/app/frontend && npm ci && NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_API_BASE_URL= npm run build'
install -d -o aive -g aive -m 700 "$app/frontend/.next/cache"
install -m 644 "$app"/deploy/aive-*.service /etc/systemd/system/
install -d -m 755 /etc/systemd/system/caddy.service.d
install -m 644 "$app/deploy/caddy-aive.conf" /etc/systemd/system/caddy.service.d/aive.conf
# Preserve an existing proxy configuration rather than silently replacing it.
if [[ -f /etc/caddy/Caddyfile && ! -f /etc/caddy/Caddyfile.before-aive ]]; then
    cp -p /etc/caddy/Caddyfile /etc/caddy/Caddyfile.before-aive
fi
install -m 644 "$app/deploy/Caddyfile" /etc/caddy/Caddyfile
systemctl daemon-reload
systemctl unmask caddy.service
systemctl enable aive-api aive-worker aive-web caddy
systemctl restart aive-api aive-worker aive-web caddy
curl --fail --retry 12 --retry-connrefused --retry-delay 2 http://127.0.0.1:8000/health
echo "Services started. Check authenticated HTTPS access, audio, export and OAuth before sharing the URL."
