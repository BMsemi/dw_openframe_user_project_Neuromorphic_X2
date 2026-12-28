"""Run the installed LibreLane CLI with signed Magic feedback box support.

The Double-Wide port overlaps extend 2 um beyond the wrapper. In LibreLane
2.4.6 the feedback parser's shlex tokenizer separates the minus sign from a
coordinate, causing Decimal('-') to abort the run after ext2spice succeeds.
Quote signed coordinates only in the parser input. Never edit layout, extracted
SPICE, raw feedback, warning text or the installed package.
"""
import io
import os
import re
from importlib.metadata import version


BOX = re.compile(r"(?m)^box(?:[ \t]+[+-]?\d+){4}[ \t]*$")


def quoted_boxes(text):
    def quote(match):
        tokens = match.group().split()
        if not any(n.startswith(("-", "+")) for n in tokens[1:]):
            return match.group()
        return "box " + " ".join(f'"{n}"' for n in tokens[1:])

    return BOX.sub(quote, text)


def install_compatibility():
    from librelane.common.drc import DRC
    if version("librelane") != "2.4.6":
        return

    original = DRC.from_magic_feedback

    def parse(cls, feedback, cif_scale, module):
        text = feedback.read()
        with io.StringIO(quoted_boxes(text)) as normalized:
            return original(normalized, cif_scale, module)

    DRC.from_magic_feedback = classmethod(parse)


def install_compact_drc():
    """Use a verified filler hierarchy for this one KLayout step only."""
    from pathlib import Path
    import subprocess
    import sys

    from librelane.common import Path as ViewPath
    from librelane.state import DesignFormat, State
    from librelane.steps import KLayout

    if version("librelane") != "2.4.6":
        raise RuntimeError("X2_COMPACT_DRC requires the tested LibreLane 2.4.6 image")
    run_drc = KLayout.DRC.run_sky130

    def compact(step, state_in, **kwargs):
        src = Path(state_in[DesignFormat.GDS]).resolve()
        out = Path(step.step_dir).resolve()
        scripts = Path(__file__).resolve().parent
        arrays, grouped = out / "arrays.gds", out / "drc_only.gds"
        # Run each validation in a separate process so it releases its layout
        # objects and placement tables before the rule deck starts.
        for args in (["array_x2_fillers.py", src, arrays],
                     ["tile_x2_fillers.py", src, arrays, grouped]):
            subprocess.run([sys.executable, "-B", scripts / args[0], *args[1:]], check=True)
        drc_state = State(state_in, overrides={DesignFormat.GDS: ViewPath(str(grouped))})
        if str(drc_state[DesignFormat.GDS]) != str(grouped) or Path(state_in[DesignFormat.GDS]).resolve() != src:
            raise RuntimeError("Failed to isolate the DRC-only view")
        return run_drc(step, drc_state, **kwargs)

    KLayout.DRC.run_sky130 = compact


if __name__ == "__main__":
    from librelane.__main__ import cli
    install_compatibility()
    if os.getenv("X2_COMPACT_DRC") == "1":
        install_compact_drc()
    cli()
