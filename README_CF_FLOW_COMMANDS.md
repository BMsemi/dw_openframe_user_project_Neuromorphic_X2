# ChipFoundry Double-Wide X2 commands

Start with Linux, Git, Bash, a Python 3 virtual environment, Docker and Nix. Follow the [template flow](https://github.com/chipfoundry/dw_openframe_user_project/blob/0e391a4e92e18fe1072d5cf8be33d04341287d36/docs/flow.md) with one pre-hardened X2 macro. Use a fresh tag for every build.

```bash
git clone https://github.com/BMsemi/dw_openframe_user_project_Neuromorphic_X2.git
cd dw_openframe_user_project_Neuromorphic_X2
python3 -m pip install chipfoundry-cli
cf init
cf setup
```

Choose `double_wide` at the `cf init` prompt. Run the following from the project root in Bash. Repeat the `PYTHONPATH` export in each new shell.

```bash
python3 -B scripts/fetch_x2.py --ensure
export PYTHONPATH="$PWD/openlane${PYTHONPATH:+:$PYTHONPATH}"
design=double_wide_openframe_project_wrapper
tag="X2_$(date -u +%Y%m%d_%H%M%S)"

cf harden --list
cf harden "$design" --list-from-steps
cf verify --list

# Continue after confirming all five X2 steps are listed.
cf verify --all &&
    cf harden "$design" --use-nix --tag "$tag" &&
    cf verify --all --sim gl &&
    cf precheck
```

Confirm that the step list contains all [five X2 steps](docs/flow.md#implementation-stages). Stop if any command fails. Inspect `openlane/$design/runs/$tag/final/gds/$design.gds` and the `*-x2-verify/` reports. The new wrapper requires its own passing `cf precheck` including LVS. See [the full guide](docs/flow.md) for verification details and archived views.
