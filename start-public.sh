#!/usr/bin/env bash
# 云枢 · 公共投递版（无需登录，直接上传/下载）
set -e
cd "$(dirname "$0")"
export YUNSHU_CONFIG="${YUNSHU_CONFIG:-$PWD/config.public.json}"
exec node server.js
