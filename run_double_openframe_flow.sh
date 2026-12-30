#!/usr/bin/env bash
# X2 GEN1 on the 63 GPIO Double-Wide frame. Run with bash from the repository.
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
design=double_wide_openframe_project_wrapper
cfg="openlane/$design"
cd "$root"
if [[ ${1:-} != --inside ]]; then
    python3 -B scripts/fetch_x2.py --ensure
    image=${X2_IMAGE:-ghcr.io/librelane/librelane:2.4.6}
    revision=${PDK_COMMIT:-0fe599b2afb6708d281543108caf8310912f54af}
    pdk=${PDK_ROOT:-$HOME/.ciel}
    if [[ ! -d "$pdk/sky130A/libs.tech" ]]; then
        pdk="$pdk/ciel/sky130/versions/$revision"
    fi
    [[ -f "$pdk/sky130A/libs.tech/openlane/config.tcl" ]] || {
        echo "Set PDK_ROOT to the installed sky130A parent or Ciel cache" >&2
        exit 2
    }
    runs=${X2_RUNS_DIR:-$root/$cfg/runs}
    mkdir -p "$runs" "$root/$cfg/runs"
    runs=$(cd "$runs" && pwd)
    exec docker run --rm -u "$(id -u):$(id -g)" \
        -v "$root:/design" -v "$runs:/design/$cfg/runs" -v "$pdk:/pdk:ro" \
        -e HOME=/tmp -e PDK_ROOT=/pdk -e PDK=sky130A -e PYTHONUNBUFFERED=1 \
        -e X2_COMPACT_DRC="${X2_COMPACT_DRC:-0}" \
        -e X2_TILE_MCON="${X2_TILE_MCON:-0}" -e X2_JOBS="${X2_JOBS:-1}" -w /design "$image" bash run_double_openframe_flow.sh --inside "$@"
fi
shift
mode=${1:-harden}
tag=${2:-X2_$(date -u +%Y%m%d_%H%M%S)}
[[ "$tag" =~ ^[[:alnum:]][[:alnum:]_-]*$ ]] || { echo "Invalid tag" >&2; exit 2; }
python3 -B verification/test_x2_plan.py
python3 -B verification/test_x2_resistance.py
python3 -B verification/test_x2_wells.py
python3 -B verification/test_x2_wrapper.py verilog/beh_model/Neuromorphic_X2_wb_beh.v
if [[ $mode == test ]]; then exit 0; fi
gate_check() {
    local run=$root/$cfg/runs/$tag
    local netlist="$run/final/nl/$design.nl.v"
    if [[ ! -s "$netlist" ]]; then
        local candidates=("$run"/*-openroad-detailedrouting/"$design.nl.v")
        [[ ${#candidates[@]} == 1 && -s ${candidates[0]} ]] || {
            echo "Missing final or routed netlist for $tag" >&2
            return 1
        }
        netlist=${candidates[0]}
    fi
    python3 -B "$root/verification/test_x2_gl.py" "$netlist" /pdk/sky130A
}
if [[ $mode == gl ]]; then
    gate_check
    exit 0
fi
[[ $mode == harden ]] || { echo "Usage: bash run_double_openframe_flow.sh [test|gl TAG|harden [TAG]]" >&2; exit 2; }
cd "$cfg"
pre="${tag}_PDN"
fixed="runs/${tag}_FIXED"
tree="${tag}_CTS"
global="${tag}_GRT"
for path in "runs/$pre" "$fixed" "runs/$tree" "runs/$global" "runs/$tag"; do
    [[ ! -e "$path" ]] || { echo "Choose a new run tag. $path already exists." >&2; exit 2; }
done
mkdir -p "$fixed"
lane=(python3 -B "$root/verification/x2_librelane.py" --manual-pdk --pdk-root /pdk -p sky130A -j "${X2_JOBS:-1}" --condensed)
"${lane[@]}" --run-tag "$pre" --to Odb.ApplyDEFTemplate config.json 2>&1 | tee "$fixed/pre.log"
state=(runs/"$pre"/*-odb-applydeftemplate/state_out.json)
[[ ${#state[@]} == 1 && -s ${state[0]} ]]
openroad -exit -python x2_seed.py "${state[0]}" "$fixed" 2>&1 | tee "$fixed/seed.log"
grep -qx X2_ROUTE_COMPLETE "$fixed/seed.log"
python3 -B "$root/verification/estimate_x2_resistance.py" "$fixed/x2_routes.json" "$fixed/x2_resistance.json"
python3 -B "$root/verification/compare_x2_taps.py" "$fixed/x2_routes.json" "$fixed/X2_tap_comparison.csv"
if [[ ${X2_TILE_MCON:-0} == 1 || ${X2_COMPACT_DRC:-0} == 1 ]]; then
    deck="$PWD/$fixed/sky130A_mcon_tiles.drc"
    python3 -B "$root/verification/prepare_mcon_tiles.py" /pdk/sky130A/libs.tech/klayout/drc/sky130A_mr.drc "$deck"
    lane+=(-c "KLAYOUT_DRC_RUNSET=$deck")
fi
"${lane[@]}" --from OpenROAD.GlobalPlacement --with-initial-state "$fixed/state.json" \
    --to OpenROAD.CTS --run-tag "$tree" config.json 2>&1 | tee "$fixed/cts.log"
cts=(runs/"$tree"/*-openroad-cts/state_out.json)
[[ ${#cts[@]} == 1 && -s ${cts[0]} ]]
openroad -exit -python x2_digital.py "${cts[0]}" "$fixed/digital" 2>&1 | tee "$fixed/digital.log"
grep -qx X2_DIGITAL_COMPLETE "$fixed/digital.log"
"${lane[@]}" --from OpenROAD.STAMidPNR-1 --with-initial-state "$fixed/digital/state.json" \
    --to OpenROAD.STAMidPNR-3 --run-tag "$global" config.json 2>&1 | tee "$fixed/grt.log"
grt=(runs/"$global"/*-openroad-stamidpnr-3/state_out.json)
[[ ${#grt[@]} == 1 && -s ${grt[0]} ]]
openroad -exit -python x2_local_taps.py "${grt[0]}" "$fixed/wellties" 2>&1 | tee "$fixed/wellties.log"
grep -qx X2_TAPS_COMPLETE "$fixed/wellties.log"
grt=("$fixed/wellties/state.json")
status=0
"${lane[@]}" --from OpenROAD.DetailedRouting --with-initial-state "${grt[0]}" \
    --run-tag "$tag" config.json 2>&1 | tee "$fixed/routing.log" || status=$?
# Always check the actual stream-out if a deferred checker failed.
gds=(runs/"$tag"/*-klayout-streamout/"$design.klayout.gds")
if [[ ${#gds[@]} == 1 && -s ${gds[0]} ]]; then
    python3 -B "$root/verification/verify_x2_analog.py" "${gds[0]}" pin_template.def \
        "$root/lef/Neuromorphic_X2_wb.lef" "$fixed/x2_routes.json" \
        --report "$fixed/analog.json" --power-report "$fixed/power.json" 2>&1 | tee "$fixed/geometry.log" || status=1
    def=(runs/"$tag"/*-odb-cellfrequencytables/"$design.def")
    if [[ ${#def[@]} == 1 && -s ${def[0]} ]]; then
        python3 -B "$root/verification/verify_x2_connections.py" "${gds[0]}" "${def[0]}" \
            "$root/lef/Neuromorphic_X2_wb.lef" --report "$fixed/x2_connections.json" \
            2>&1 | tee "$fixed/connections.log" || status=1
    else
        echo "Missing or ambiguous routed DEF" >&2
        status=1
    fi
else
    echo "Missing or ambiguous KLayout stream-out" >&2
    status=1
fi
spice=(runs/"$tag"/*-magic-spiceextraction/"$design.spice")
if [[ ${#spice[@]} == 1 && -s ${spice[0]} ]]; then
    python3 -B "$root/verification/verify_x2_spice.py" "${spice[0]}" \
        2>&1 | tee "$fixed/spice_ports.log" || status=1
else
    echo "Missing or ambiguous extracted SPICE" >&2
    status=1
fi
gate_check 2>&1 | tee "$fixed/gates.log" || status=1
odb=(runs/"$tag"/*-odb-cellfrequencytables/"$design.odb")
if [[ ${#odb[@]} == 1 && -s ${odb[0]} ]]; then
    printf 'read_db {%s}\nwrite_abstract_lef -bloat_occupied_layers {%s}\n' "${odb[0]}" "$fixed/$design.lef" \
        | openroad -exit /dev/stdin 2>&1 | tee "$fixed/abstract.log" || status=1
    [[ -s "$fixed/$design.lef" ]] || status=1
else
    echo "Missing or ambiguous routed database" >&2
    status=1
fi
python3 -B "$root/verification/check_x2_metrics.py" runs/"$tag"/*-openroad-stapostpnr/state_out.json \
    2>&1 | tee "$fixed/metrics.log" || status=1
printf '%s\n' "$status" > "$fixed/exit_code"
echo "X2 run $tag returned $status. Check runs/$tag and $fixed."
exit "$status"
