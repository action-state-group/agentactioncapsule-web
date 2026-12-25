#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# The Google tag on the served pages: build the image, copy out the tree nginx serves, and check
# every HTML page in it (tools/google_tag.mjs check). Used by google-tag.yml and scripts/check.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
image="aacweb-google-tag:check"
out="$(mktemp -d)"
trap 'rm -rf "$out"; [ -n "${cid:-}" ] && docker rm -f "$cid" >/dev/null' EXIT
docker build -q -t "$image" . >/dev/null
cid="$(docker create "$image")"
docker cp "$cid:/usr/share/nginx/html/." "$out/"
node tools/google_tag.mjs check "$out"
