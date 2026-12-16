#!/usr/bin/env bash
# Run on the new Ubuntu 24.04 x64 server before deploy/install.sh.
# Installs native runtimes from Ubuntu, NodeSource and Caddy's signed repositories.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Run as root on the deployment server." >&2; exit 1; }
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 && $(dpkg --print-architecture) == amd64 ]] || {
    echo "This bootstrap supports Ubuntu 24.04 amd64." >&2; exit 1
}
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl gnupg python3 python3-venv ffmpeg libespeak-ng1
install -d -m 755 /etc/apt/keyrings
curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key | gpg --dearmor --yes -o /etc/apt/keyrings/nodesource.gpg
echo 'deb [arch=amd64 signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_24.x nodistro main' > /etc/apt/sources.list.d/nodesource.list
curl -fsSL https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor --yes -o /etc/apt/keyrings/caddy.gpg
echo 'deb [signed-by=/etc/apt/keyrings/caddy.gpg] https://dl.cloudsmith.io/public/caddy/stable/deb/debian any-version main' > /etc/apt/sources.list.d/caddy-stable.list
chmod 644 /etc/apt/keyrings/*.gpg
# Do not serve the package's default website before the authenticated config exists.
systemctl mask caddy.service
apt-get update
apt-get install -y --no-install-recommends nodejs caddy
if [[ ! -e /swapfile ]]; then
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
    swapon /swapfile
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
echo 'vm.swappiness=10' > /etc/sysctl.d/90-aive-memory.conf
sysctl -p /etc/sysctl.d/90-aive-memory.conf
python3 --version
node --version
caddy version
echo 'Runtimes installed. Configure /etc/aive/*.env, then run deploy/install.sh.'
