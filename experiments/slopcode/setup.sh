#!/bin/bash
# Prepare a fresh machine: bubblewrap, the fixed package environment, the pinned problem set.
# Paths can be overridden for testing: SLOPCODE_VENV, SLOPCODE_DIR.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
venv=${SLOPCODE_VENV:-/opt/slopcode-venv}
dir=${SLOPCODE_DIR:-/srv/slopcode}
repo=$(sed -n 's/^problems_repo = "\(.*\)"/\1/p' "$here/config.toml")
commit=$(sed -n 's/^problems_commit = "\(.*\)"/\1/p' "$here/config.toml")

command -v bwrap >/dev/null || { apt-get update -qq; apt-get install -y -qq bubblewrap >/dev/null; }

if [ ! -x "$venv/bin/python" ]; then
  uv venv -q --python /usr/local/bin/python3.13 "$venv"
  uv pip install -q --python "$venv/bin/python" -r "$here/requirements.lock"
fi

mkdir -p "$dir" && chmod 700 "$dir"
[ -d "$dir/problems" ] || git clone -q "$repo" "$dir/problems"
git -C "$dir/problems" checkout -q "$commit"
echo "ready: $("$venv/bin/python" -V), problems at $(git -C "$dir/problems" rev-parse --short HEAD), $(bwrap --version)"
