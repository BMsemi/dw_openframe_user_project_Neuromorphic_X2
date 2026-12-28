# X2 flow commands

Follow the [staged flow](docs/flow.md) with the installed SKY130A PDK. The custom physical stages merge the analog pairs and add the multi-point distribution network.

```bash
make check-views
make views
make verify
make harden TAG=X2_run01
make verify-gl TAG=X2_run01
bash scripts/sync_views_from_run.sh X2_run01
```

The first two commands verify the published single-X2 files and unpack the compressed views in a clean checkout. The remaining commands create a new run, check its gate netlist and export a copy under `build/X2_run01`. Existing output directories are preserved. Run `make precheck` only with a compatible external frame and cf-precheck checkout installed.
