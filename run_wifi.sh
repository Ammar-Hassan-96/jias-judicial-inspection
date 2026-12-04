#!/usr/bin/env bash
# Starts JIAS WITH Wi-Fi access for phones/tablets (HTTPS + one-time pairing code). Use only on a trusted private network.
cd "$(dirname "$0")"
command -v openssl >/dev/null || { echo "openssl is required for HTTPS (free). Install it first."; exit 1; }
export JIAS_LAN=1
exec bash run.sh
