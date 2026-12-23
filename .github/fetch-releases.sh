#!/bin/bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Fetch every published release for web/site.py. Usage: fetch-releases.sh DIR     needs gh, GH_TOKEN and GH_REPO
set -euo pipefail
mkdir -p "$1"
gh api --paginate "repos/$GH_REPO/releases" --jq '.[] | select(.draft | not) | [.tag_name, .published_at[:10], .html_url] | @tsv' |
while IFS=$'\t' read -r tag date url; do
  [[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-beta[0-9]{2})?$ ]] || { echo "skipping $tag"; continue; }
  gh release download "$tag" -D "$1/$tag" -p '*.ufw' -p SHA256SUMS < /dev/null
  jq -n --arg date "$date" --arg url "$url" '{date: $date, url: $url}' > "$1/$tag/release.json"; echo "$tag"
done
