"""One event, one baseline and three comparable controllers."""

from collections.abc import Callable

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from batteryflex.dispatch import METHODS, Scenario
from batteryflex.dispatch_dashboard import performance_row
from batteryflex.dispatch_event import event_start_batteries, standard_scenario
from batteryflex.storage.dispatch_runs import load_saved_run, saved_or_run, saved_portfolio
from batteryflex.storage.settings import runtime_repository
from batteryflex.ui.dispatch import (
    _actual,
    _dispatch_reference,
    _event_window,
    _forecast,
    _settings,
)


def methods(go: Callable) -> None:
    st.button("← Optimisation lab", on_click=go, args=("Lab",))
    st.title("How the methods work")
    st.subheader(":orange[RBC] · Rule-based control")
    st.write(
        "Check demand and available charge, then follow fixed rules. We score the result "
        "afterwards."
    )
    st.subheader(":blue[MPC] · Model predictive control")
    st.write(
        "Plan several half hours ahead. Apply the first decision, check demand and battery "
        "charge, then solve again using the remaining forecast."
    )
    st.code("Now   ■ □ □ □\nNext    ■ □ □ □", language=None)
    st.write("■ Apply now　□ Plan for later")
    st.subheader(":green[MILP] · Mixed-integer linear programming")
    st.write(
        "Plan the whole event once. During replay, limit each action to what the battery and "
        "grid can handle. MPC uses this same solver for each shorter plan."
    )
    st.subheader("What do they minimise?")
    st.write(
        "Choose charging and discharging power to minimise a weighted score over the planning "
        "window W."
    )
    st.latex(
        r"\begin{aligned}\min_{c,d,u}\ J(W)={}&w_1 C_{\rm grid}+w_2 S\\&+w_3 C_{\rm wear}+w_4 "
        r"C_{\rm end}\end{aligned}"
    )
    st.markdown("""- **Grid** · electricity purchases minus export credits
- **S** · unmet flexibility in kWh
- **Wear** · cost of moving energy through batteries
- **End** · penalty for finishing below the preferred charge""")
    st.write(
        "Weights set each priority. The end penalty applies when the plan reaches the event end."
    )
    st.latex(
        r"\begin{aligned}\mathrm{MPC}: W&=[t,\min(t+H,T))\\\mathrm{MILP}: W&=[0,T)\end{aligned}"
    )
    st.write("H is the look-ahead in half hours. T is the number of intervals in the event.")
    with st.expander("Subject to · mathematical constraints"):
        st.write(
            "For each battery and half hour, stored energy E changes with charging c and "
            "discharging d. The efficiencies η account for losses."
        )
        st.latex(r"E_{t+1}=E_t+0.5(\eta_c c_t-d_t/\eta_d)")
        st.latex(r"E_{\min}\le E_t\le E_{\max}")
        st.write("A binary switch u prevents simultaneous charging and discharging.")
        st.latex(
            r"\begin{aligned}0\le c_t&\le u_t\bar c\\0\le d_t&\le(1-u_t)\bar "
            r"d\\u_t&\in\{0,1\}\end{aligned}"
        )
        st.write(
            "Grid power equals demand L plus charging minus discharging, within connection limits."
        )
        st.latex(r"-\bar X\le L_t+c_t-d_t\le\bar I")
        st.write("The final reserve is mandatory. Earlier MPC windows must leave it reachable.")
        st.latex(r"E_T\ge E_{\rm reserve}")
    st.table(
        pd.DataFrame(
            {
                "Method": ["RBC", "MPC", "MILP"],
                "Plan": ["Rules", "Rolling", "Full event"],
                "Solves": ["None", "Every 30 min", "Once"],
            }
        ),
        hide_index=True,
    )
    st.button("Back to optimisation lab", on_click=go, args=("Lab",), width="stretch")


def explain(results: dict, s: Scenario) -> None:
    replay = {m: r["realized"] for m, r in results.items()}
    leader = min(replay, key=lambda m: replay[m]["objective"])
    d = replay[leader]
    tied = [m for m, r in replay.items() if abs(r["objective"] - d["objective"]) < 1e-6]
    st.subheader("What did the homes achieve?")
    st.write(
        "RBC follows rules. MPC revises the battery schedule every 30 minutes. "
        "MILP plans the whole event once. Both planners choose when and how much "
        "each battery charges or discharges."
    )
    if d["requested_kwh"]:
        met = [m for m, r in replay.items() if r["shortfall_kwh"] < 1e-6]
        subject = "All three methods" if len(met) == 3 else " and ".join(met)
        st.write(
            f"**{subject or 'No method'} met the full "
            f"{d['requested_kwh']:.2f} kWh request.** "
            "Fulfilment measures the share of the request met. "
            + (
                "Extra delivery in one half hour cannot make up for a missed interval."
                if s.target_type == "interval"
                else "Delivery counts across the entire event."
            )
        )
    st.markdown("**Where the battery energy went (kWh)**")
    st.table(
        pd.DataFrame(
            {
                "Method": list(replay),
                **{
                    label: [f"{r[key]:.2f}" for r in replay.values()]
                    for label, key in [
                        ("Output", "discharged_kwh"),
                        ("Homes", "supplied_kwh"),
                        ("Grid", "export_kwh"),
                    ]
                },
            }
        ),
        hide_index=True,
    )
    st.write(
        "Output is battery discharge. The homes use part of it directly and export "
        "the rest to the grid. Both reduce net grid demand."
    )
    st.markdown("**Why the scores differ**")
    st.write(
        "£0.02 means 2 pence of simulated cost. The score combines net electricity cost, "
        "battery wear and penalties for missed delivery or low final charge. "
        "Export credits can make the score negative."
    )
    other = min(
        (m for m in replay if m not in tied), key=lambda m: replay[m]["objective"], default=leader
    )
    baseline = replay[other]
    delta = baseline["objective"] - d["objective"]
    verdict = (
        " and ".join(tied) + " tied for the lowest score"
        if len(tied) > 1
        else leader + " had the lowest score"
    )
    st.write(f"**{verdict} at {d['objective'] * 100:.2f}p.**")
    if delta > 1e-6:
        names = [
            "net electricity cost",
            "missed delivery penalty",
            "battery wear cost",
            "final charge penalty",
        ]
        diff = np.array(baseline["weighted_terms"]) - np.array(d["weighted_terms"])
        st.write(
            f"{leader} scored **{delta * 100:.2f}p lower than {other}**, "
            f"mainly from a lower {names[int(diff.argmax())]}."
        )
    if leader == "RBC" and len(tied) == 1:
        st.write(
            "MPC and MILP optimise against a forecast. When actual demand differs, "
            "fixed rules can perform better in replay."
        )
    st.write(
        f"With {leader}, the five homes drew **{d['import_kwh']:.2f} kWh** from "
        f"the grid and used **{d['charged_kwh']:.2f} kWh** to charge batteries. "
        f"The batteries finished with **{d['remaining_kwh']:.2f} kWh** stored."
    )
    with st.expander("Score breakdown in pence"):
        st.dataframe(
            pd.DataFrame(
                {
                    m: [f"{v * 100:.2f}" for v in [*r["weighted_terms"], r["objective"]]]
                    for m, r in replay.items()
                },
                index=["Net power", "Shortfall", "Wear", "Final charge", "Total"],
            )
        )
        st.write("A negative electricity cost means export credits exceeded import charges.")


def compare(results: dict, s: Scenario, times: list) -> None:
    rows = {}
    lines = {}
    for method, result in results.items():
        data = result["realized"]
        load = np.sum(data["load_kw"], axis=1)
        if not np.allclose(lines.setdefault("Original", load), load):
            raise ValueError("Replay baselines differ.")
        lines[method] = data["portfolio_grid_kw"]
        rows[method] = {
            **performance_row(s, result, "Replay"),
            "Grid import (kWh)": data["import_kwh"],
        }
    scores = pd.DataFrame(rows)
    cost = scores.loc["Total objective (£)"].astype(float)
    best = " · ".join(cost.index[abs(cost - cost.min()) < 1e-6])
    st.subheader("Historical replay")
    st.metric("Lowest simulated score", f"{best}  {cost.min() * 100:.2f}p")
    st.write("Net grid power (kW) · Below zero means the homes export more than they import.")
    plot = (
        pd.DataFrame(lines, index=pd.Index(times, name="GMT"))
        .reset_index()
        .melt("GMT", list(lines), "Method", "kW")
    )
    colors = alt.Scale(
        domain=["Original", "RBC", "MPC", "MILP"],
        range=["#798391", "#c76609", "#3167b8", "#008174"],
    )
    st.altair_chart(
        alt.Chart(plot)
        .mark_line(point=True)
        .encode(
            x=alt.X("GMT:N", sort=times),
            y="kW:Q",
            color=alt.Color(
                "Method:N", scale=colors, legend=alt.Legend(orient="bottom", columns=2)
            ),
            strokeDash=alt.condition(
                alt.datum.Method == "Original", alt.value([4, 3]), alt.value([1, 0])
            ),
            tooltip=["GMT", "Method", alt.Tooltip("kW:Q", format=".2f")],
        )
        .properties(height=330)
    )
    for title in ["Fulfilment (%)", "Total objective (£)"]:
        if title.startswith("Fulfilment") and not s.target_kw:
            continue
        st.markdown(
            "**Request fulfilled (%) · higher is better**"
            if title.startswith("Fulfilment")
            else "**Total objective (£) · lower is better**"
        )
        frame = pd.DataFrame(
            {"Method": list(rows), "Value": scores.loc[title].astype(float).values}
        )
        base = alt.Chart(frame).encode(
            y=alt.Y("Method:N", sort=list(rows), title=None, axis=alt.Axis(labelOverlap=False)),
            x=alt.X(
                "Value:Q",
                title=None,
                scale=alt.Scale(
                    domain=[
                        min(0, float(frame.Value.min())),
                        max(0, float(frame.Value.max()))
                        + max(0.001, float(frame.Value.abs().max()) * 0.36),
                    ]
                ),
            ),
        )
        st.altair_chart(
            (
                base.mark_bar().encode(color=alt.Color("Method:N", scale=colors, legend=None))
                + base.mark_text(align="left", dx=4, color="#112943").encode(
                    text=alt.Text("Value:Q", format=".2f")
                )
            ).properties(height=156)
        )
    explain(results, s)
    with st.expander("Detailed results"):
        st.dataframe(
            scores.drop(index=["Source", "NESO event date"]).map(
                lambda x: f"{x:.2f}" if isinstance(x, float) else str(x)
            )
        )
        method = st.selectbox("Battery dispatch", list(rows))
        d = results[method]["realized"]
        homes = [b.household_id for b in s.batteries]
        st.write("Charge at the end of each interval (%)")
        st.line_chart(
            pd.DataFrame(
                100 * np.array(d["energy_kwh"])[1:] / [b.capacity_kwh for b in s.batteries],
                columns=homes,
                index=times,
            )
        )
        st.write("Net discharge (kW)")
        st.dataframe(
            pd.DataFrame(np.array(d["discharge_kw"]) - d["charge_kw"], columns=homes, index=times)
        )


def lab(select_event: Callable, go: Callable) -> None:
    st.title("Optimisation lab")
    link = st.empty()
    key, e, samples, _ = select_event_with_link(select_event, link, go)
    repo, _ = runtime_repository()
    if repo is None:
        st.info("Connect the BatteryFlex database to compare results.")
        return
    storage = str(getattr(repo.db, "endpoint", getattr(repo.db, "path", repo.objects.cache)))
    pid, p = saved_portfolio(repo)
    assets = event_start_batteries(p.batteries)
    resolved, ref, timeline, steps, pred = _forecast(repo, storage, key, e, samples, "LightGBM")
    timeline, pred, steps = _event_window(timeline, pred, steps)
    times = timeline.strftime("%H:%M").tolist()
    st.subheader("Forecast demand")
    st.line_chart(
        pd.DataFrame({"GMT": times, "Power (kW)": pred.sum(axis=1)}),
        x="GMT",
        y="Power (kW)",
        color="#087468",
        height=195,
    )
    st.write("**:orange[RBC]** Rules　 **:blue[MPC]** Rolling plan　 **:green[MILP]** Full plan")
    with st.expander("Simulation settings"):
        s = _settings(assets, steps) if repo.writable else standard_scenario(assets, steps)
        st.write(
            f"LightGBM · {s.target_kw:g} kW · {len(steps) * 0.5:g} h · {s.reserve_soc:.0%} reserve"
        )
    reference = _dispatch_reference(
        ref,
        pid,
        {
            b.household_id: b.discharge_limit_kw
            for b in assets
            if b.participating and b.export_limit_kw is None
        },
    )
    signature = (key, s, reference)
    if st.button(
        "Run all methods" if repo.writable else "Compare saved results",
        type="primary",
        width="stretch",
    ):
        results = {}
        with st.spinner("Comparing the three methods…"):
            for m in METHODS:
                if repo.writable:
                    result, _ = saved_or_run(
                        repo,
                        s,
                        m,
                        reference,
                        pred,
                        lambda: _actual(repo, storage, resolved.dataset_id, tuple(timeline)),
                    )
                else:
                    result = load_saved_run(repo, s, m, reference)
                if not result or not result.get("realized"):
                    st.warning(f"No matching {m} replay is available for this event.")
                    return
                results[m] = result
        st.session_state.comparison = (signature, results)
    saved = st.session_state.get("comparison")
    if saved and saved[0] == signature:
        compare(saved[1], s, times)


def select_event_with_link(select_event: Callable, link, go: Callable) -> tuple:
    link.button(
        "How the methods work",
        icon=":material/info:",
        on_click=go,
        args=("Methods",),
        width="stretch",
    )
    return select_event()
