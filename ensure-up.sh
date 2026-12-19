#!/bin/bash
# 一条命令：检查并恢复云枢（账户版 8088 / 公共版 8089 / 隧道）
# 本地已健康则直接退出；否则调用 restore-service.sh
Y="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
code=$(curl -s -o /dev/null -m 3 -w '%{http_code}' http://127.0.0.1:8088/health 2>/dev/null)
if [ "$code" = "200" ]; then
  echo "already up (account 200)"
  exit 0
fi
echo "down (code=$code) -> restoring"
bash "$Y/restore-service.sh"
