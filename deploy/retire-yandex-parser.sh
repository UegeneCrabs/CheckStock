#!/usr/bin/env bash
set -euo pipefail

project="${1:?Usage: retire-yandex-parser.sh COMPOSE_PROJECT}"
[[ "$project" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || { echo 'Invalid Compose project' >&2; exit 1; }

containers="$(docker ps -aq \
  --filter "label=com.docker.compose.project=$project" \
  --filter 'label=com.docker.compose.service=yandex-parser')"

while IFS= read -r container; do
  [[ -n "$container" ]] || continue
  command="$(docker inspect --format '{{json .Config.Cmd}}' "$container")"
  [[ "$command" == *'"--loop"'* ]] || continue

  echo "Disabling legacy scheduled Yandex collector $container"
  docker update --restart=no "$container" >/dev/null
  if [[ "$(docker inspect --format '{{.State.Running}}' "$container")" == true ]]; then
    docker stop --time 30 "$container" >/dev/null
  fi
  [[ "$(docker inspect --format '{{.HostConfig.RestartPolicy.Name}} {{.State.Running}}' "$container")" == 'no false' ]] || {
    echo "Legacy Yandex collector $container is still enabled" >&2
    exit 1
  }
  echo "Legacy Yandex collector $container stopped; container and volumes retained"
done <<< "$containers"
