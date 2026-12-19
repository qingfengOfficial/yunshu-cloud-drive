#!/bin/bash
# 恢复云枢双版本服务（幂等）：有平台 supervisor 配置时重挂托管，否则在本机启动双版本
set -e
Y="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ ! -f "$Y/deploy/supervisor-yunshu.conf" ]; then
  echo "deploy/supervisor-yunshu.conf not found; starting local editions with start-both.sh"
  bash "$Y/start-both.sh"
  exit 0
fi
mkdir -p "$Y/logs"
sudo -n mkdir -p /runtime/vm_supervisor/services
sudo -n cp "$Y/deploy/supervisor-yunshu.conf" /runtime/vm_supervisor/services/yunshu.conf
sudo -n chmod 644 /runtime/vm_supervisor/services/yunshu.conf
sudo -n supervisorctl -c /etc/mcp-vm/supervisord.conf reread >/dev/null 2>&1 || true
sudo -n supervisorctl -c /etc/mcp-vm/supervisord.conf update >/dev/null 2>&1 || true
for p in yunshu_account yunshu_public yunshu_frpc; do
  sudo -n supervisorctl -c /etc/mcp-vm/supervisord.conf start "$p" >/dev/null 2>&1 || true
done
sudo -n supervisorctl -c /etc/mcp-vm/supervisord.conf status yunshu_account yunshu_public yunshu_frpc
