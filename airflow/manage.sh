#!/usr/bin/env bash
set -euo pipefail

script=$(realpath -- "${BASH_SOURCE[0]}")
directory=$(dirname -- "$script")
account=databuild_airflow
roles=(api-server scheduler dag-processor)
health_url=http://127.0.0.1:8080/api/v2/monitor/health

fail() { echo "DataBuild Airflow: $*" >&2; exit 1; }
unit() { printf 'databuild-airflow-%s.service\n' "$1"; }
description() { printf 'DataBuild Airflow %s (%s)\n' "$1" "$directory"; }
active() { systemctl is-active --quiet "$(unit "$1")"; }

load_environment() {
    [[ $(id -un) == "$account" ]] || fail "expected Linux user $account."
    # The Windows SQL Server is reached through the host gateway in WSL NAT mode.
    if [[ -z ${DATABUILD_SQL_HOST:-} && $(wslinfo --networking-mode) == nat ]]; then
        DATABUILD_SQL_HOST=$(ip -4 route show default | awk 'NR == 1 { print $3 }')
        [[ -n $DATABUILD_SQL_HOST ]] || fail 'no IPv4 gateway was found for WSL NAT.'
        export DATABUILD_SQL_HOST
    fi
    source "$directory/env.sh"
    [[ $AIRFLOW__API__HOST == 127.0.0.1 && $AIRFLOW__API__PORT == 8080 ]] ||
        fail 'the Windows launcher requires the Airflow API on 127.0.0.1:8080.'
    unset DATABUILD_SCHEDULE
}

check_unit_owner() {
    local state
    state=$(systemctl show --property=LoadState --value "$(unit "$1")")
    if [[ $state != not-found && $(systemctl show --property=Description --value "$(unit "$1")") != "$(description "$1")" ]]; then
        fail "$(unit "$1") belongs to another installation."
    fi
}

start_postgres() {
    if ! pg_ctlcluster 16 main status >/dev/null 2>&1; then
        systemctl start postgresql@16-main.service
    fi
    for ((attempt=0; attempt<30; attempt++)); do
        if pg_isready -q -h /var/run/postgresql -p 5432; then return; fi
        sleep 1
    done
    fail 'PostgreSQL 16 did not become ready on the local socket.'
}

healthy() {
    local status
    status=$(curl -fsS --noproxy '*' --max-time 2 "$health_url" 2>/dev/null) || return 1
    python3 -c 'import json, sys
try:
    info = json.load(sys.stdin)
    sys.exit(not all(info.get(k, {}).get("status") == "healthy"
                     for k in ("metadatabase", "scheduler", "dag_processor")))
except (AttributeError, ValueError):
    sys.exit(1)' <<< "$status"
}

start_airflow() {
    local role current_args
    local -a started=()
    for role in "${roles[@]}"; do
        active "$role" && continue
        current_args=$(ps -u "$account" -o args= || true)
        if grep -Eq "(^|[ /])airflow[[:space:]]+($role|standalone)([[:space:]]|$)" <<< "$current_args"; then
            fail "an unmanaged Airflow $role or standalone is running. Stop it in the session that started it."
        fi
        if [[ $role == api-server && -n $(ss -ltnH 'sport = :8080') ]]; then
            fail 'port 8080 is already in use inside Ubuntu.'
        fi
    done

    start_postgres
    runuser -u "$account" -- bash "$script" check-db

    rollback() {
        if ((${#started[@]})); then systemctl stop "${started[@]}" || true; fi
    }
    trap rollback EXIT
    for role in "${roles[@]}"; do
        if ! active "$role"; then
            systemd-run --quiet --collect --unit="$(unit "$role")" --description="$(description "$role")" \
                --uid="$account" --working-directory="$directory" --service-type=exec \
                --property=KillMode=mixed --property=TimeoutStopSec=90s \
                /usr/bin/bash "$script" run "$role"
            started+=("$(unit "$role")")
        fi
    done

    for ((attempt=0; attempt<60; attempt++)); do
        if active api-server && active scheduler && active dag-processor && healthy; then
            trap - EXIT
            echo 'DataBuild Airflow is healthy on http://127.0.0.1:8080.'
            return
        fi
        sleep 2
    done
    fail 'the services did not become healthy. Inspect the DataBuild Airflow units with journalctl.'
}

case ${1:-} in
    start|stop)
        [[ $EUID == 0 ]] || fail 'use the Windows launcher to manage the Linux services.'
        exec 9>/run/databuild-airflow.lock
        flock 9
        for role in "${roles[@]}"; do check_unit_owner "$role"; done
        if [[ $1 == start ]]; then
            start_airflow
        else
            # Stop producing and scheduling work before taking the execution API offline.
            for role in dag-processor scheduler api-server; do
                if [[ $(systemctl show --property=LoadState --value "$(unit "$role")") != not-found ]]; then
                    systemctl stop "$(unit "$role")"
                fi
            done
            echo 'DataBuild Airflow stopped. PostgreSQL was left running.'
        fi
        ;;
    check-db)
        load_environment
        exec airflow db check
        ;;
    run)
        load_environment
        case ${2:-} in
            api-server) exec airflow api-server --host 127.0.0.1 --port 8080 ;;
            scheduler|dag-processor) exec airflow "$2" ;;
            *) fail 'unknown Airflow component.' ;;
        esac
        ;;
    hold)
        load_environment
        exec 9>"$AIRFLOW_HOME/.windows-keepalive.lock"
        flock -n 9 || exit 0
        while active api-server || active scheduler || active dag-processor; do sleep 3; done
        ;;
    *) fail 'expected start or stop.' ;;
esac
