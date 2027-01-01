#!/bin/bash
# Starts Almirah at https://<this computer>:8443.
# Only the settings it needs are passed on. The two Claude keys go to planner.py alone: it takes them out of the
# environment, so the WhatsApp connection and the local model never get them.
set -e
cd "$(dirname "$0")"
get() { local v; v=$([ -f .env ] && sed -n "s/^$1=//p" .env | tail -1 || true); echo "${v:-${!1}}"; }  # .env, or else the environment
export AGENT_CLAUDE_MODEL="$(get AGENT_CLAUDE_MODEL)" AGENT_API_KEY="$(get AGENT_API_KEY)"
if [ "$AGENT_CLAUDE_MODEL" != off ]; then export AGENT_CLAUDE_TOKEN="$(get CLAUDE_CODE_OAUTH_TOKEN)"; fi
unset CLAUDE_CODE_OAUTH_TOKEN
export FRONT_SOCKET="$(get FRONT_SOCKET)"  # optional, see app/wa_link.py
export PYTHONUNBUFFERED=1  # problems show up in the log straight away
umask 077
export VAULT_PRIVATE="${VAULT_PRIVATE:-$PWD/private}"; mkdir -p "$VAULT_PRIVATE"
IP=${ALMIRAH_ADDRESS:-$([ -n "$IN_DOCKER" ] && echo 127.0.0.1 || hostname -I 2>/dev/null | cut -d' ' -f1)}
IP=${IP:-$(ipconfig getifaddr en0 2>/dev/null || echo 127.0.0.1)}
if [ ! -f "$VAULT_PRIVATE/cert.pem" ]; then
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -pkeyopt ec_param_enc:named_curve -nodes -days 800 -subj "/CN=Almirah" \
    -addext "subjectAltName=IP:$IP,DNS:$(hostname -s).local" -keyout "$VAULT_PRIVATE/key.pem" -out "$VAULT_PRIVATE/cert.pem" 2>/dev/null
fi
cd app
WHERE=$IP; [ -n "$IN_DOCKER" ] && [ -z "$ALMIRAH_ADDRESS" ] && WHERE="<this computer's address>"
echo "Almirah: https://$WHERE:${ALMIRAH_PORT:-${VAULT_PORT:-8443}}"
exec ../.venv/bin/uvicorn main:app --host 0.0.0.0 --port "${VAULT_PORT:-8443}" \
  --ssl-keyfile "$VAULT_PRIVATE/key.pem" --ssl-certfile "$VAULT_PRIVATE/cert.pem" --no-access-log
