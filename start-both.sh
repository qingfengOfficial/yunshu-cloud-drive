#!/usr/bin/env bash
# 同时启动两个版本：账户版 8088，公共版 8089
set -e
cd "$(dirname "$0")"
mkdir -p logs
nohup bash start-account.sh > logs/account.log 2>&1 & echo $! > logs/account.pid
nohup bash start-public.sh  > logs/public.log  2>&1 & echo $! > logs/public.pid
echo "账户版: http://127.0.0.1:8088/  (pid $(cat logs/account.pid))"
echo "公共版: http://127.0.0.1:8089/  (pid $(cat logs/public.pid))"
