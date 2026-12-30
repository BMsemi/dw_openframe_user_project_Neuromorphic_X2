"""X2 hooks for ChipFoundry's LibreLane 2 Classic flow.

Put the project's openlane directory on PYTHONPATH before cf harden.
The config names each hook explicitly so a missing plugin stops the build.
"""
from pathlib import Path
import runpy
import sys

from librelane.common import Path as ViewPath
from librelane.state import DesignFormat as DF, State
from librelane.steps import Step, StepError


ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "verification"
MODEL = ROOT / "verilog/beh_model/Neuromorphic_X2_wb_beh.v"
LEF = ROOT / "lef/Neuromorphic_X2_wb.lef"


class X2Step(Step):
    """Run the existing checks using the same Python environment as LibreLane."""

    def check(self, filename, *args):
        log = Path(self.step_dir) / (Path(filename).stem + ".log")
        self.run_subprocess([sys.executable, "-B", CHECKS / filename, *args], log_to=log)


@Step.factory.register()
class CheckInputs(X2Step):
    id = "X2.CheckInputs"
    inputs = []
    outputs = []

    def run(self, state_in, **kwargs):
        self.run_subprocess([sys.executable, "-B", ROOT / "scripts/fetch_x2.py", "--check"])
        for name in ("plan", "resistance", "wells"):
            self.check(f"test_x2_{name}.py")
        self.check("test_x2_wrapper.py", MODEL)
        return {}, {}


class ModifyDatabase(X2Step):
    """Hand each OpenROAD script the live state and return its changed views."""

    inputs = [DF.ODB]
    outputs = [DF.ODB, DF.DEF, DF.NETLIST, DF.POWERED_NETLIST]

    def run(self, state_in, **kwargs):
        out = Path(self.step_dir)
        script = Path(self.config["DESIGN_DIR"]) / self.script
        log = out / (script.stem + ".log")
        self.run_subprocess(
            ["openroad", "-exit", "-python", script, out / "state_in.json", out],
            log_to=log,
        )
        if self.marker not in log.read_text().splitlines():
            raise StepError(f"{self.id} did not finish. See {log}")
        updated = State.loads((out / "state.json").read_text())
        views = {}
        for fmt in self.outputs:
            path = Path(updated[fmt])
            if path.parent != out or not path.stat().st_size:
                raise StepError(f"{self.id} did not write {fmt.name}")
            views[fmt] = updated[fmt]
        # The seeding script rechecks the completed power grid. Leave all
        # unrelated metrics at their original precision.
        metrics = {k: v for k, v in updated.metrics.items()
                   if k.startswith("design__power_grid_violation__count")}
        return views, metrics


@Step.factory.register()
class Seed(ModifyDatabase):
    id = "X2.Seed"
    script = "x2_seed.py"
    marker = "X2_ROUTE_COMPLETE"

    def run(self, state_in, **kwargs):
        result = super().run(state_in, **kwargs)
        out = Path(self.step_dir)
        plan = out / "x2_routes.json"
        self.check("estimate_x2_resistance.py", plan, out / "x2_resistance.json")
        self.check("compare_x2_taps.py", plan, out / "X2_tap_comparison.csv")
        return result


@Step.factory.register()
class Digital(ModifyDatabase):
    id = "X2.Digital"
    script = "x2_digital.py"
    marker = "X2_DIGITAL_COMPLETE"


@Step.factory.register()
class LocalTaps(ModifyDatabase):
    id = "X2.LocalTaps"
    script = "x2_local_taps.py"
    marker = "X2_TAPS_COMPLETE"


@Step.factory.register()
class Verify(X2Step):
    id = "X2.Verify"
    inputs = [DF.GDS, DF.DEF, DF.ODB, DF.NETLIST, DF.SPICE]
    outputs = [DF.LEF]

    def run(self, state_in, **kwargs):
        out = Path(self.step_dir)
        plans = list(out.parent.glob("*-x2-seed/x2_routes.json"))
        if len(plans) != 1:
            raise StepError("Expected exactly one X2.Seed route plan in this run")
        template = Path(self.config["DESIGN_DIR"]) / "pin_template.def"
        pdk = Path(self.config["PDK_ROOT"]) / self.config["PDK"]
        self.check("verify_x2_analog.py", state_in[DF.GDS], template, LEF, plans[0],
                   "--report", out / "analog.json", "--power-report", out / "power.json")
        self.check("verify_x2_connections.py", state_in[DF.GDS], state_in[DF.DEF], LEF,
                   "--report", out / "x2_connections.json")
        self.check("verify_x2_spice.py", state_in[DF.SPICE])
        self.check("test_x2_gl.py", state_in[DF.NETLIST], pdk)
        self.check("check_x2_metrics.py", out / "state_in.json")

        lef = out / (self.config["DESIGN_NAME"] + ".lef")
        script = out / "abstract.tcl"
        script.write_text(
            f"read_db {{{state_in[DF.ODB]}}}\n"
            f"write_abstract_lef -bloat_occupied_layers {{{lef}}}\n"
        )
        self.run_subprocess(["openroad", "-exit", script])
        if not lef.is_file() or not lef.stat().st_size:
            raise StepError("Missing wrapper LEF")
        return {DF.LEF: ViewPath(str(lef))}, {}


# Keep signed coordinates readable in Magic feedback on LibreLane 2.4.6.
runpy.run_path(str(CHECKS / "x2_librelane.py"))["install_compatibility"]()
