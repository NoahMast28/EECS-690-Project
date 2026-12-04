#!/usr/bin/env bash
set -euo pipefail

export PROXY_URL="https://nao-proxy.onrender.com"
export PROXY_TOKEN="eQCq7LszQVwEbJgBJV3AEbncZZ-kq-CWjsfoK3fsm-k"
export NAO_IP="10.117.35.236"

python3 bridge/nao_bridge.py
