"""Exercise the X2 reference design through the 63-GPIO ChipFoundry harness."""
import cocotb
from cocotb.triggers import Timer
from caravel_cocotb.caravel_interfaces import report_test, test_configure


def expect(signal, expected):
    value = signal.value
    assert value.is_resolvable and int(value) == expected, (
        f"{signal._name} expected {expected}, got {value}"
    )


@cocotb.test()
@report_test
async def x2(dut):
    env = await test_configure(dut, timeout_cycles=40000)
    wrapper = dut.uut.user_project
    # Test the frame boundary in both RTL and flattened gate simulations.
    # test_x2_wrapper.py and test_x2_gl.py also probe the macro terminals.
    scan = (49, 50, 58, 59)
    for pin in scan:
        env.drive_gpio(pin, 0)
    env.drive_gpio(54, 1)
    env.drive_gpio(55, 0)
    await Timer(100, units="ns")

    # Four complete 10 MHz clock periods with active-high reset, followed
    # by one cycle per scan/test input and a return to functional mode.
    for cycle in range(9):
        reset = int(cycle < 4)
        env.drive_gpio(54, reset)
        for index, pin in enumerate(scan):
            env.drive_gpio(pin, int(cycle == index + 4))
        for level in (1, 0):
            env.drive_gpio(55, level)
            await Timer(50, units="ns")
            # Unused inputs may float, so only sample the bits we drive.
            inputs = str(wrapper.gpio_in.value)
            expected = {54: reset, 55: level}
            for index, pin in enumerate(scan):
                expected[pin] = int(cycle == index + 4)
            for pin, value in expected.items():
                observed = inputs[-1 - pin]
                assert observed == str(value), f"GPIO {pin} expected {value}, got {observed}"
            expect(wrapper.gpio_oeb, ((1 << 63) - 1) ^ (1 << 57))
            # The simulation model holds ScanOutCC low.
            expect(dut.gpio57_monitor, 0)
