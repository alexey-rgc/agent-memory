#!/bin/sh
set -eu
umask 077
here=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
for py in "${PYTHON:-}" python3 python3.11 python3.12 python3.13 python3.14; do
  if [ -n "$py" ] && "$py" -E -B -S -c 'import sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
    exec "$py" -E -B -S "$here/app/manage.py" install "$@"
  fi
done
if command -v uv >/dev/null && py=$(uv python find --offline 3.11 2>/dev/null); then
  exec "$py" -E -B -S "$here/app/manage.py" install "$@"
fi
echo 'Install Python 3.11+ first (e.g. uv python install 3.11), then rerun.' >&2
exit 1
