#!/usr/bin/env bash
# Optionally copy a completed CF build to a new directory for inspection.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
d=double_wide_openframe_project_wrapper
tag=${1:?Usage: scripts/sync_views_from_run.sh TAG [new output directory]}
[[ "$tag" =~ ^[[:alnum:]][[:alnum:]_-]*$ ]] || { echo "Invalid tag" >&2; exit 2; }
run="$root/openlane/$d/runs/$tag"
out=${2:-"$root/build/$tag"}
seed=("$run"/*-x2-seed)
verify=("$run"/*-x2-verify)
if [[ ${#seed[@]} != 1 || ${#verify[@]} != 1 || ! -s "${seed[0]}/x2_routes.json" ||
      ! -s "${verify[0]}/state_out.json" || ! -s "$run/final/lef/$d.lef" ||
      ! -s "$run/final/gds/$d.gds" ]]; then
    echo "Expected a completed CF run with X2.Seed and X2.Verify" >&2
    exit 1
fi
mkdir -p "$(dirname "$out")"
mkdir "$out"
cp -R "$run/final/." "$out/"
mkdir "$out/verification"
cp "${seed[0]}"/{x2_routes.json,x2_resistance.json,X2_tap_comparison.csv} "$out/verification/"
cp "${verify[0]}"/{analog.json,power.json,x2_connections.json,*.log} "$out/verification/"
echo "Exported $tag to $out"
