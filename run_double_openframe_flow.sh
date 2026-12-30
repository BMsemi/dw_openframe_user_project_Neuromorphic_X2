#!/usr/bin/env bash
# Convenience entry point for existing callers. ChipFoundry CLI owns the run.
set -euo pipefail
cd "$(dirname "$0")"
design=double_wide_openframe_project_wrapper
case ${1:-harden} in
    test) exec cf verify --all ;;
    gl)
        if [[ -n ${2:-} ]]; then
            [[ "$2" =~ ^[[:alnum:]][[:alnum:]_-]*$ ]] || { echo "Invalid tag" >&2; exit 2; }
            cmp -s "openlane/$design/runs/$2/final/pnl/$design.pnl.v" "verilog/gl/$design.v" || {
                echo "The exported gate netlist does not match $2" >&2
                exit 1
            }
        fi
        exec cf verify --all --sim gl
        ;;
    harden)
        tag=${2:-X2_$(date -u +%Y%m%d_%H%M%S)}
        [[ "$tag" =~ ^[[:alnum:]][[:alnum:]_-]*$ ]] || { echo "Invalid tag" >&2; exit 2; }
        [[ ! -e "openlane/$design/runs/$tag" ]] || { echo "Choose a fresh tag" >&2; exit 2; }
        python3 -B scripts/fetch_x2.py --ensure
        export PYTHONPATH="$PWD/openlane${PYTHONPATH:+:$PYTHONPATH}"
        exec cf harden "$design" --use-nix --tag "$tag"
        ;;
    *) echo "Usage: bash run_double_openframe_flow.sh [test|harden [TAG]|gl [TAG]]" >&2; exit 2 ;;
esac
