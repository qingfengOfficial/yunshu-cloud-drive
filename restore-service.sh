#!/bin/bash
# 恢复云枢双版本服务（幂等）：优先挂到平台持久 supervisor（/opt/gem，冷启动自动拉起），否则退回临时 supervisor/本机启动
set -e
Y="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONF="$Y/deploy/supervisor-yunshu.conf"
if [ ! -f "$CONF" ]; then
  echo "deploy/supervisor-yunshu.conf not found; starting local editions with start-both.sh"
  bash "$Y/start-both.sh"
  exit 0
fi
mkdir -p "$Y/logs"

# 平台持久 supervisor：/opt/gem/supervisord.conf 的 include 目录位于持久层，冷启动不会丢
if [ -f /opt/gem/supervisord.conf ] && [ -d /opt/gem/supervisord ] && sudo -n test -w /opt/gem/supervisord; then
  # 清理早期写入 /runtime 临时层的同名配置，避免两个 supervisor 争抢 8088/8089
  if [ -f /runtime/vm_supervisor/services/yunshu.conf ]; then
    for p in yunshu_frpc yunshu_public yunshu_account; do
      sudo -n supervisorctl -c /etc/mcp-vm/supervisord.conf stop "$p" >/dev/null 2>&1 || true
    done
    sudo -n rm -f /runtime/vm_supervisor/services/yunshu.conf
    sudo -n supervisorctl -c /etc/mcp-vm/supervisord.conf reread >/dev/null 2>&1 || true
    sudo -n supervisorctl -c /etc/mcp-vm/supervisord.conf update >/dev/null 2>&1 || true
  fi
  sudo -n cp "$CONF" /opt/gem/supervisord/supervisord.yunshu.conf
  sudo -n chmod 644 /opt/gem/supervisord/supervisord.yunshu.conf
  sudo -n supervisorctl -c /opt/gem/supervisord.conf reread >/dev/null 2>&1 || true
  sudo -n supervisorctl -c /opt/gem/supervisord.conf update >/dev/null 2>&1 || true
  for p in yunshu_account yunshu_public yunshu_frpc; do
    sudo -n supervisorctl -c /opt/gem/supervisord.conf start "$p" >/dev/null 2>&1 || true
  done
  sudo -n supervisorctl -c /opt/gem/supervisord.conf status yunshu_account yunshu_public yunshu_frpc
  exit 0
fi

# 兼容旧环境：写入当前会话临时 supervisor（/runtime 会随环境重置清空）
if [ -f /etc/mcp-vm/supervisord.conf ]; then
  sudo -n mkdir -p /runtime/vm_supervisor/services
  sudo -n cp "$CONF" /runtime/vm_supervisor/services/yunshu.conf
  sudo -n chmod 644 /runtime/vm_supervisor/services/yunshu.conf
  sudo -n supervisorctl -c /etc/mcp-vm/supervisord.conf reread >/dev/null 2>&1 || true
  sudo -n supervisorctl -c /etc/mcp-vm/supervisord.conf update >/dev/null 2>&1 || true
  for p in yunshu_account yunshu_public yunshu_frpc; do
    sudo -n supervisorctl -c /etc/mcp-vm/supervisord.conf start "$p" >/dev/null 2>&1 || true
  done
  sudo -n supervisorctl -c /etc/mcp-vm/supervisord.conf status yunshu_account yunshu_public yunshu_frpc
  exit 0
fi

echo "no supervisor available; starting local editions with start-both.sh"
bash "$Y/start-both.sh"
