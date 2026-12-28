#!/usr/bin/env bash
# Export a successful staged X2 build to a fresh directory for comparison.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
d=double_wide_openframe_project_wrapper
runs=${X2_RUNS_DIR:-"$root/openlane/$d/runs"}
tag=${1:?Usage: scripts/sync_views_from_run.sh TAG [new output directory]}
[[ "$tag" =~ ^[[:alnum:]][[:alnum:]_-]*$ ]] || exit 2
out=${2:-"$root/build/$tag"}
fixed="$runs/${tag}_FIXED"
[[ -f "$fixed/exit_code" && $(cat "$fixed/exit_code") == 0 && -d "$runs/$tag/final" ]] || {
    echo "A completed X2 run with passing checks is required" >&2
    exit 1
}
mkdir -p "$(dirname "$out")"
mkdir "$out"
cp -R "$runs/$tag/final/." "$out/"
mkdir -p "$out/lef" "$out/verification"
cp "$fixed/$d.lef" "$out/lef/"
cp "$fixed"/*.json "$fixed"/*.csv "$fixed"/*.log "$out/verification/"
echo "Exported $tag to $out"
