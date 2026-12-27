"""Four-interval example shared by both optimisation controllers."""

import numpy as np
import streamlit as st

from batteryflex.battery import BatteryConfig
from batteryflex.dispatch import Scenario, _trajectory
from batteryflex.mobile_feedback import estimates
from batteryflex.portfolio import HOUSEHOLDS


def four_steps() -> tuple[np.ndarray, np.ndarray, list[dict]]:
    homes = tuple(
        BatteryConfig(
            i,
            initial_soc=0.9,
            charge_limit_kw=3,
            discharge_limit_kw=3,
            charge_efficiency=0.95,
            discharge_efficiency=0.95,
        )
        for i in HOUSEHOLDS
    )
    scenario = Scenario(
        homes, (0, 1, 2, 3), 10, target_export_only=True, simulation_mode="EVENT_ONLY"
    )
    forecast = np.full((4, 5), 1.9)
    actual = forecast.copy()
    actual[0, 0] = 2.9
    updated = estimates(forecast, actual, (forecast[0], forecast[0]))["MPC"]
    return _trajectory(scenario, "MPC", forecast, actual, None, feedback=True, estimates=updated)


@st.dialog("Step 3 · MILP optimisation", width="large")
def matrix_guide() -> None:
    guide()


def guide() -> None:
    st.html("""<style>
    [data-testid="stDialog"] .katex-display {overflow-x:auto; padding:8px 0;}
    [data-testid="stDialog"] .katex {font-size:1em}
    @media(max-width:600px){
      [data-testid="stDialog"] table {display:block;overflow-x:auto;max-width:100%}
      [data-testid="stDialog"] table :is(td,th) {
        font-size:12px!important;padding:6px 3px!important;line-height:1.4
      }
    }
    </style>""")
    st.write("**Five homes · 17:00–19:00 · four half-hours**")
    st.write(
        "This separate example extends the one-hour walkthrough. Both controllers "
        "start with the same solve. MILP keeps the schedule. MPC keeps only its first "
        "command and solves again after each reading."
    )
    st.caption(
        "158 variables · 44 binary · 45 equality rows · 102 inequality rows. "
        "Swipe wide equations horizontally."
    )
    with st.expander("1 · Inputs, variables and units", expanded=True):
        st.write(
            "Each battery starts at 9 of 10 kWh. Its energy limits are 2–10 kWh, "
            "with a 2 kWh hard reserve and 5 kWh preferred finish. Charging, "
            "discharging and export limits are 3 kW each. Both efficiencies are 95%."
        )
        st.write(
            "Request R = 10 kW per interval. Δ = 0.5 h. Forecast demand is 1.9 kW "
            "per home in every interval. Home 1 actually draws 2.9 kW in the first "
            "interval. All other readings match the forecast."
        )
        st.markdown("""
|Block|Size|Meaning and unit|
|---|---|---|
|c|20 × 1|AC charge, kW|
|d|20 × 1|AC discharge, kW|
|E|25 × 1|Stored energy, kWh|
|I|20 × 1|Grid import, kW|
|X|20 × 1|Grid export, kW|
|b|20 × 1|Charge permitted, 0/1|
|v|20 × 1|Import permitted, 0/1|
|s|4 × 1|Missed reduction, kW|
|z|5 × 1|Final energy deficit, kWh|
|q|4 × 1|Export enabled, 0/1|
""")
        st.write(
            "Stack homes 1–5 within each time interval. The energy block includes "
            "five initial values plus four sets of five updated values. The block "
            "order below groups the variables for reading. The code uses the same "
            "constraints with rows and columns reordered."
        )
        st.latex(r"x=\mathrm{col}(c,d,E,I,X,b,v,s,z,q)")
        st.caption("x is 158 × 1. There are 114 continuous and 44 binary entries.")
    with st.expander("2 · Objective and variable bounds"):
        objective()
    with st.expander("3 · Build the matrices"):
        blocks()
    with st.expander("4 · Equality constraints · 45 × 158"):
        equalities()
    with st.expander("5 · Inequality constraints · 102 × 158"):
        inequalities()
    with st.expander("6 · Solve and read the schedule"):
        solve()
    with st.expander("7 · How MPC rebuilds the problem"):
        updates()


def objective() -> None:
    st.latex(r"""\begin{aligned}
    \min_x\quad & J=f^\top x\\
    \text{subject to}\quad&A_e x=b_e,\quad A_g x\le b_g\\
    &l\le x\le u,\quad b,v,q\text{ binary}
    \end{aligned}""")
    st.write(
        "J is forecast cost in pounds. The 158 × 1 vector f has one price per "
        "variable. Each block below repeats a scalar coefficient n times. "
        "The symbols 1ₙ and 0ₙ denote n × 1 columns of ones and zeros."
    )
    st.latex(r"""f=\begin{bmatrix}
    0.01\,\mathbf 1_{20}\\0.01\,\mathbf 1_{20}\\\mathbf 0_{25}\\
    0.125\,\mathbf 1_{20}\\-0.025\,\mathbf 1_{20}\\\mathbf 0_{20}\\
    \mathbf 0_{20}\\10\,\mathbf 1_4\\0.10\,\mathbf 1_5\\\mathbf 0_4
    \end{bmatrix}""")
    st.write(
        "Multiply £/kWh by 0.5 h for power variables. One kW of charging or "
        "discharging costs £0.01 in wear. Import costs £0.125 and export earns "
        "£0.025 per kW per slot. A missed kW costs £10. The final deficit already "
        "uses kWh, so it costs £0.10 per kWh without another time factor."
    )
    st.latex(r"""\begin{aligned}
    J={}&\sum_{i,k}[0.01(c_{ik}+d_{ik})\\
    &+0.125I_{ik}-0.025X_{ik}]\\
    &+10\sum_k s_k+0.10\sum_i z_i
    \end{aligned}""")
    st.write(
        "Both bound vectors l and u are 158 × 1 in the same units as x. "
        "All bounds apply element by element."
    )
    st.latex(r"""\begin{aligned}
    0\le c,d,X&\le 3\ \mathrm{kW}\\
    0\le I&\le\hat L+\bar c\\
    2\le E&\le10\ \mathrm{kWh}\\
    s,z&\ge0\\
    b,v,q&\in\{0,1\}
    \end{aligned}""")
    st.caption(
        "The initial import bound is 1.9 + 3 = 4.9 kW per home. "
        "Shortfall and final deficit have no explicit upper bound."
    )


def blocks() -> None:
    st.write(
        "Iₙ denotes the n × n identity. Bold 1 denotes a column of ones. "
        "⊗ is the Kronecker product. Unlabelled zero blocks take their sizes from "
        "the corresponding row group and variable block."
    )
    st.latex(r"D=\begin{bmatrix}-1&1&0&0&0\\0&-1&1&0&0\\0&0&-1&1&0\\0&0&0&-1&1\end{bmatrix}")
    st.write(
        "D (4 × 5) subtracts consecutive stored energy values for one battery. "
        "The dimensionless matrices below apply this to all homes, add their "
        "powers within each interval and select initial or final energies."
    )
    st.latex(r"""\begin{aligned}
    \mathcal D&=D\otimes I_5 &&20\times25\\
    S&=I_4\otimes\mathbf 1_5^\top &&4\times20\\
    P_0&=[I_5\ 0\ 0\ 0\ 0] &&5\times25\\
    P_4&=[0\ 0\ 0\ 0\ I_5] &&5\times25
    \end{aligned}""")
    st.write(
        "Every matrix in the next group is 20 × 20. G converts kW into kWh. "
        "Its diagonal coefficients have units of hours. The four limit matrices "
        "have diagonal entries in kW."
    )
    st.latex(r"""\begin{aligned}
    U&=I_{20}\\
    G_c&=\Delta\eta_c U=0.475U\\
    G_d&=(\Delta/\eta_d)U\approx0.526316U\\
    C_m&=\mathrm{diag}(\bar c)=3U\\
    D_m&=\mathrm{diag}(\bar d)=3U\\
    I_m&=\mathrm{diag}(\hat L+\bar c)=4.9U\\
    X_m&=\mathrm{diag}(\bar X)=3U
    \end{aligned}""")
    st.write(
        "Bars are per-home limits stacked over time (20 × 1). The fleet export "
        "and discharge limits Mₓ and Mᵈ are each 15 kW. R is a 4 × 1 vector of "
        "10 kW requests. The 20 × 1 forecast vector L̂ is measured in kW."
    )


def equalities() -> None:
    st.caption("Columns follow c, d, E, I, X, b, v, s, z, q. U = I₂₀. Swipe to see all columns.")
    st.latex(r"""A_e=\begin{bmatrix}
    -G_c&G_d&\mathcal D&0&0&0&0&0&0&0\\
    -U&U&0&U&-U&0&0&0&0&0\\
    0&0&P_0&0&0&0&0&0&0&0
    \end{bmatrix}""")
    st.latex(r"A_e x=b_e=\begin{bmatrix}\mathbf0_{20}\\\hat L\\E^0\end{bmatrix}")
    st.write(
        "The right-hand side is 45 × 1. E⁰ contains five measured starting "
        "energies, each 9 kWh here."
    )
    st.markdown("**20 battery rows · kWh**")
    st.latex(r"E_{i,k+1}-E_{i,k}-0.475c_{ik}+\frac{0.5}{0.95}d_{ik}=0")
    st.markdown("**20 meter rows · kW**")
    st.latex(r"-c_{ik}+d_{ik}+I_{ik}-X_{ik}=\hat L_{ik}")
    st.markdown("**5 starting conditions · kWh**")
    st.latex(r"P_0E=E^0")
    st.write(
        "Example · A 1.9 kW discharge covers 1.9 kW of forecast demand. "
        "Import and export are zero. Energy falls from 9 to "
        "9 − 0.5 × 1.9 / 0.95 = 8 kWh."
    )


def inequalities() -> None:
    st.caption("Columns follow c, d, E, I, X, b, v, s, z, q. U = I₂₀. Swipe across the matrix.")
    st.latex(r"""A_g=\begin{bmatrix}
    U&0&0&0&0&-C_m&0&0&0&0\\
    0&U&0&0&0&D_m&0&0&0&0\\
    0&0&0&U&0&0&-I_m&0&0&0\\
    0&0&0&0&U&0&X_m&0&0&0\\
    S&-S&0&0&0&0&0&-I_4&0&0\\
    0&0&-P_4&0&0&0&0&0&0&0\\
    0&0&-P_4&0&0&0&0&0&-I_5&0\\
    0&0&0&0&S&0&0&0&0&-M_x I_4\\
    -S&S&0&0&0&0&0&0&0&M_d I_4
    \end{bmatrix}""")
    st.latex(r"""A_g x\le b_g=\begin{bmatrix}
    \mathbf0_{20}\\\bar d\\\mathbf0_{20}\\\bar X\\-R\\-B\\
    -0.5C\\\mathbf0_4\\R+M_d\mathbf1_4
    \end{bmatrix}""")
    st.write(
        "The 102 × 1 right-hand side has nine groups. B and C are 5 × 1 "
        "vectors of protected energy and full capacity in kWh."
    )
    st.markdown("""
|Group|Rows|Physical restriction|
|---|---:|---|
|1|20|Charge ≤ 3b kW|
|2|20|Discharge ≤ 3(1 − b) kW|
|3|20|Import ≤ 4.9v kW initially|
|4|20|Export ≤ 3(1 − v) kW|
|5|4|Reduction + shortfall ≥ 10 kW|
|6|5|Final energy ≥ 2 kWh|
|7|5|Final energy + deficit ≥ 5 kWh|
|8|4|Total export ≤ 15q kW|
|9|4|Reduction ≤ 10 + 15(1 − q) kW|
""")
    st.write(
        "Reduction is S(d − c), a 4 × 1 vector in kW. With q = 0, no export is "
        "possible. With q = 1, the reduction cannot exceed the request. "
        "The two mode switches prevent charging while discharging and importing "
        "while exporting at the same meter."
    )


@st.cache_data(show_spinner=False)
def solved_case() -> tuple[np.ndarray, np.ndarray, list[dict]]:
    return four_steps()


CLOCKS = ("17:00", "17:30", "18:00", "18:30")


def schedule(values: np.ndarray) -> None:
    st.caption("Signed battery commands in kW · negative means discharge")
    st.markdown(
        "|Time|H1|H2|H3|H4|H5|\n|---|---:|---:|---:|---:|---:|\n"
        + "\n".join(
            "|" + time + "|" + "|".join(f"{v:g}" for v in row) + "|"
            for time, row in zip(CLOCKS, values, strict=True)
        )
    )


def solve() -> None:
    _, _, trace = solved_case()
    first = trace[0]
    st.markdown("**1 · Assemble the sparse problem**")
    st.latex(r"""\begin{aligned}
    \min_x\ &f^\top x\\
    b_l&\le Ax\le b_u,\quad l\le x\le u
    \end{aligned}""")
    st.write(
        "Stack the two row groups to form A (147 × 158). In this ordering "
        "the 147 × 1 lower and upper row bounds coincide for equalities. "
        "Inequality rows have no finite lower limit. The code may reverse "
        "a row's sign to use a lower bound instead."
    )
    st.latex(
        r"A=\begin{bmatrix}A_e\\A_g\end{bmatrix},\quad "
        r"b_l=\binom{b_e}{-\infty},\quad b_u=\binom{b_e}{b_g}"
    )
    st.markdown("**2 · Relax and bound**")
    st.write(
        "SciPy passes the sparse problem to HiGHS. Relaxing binary choices "
        "into the interval [0,1] gives an LP lower bound. No zero derivative "
        "is required. For example, the minimum of 2x on [3,10] is 6 at x = 3."
    )
    st.markdown("**3 · Enforce binary decisions**")
    st.write(
        "If a relaxed mode is fractional, the solver can branch on 0 and 1. "
        "A feasible integer plan gives an upper bound. Discard infeasible "
        "branches and branches unable to improve the best plan. Presolve and "
        "cuts can reduce or eliminate branching."
    )
    st.markdown("**4 · Check termination**")
    st.write(
        "Each solve allows 10 seconds and a 0.1% relative gap. A feasible "
        "time-limited plan can be accepted without proof of optimality. "
        "Without a usable solution this simulation stops."
    )
    st.write(f"First solve · {first['status']}")
    st.markdown("**5 · Extract the commands**")
    st.latex(r"u^*_{ik}=c^*_{ik}-d^*_{ik}")
    st.write(
        "Read 20 commands from the 158 entries. Standalone MILP keeps all "
        "four rows. MPC uses only the first. Equal-cost allocations can differ."
    )
    schedule(np.asarray(first["predicted_net_battery_kw"]))
    grid, miss, wear, low = first["predicted_weighted_terms"]
    st.write(
        "**First forecast cost** · 20 kWh delivered, 19 kWh consumed locally "
        "and 1 kWh exported. Drawing 20 / 0.95 kWh from 45 kWh leaves "
        "23.947 kWh. The five preferred levels add up to 25 kWh."
    )
    st.write(
        f"Net grid {100 * grid:.2f}p + missed delivery {100 * miss:.2f}p + wear "
        f"{100 * wear:.2f}p + final deficits {100 * low:.2f}p "
        f"= **{100 * first['solver_objective']:.2f}p**."
    )
    st.caption(
        "The penalty sums individual deficits. Here all five batteries "
        "finish at or below 5 kWh. Actual readings may change realised cost."
    )


def updates() -> None:
    commands, states, trace = solved_case()
    st.write(
        "At each half-hour, keep only future slots. For n remaining intervals "
        "the decision vector has 37n + 10 entries including 11n binaries. "
        "There are 10n + 5 equalities and 23n + 10 inequalities."
    )
    st.markdown(
        "|Time|n|A rows × cols|Eq|Ineq|Binary|\n|---|---:|---|---:|---:|---:|\n"
        + "\n".join(
            f"|{time}|{n}|{row['constraints']} × {row['variables']}|"
            f"{10 * n + 5}|{23 * n + 10}|{11 * n}|"
            for time, row in zip(CLOCKS, trace, strict=True)
            for n in [row["horizon_steps"]]
        )
    )
    st.markdown("**State update · replace the initial energy rows**")
    st.write(
        "Advance energy with applied power. Use these five values in the next "
        "equality vector instead of the initial 9 kWh. Each row below is the "
        "starting energy in kWh for Homes 1–5."
    )
    for time, row in zip(CLOCKS, states[:-1], strict=True):
        st.write("**" + time + "** · " + " / ".join(f"{v:.3f}" for v in row))
    st.markdown("**Forecast update · change the meter rows and import limits**")
    st.latex(r"\hat L_t=[f_t+0.5(L_{t-1}-f_{t-1})]_+")
    st.write(
        "Here fₜ is the original demand prediction in kW. L is completed "
        "demand. At 17:30 Home 1 changes to 1.9 + 0.5 × (2.9 − 1.9) = 2.4 kW. "
        "Replace its current meter row target in bₑ. Change its import cap "
        "in Iₘ and the variable upper bound from 4.9 to 5.4 kW. "
        "Later forecasts stay at 1.9 kW. At 18:00 the previous error is zero."
    )
    st.markdown("**Rebuild the shorter blocks and solve again**")
    st.write(
        "D now has n × (n + 1) entries by dimension. The stacked difference "
        "matrix is 5n × 5(n + 1), S is n × 5n and each energy selector is "
        "5 × 5(n + 1). The diagonal flow matrices are 5n × 5n. Shorten "
        "the objective and bounds, keeping the same prices and final reserve. "
        "The 12-step look-ahead covers the remaining event every time."
    )
    st.write("**MPC commands actually applied** · Each row comes from a new solve.")
    schedule(commands)
    st.caption(
        "A different command can also reflect an equal-cost tie. "
        "The four overlapping plan costs must not be added together."
    )
