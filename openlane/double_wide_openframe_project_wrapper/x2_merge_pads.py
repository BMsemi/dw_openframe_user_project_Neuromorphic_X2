"""Merge the 11 analog input pairs after applying the frame DEF, before routing.

Invoke with the current OpenDB block. A BTerm's BPins and physical positions
survive reconnecting the BTerm. No drivers, cells or routes are synthesized.
"""
import json
from pathlib import Path

ANALOG_PINS = {
    'Vcc_read', 'Vcc_set', 'VCC_SNEAK', 'Vcc_wl_read', 'Vcc_wl_set',
    'Vcc_wl_reset', 'Vbias', 'Iref', 'Vcomp', 'Bias_comp2', 'dc_bias',
}
DIGITAL_PADS = set(json.loads(Path(__file__).with_name("x2_digital_map.json").read_text()).values())


def load_map():
    return json.loads(Path(__file__).with_name('x2_pad_map.json').read_text())


def validate_map(mapping):
    if set(mapping) != ANALOG_PINS:
        raise ValueError(f'X2 analog map mismatch: {set(mapping) ^ ANALOG_PINS}')
    seen = set()
    for pin, pair in mapping.items():
        if len(pair) != 2 or any(type(i) is not int or not 0 <= i < 63 for i in pair):
            raise ValueError(f'{pin}: invalid DW GPIO pair {pair}')
        if len(set(pair)) != 2 or set(pair) & (DIGITAL_PADS | seen):
            raise ValueError(f'{pin}: repeated or digital GPIO in {pair}')
        seen.update(pair)


def merge_pads(block, mapping=None, macro_name='mprj.u_wb_slave'):
    """Validate every pair before modifying the database. Accept premerged pairs."""
    import odb

    if mapping is None:
        mapping = load_map()
    validate_map(mapping)
    macro = block.findInst(macro_name)
    if macro is None or macro.getMaster().getName() != 'Neuromorphic_X2_wb':
        raise ValueError(f'No GEN1 X2 instance at {macro_name}')
    pending = {}
    for pin, pair in mapping.items():
        names = [f'analog_io[{i}]' for i in pair]
        first, second = (block.findBTerm(name) for name in names)
        if any(t is None or not list(t.getBPins()) for t in (first, second)):
            raise ValueError(f'{pin}: apply the 63-GPIO template before merging {names}')
        net, other = first.getNet(), second.getNet()
        if net is None or other is None:
            raise ValueError(f'{pin}: disconnected BTerm in {names}')
        terms = [(t.getInst().getName(), t.getMTerm().getName()) for t in net.getITerms()]
        if terms != [(macro_name, pin)]:
            raise ValueError(f'{pin}: unexpected primary terminals {terms} on {names[0]}')
        if net.getName() == other.getName():
            if {t.getName() for t in net.getBTerms()} != set(names):
                raise ValueError(f'{pin}: unexpected BTerms on premerged {net.getName()}')
        else:
            for old, expected in zip((net, other), names):
                if [t.getName() for t in old.getBTerms()] != [expected]:
                    raise ValueError(f'{pin}: expected one BTerm on {old.getName()}')
                if old.getWire() is not None or list(old.getSWires()):
                    raise ValueError(f'{pin}: {old.getName()} already routed')
            if list(other.getITerms()):
                raise ValueError(f'{pin}: {names[1]} has digital or macro loads')
        pending[pin] = (net, other, second, names)

    for pin, (net, other, second, names) in pending.items():
        if net.getName() != other.getName():
            # SDC protects these nets before placement. Temporarily release the
            # two validated analog-only nets for this physical pad connection.
            net.setDoNotTouch(False)
            other.setDoNotTouch(False)
            second.disconnect()
            second.connect(net)
            net.setDoNotTouch(True)
            if list(other.getBTerms()) or list(other.getITerms()):
                raise RuntimeError(f'{pin}: secondary net did not become empty')
            odb.dbNet.destroy(other)
        if {t.getName() for t in net.getBTerms()} != set(names):
            raise RuntimeError(f'{pin}: failed to merge {names}')
        print(f'X2 pad pair {pin} {names[0]} + {names[1]} on {net.getName()}')
    return {pin: values[0] for pin, values in pending.items()}
