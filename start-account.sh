#!/usr/bin/env bash
# 云枢 · 账户空间版（必须登录，按账号隔离空间）
set -e
cd "$(dirname "$0")"
export YUNSHU_CONFIG="${YUNSHU_CONFIG:-$PWD/config.json}"
exec node server.js
