"""Two-step engineering example using the same dispatch engine as the mobile replay."""

import numpy as np
import streamlit as st

from batteryflex.battery import BatteryConfig
from batteryflex.dispatch import Scenario, _trajectory
from batteryflex.mobile_feedback import estimates
from batteryflex.portfolio import HOUSEHOLDS


@st.cache_data(show_spinner=False)
def example(method: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    homes = tuple(
        BatteryConfig(i, initial_soc=0.9, discharge_limit_kw=3, discharge_efficiency=0.95)
        for i in HOUSEHOLDS
    )
    scenario = Scenario(homes, (0, 1), 10, target_export_only=True, simulation_mode="EVENT_ONLY")
    f = np.array([[0.5, 2.25, 2.25, 2.25, 2.25]] * 2)
    load = np.array([[3, 2.25, 2.25, 2.25, 2.25], [3, 1.5, 1.5, 1.5, 1.5]])
    signals = estimates(f, load, (f[0], f[0]))
    actions, states, _ = _trajectory(
        scenario, method, f, load, None, feedback=method != "MILP", estimates=signals.get(method)
    )
    return load, actions, states


def numbers(text: str) -> None:
    st.markdown(":green[**Example**]  \n" + text)


def moves(method: str) -> None:
    _, u, _ = example(method)
    numbers("Signed commands for Homes 1–5 in kW. Negative means discharge.")
    for clock, row in zip(("17:00", "17:30"), u, strict=True):
        st.write(f"**{clock}**  \n" + " · ".join(f"{v:g}" for v in row))


def applied(method: str) -> None:
    load, u, _ = example(method)
    exports = np.maximum(0, -load - u).sum(axis=1)
    numbers(
        f"At 17:00 the batteries discharge {-u[0].sum():g} kW in total. "
        f"Export is {exports[0]:g} kW. At 17:30 the corresponding values are "
        f"{-u[1].sum():g} kW and {exports[1]:g} kW. Neither interval exceeds "
        "the 10 kW reduction target. No command is clipped or trimmed."
    )


def readings(method: str) -> None:
    load, u, e = example(method)
    numbers(
        "Follow Home 1. Both half-hours have 3 kW of recorded demand. "
        "Charging is zero. Each discharge removes more energy than reaches the home."
    )
    for k, clock in enumerate(("17:00–17:30", "17:30–18:00")):
        power = -u[k, 0]
        st.write(
            f"**{clock}**  \n"
            f"Meter = 3 − {power:g} = {load[k, 0] - power:g} kW imported.  \n"
            f"Stored energy = {e[k, 0]:.3f} − 0.5 × {power:g} / 0.95 "
            f"≈ **{e[k + 1, 0]:.3f} kWh**.  \n"
            f"State of charge ≈ {e[k + 1, 0]:.3f} / 10 = {10 * e[k + 1, 0]:.2f}%."
        )
        st.caption("All homes in order · positive meter values are imports")
        for name, row in [
            ("Demand (kW)", load[k]),
            ("Meter (kW)", load[k] + u[k]),
            ("Stored (kWh)", e[k + 1]),
        ]:
            st.write(
                "**" + name + "**  \n" + " · ".join(f"{v:.4f}".rstrip("0").rstrip(".") for v in row)
            )


def result(method: str) -> None:
    load, u, e = example(method)
    buy = np.maximum(load + u, 0).sum() * 0.5
    sell = np.maximum(-load - u, 0).sum() * 0.5
    output = -u.sum() * 0.5
    numbers(
        f"Both intervals deliver 10 kW. Total energy = 10 × 0.5 × 2 = "
        f"**{output:g} kWh**. Homes use {output - sell:g} kWh from batteries, "
        f"export {sell:g} kWh and import {buy:g} kWh. One home can import while "
        "another exports."
    )
    st.write(
        f"The lowest final energy is {e[-1].min():.3f} kWh, above the 2 kWh "
        "reserve and 5 kWh preferred level. Both penalties are zero."
    )
    st.write(
        f"**Realised cost in pence**  \n"
        f"Imports = {buy:g} × 25 = {25 * buy:g}p  \n"
        f"Export credit = {sell:g} × 5 = {5 * sell:g}p  \n"
        f"Wear = {output:g} × 2 = {2 * output:g}p  \n"
        f"Total = {25 * buy:g} − {5 * sell:g} + {2 * output:g} "
        f"= **{25 * buy - 5 * sell + 2 * output:g}p**."
    )
