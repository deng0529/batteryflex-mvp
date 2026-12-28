"""Aggregator request selection, capacity screening and meter reconciliation."""

import pandas as pd
import streamlit as st

from batteryflex.dispatch import DT, EPS, METHODS, Scenario
from batteryflex.event_engine import replay_intervals
from batteryflex.matching import availability, dispatch_match, match_scenario
from batteryflex.neso_manifest import load_selection
from batteryflex.storage import mobile_views
from batteryflex.storage.mobile_schedules import load_schedules
from batteryflex.storage.settings import runtime_repository
from batteryflex.ui.dispatch import _actual, _forecast
from batteryflex.ui.portfolio import current_portfolio


def tiles(items: list[tuple[str, str]]) -> None:
    cells = "".join(f"<div>{label}<strong>{value}</strong></div>" for label, value in items)
    st.html(f'<section class="fleet">{cells}</section>')


def table(headers: list[str], rows: list[list], total: list) -> None:
    def line(row: list) -> str:
        return "<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>"

    labels = "".join(f"<th>{h}</th>" for h in headers)
    st.html(
        f'<table class="homes"><thead><tr>{labels}</tr></thead><tbody>'
        + "".join(line(row) for row in rows)
        + f"</tbody><tfoot>{line(total)}</tfoot></table>"
    )


def allocation(h: dict) -> tuple[float, ...]:
    """AC output splits between home and grid. Stored energy also covers losses."""
    start, end = h["initial_kwh"], h["final_kwh"]
    output = h["discharged_kwh"]
    loss = start + h["charged_kwh"] - output - end
    return start, output, h["supplied_kwh"], h["event_export_kwh"], max(0.0, loss), end


def monitor(s: Scenario, d: dict, times: list[str]) -> None:
    if d["shortfall_kwh"] <= EPS and d["intervals_met"] == s.steps:
        st.success(f"{d['method']} · Match complete · {s.steps}/{s.steps} half hours met")
    else:
        st.warning(f"{d['method']} · Partial delivery · {d['shortfall_kwh']:.2f} kWh short")
    homes = [(i, h) for i, h in enumerate(d["households"]) if s.batteries[i].participating]
    tiles(
        [
            ("Delivered", f"{d['delivered_kwh']:.2f} kWh"),
            ("Remaining", f"{sum(h['final_kwh'] for _, h in homes):.2f} kWh"),
        ]
    )
    st.markdown("**Battery allocation · kWh**")
    amounts = [allocation(h) for _, h in homes]
    totals = [sum(column) for column in zip(*amounts, strict=True)]
    with st.container(key="allocation"):
        st.html("""<style>
        .st-key-allocation .homes :is(th,td){padding:8px 2px;font-size:clamp(12px,3.3vw,15px)}
        .st-key-allocation .homes :is(th,td):is(:nth-child(2),:last-child){font-weight:700}
        </style>""")
        table(
            ["Home", "Start", "Output", "To<br>home", "Sold to<br>grid", "Loss", "End"],
            [
                [i + 1, *[f"{v:.2f}" for v in values]]
                for (i, _), values in zip(homes, amounts, strict=True)
            ],
            ["Total", *[f"{v:.2f}" for v in totals]],
        )
    start, output, used, sold, loss, end = totals
    charged = sum(h["charged_kwh"] for _, h in homes)
    extra = " + charge" if charged else ""
    added = f" + {charged:.2f}" if charged else ""
    output_sign = "=" if abs(round(used, 2) + round(sold, 2) - round(output, 2)) < 0.005 else "≈"
    end_sign = (
        "="
        if abs(
            round(start, 2) + round(charged, 2) - round(output, 2) - round(loss, 2) - round(end, 2)
        )
        < 0.005
        else "≈"
    )
    st.markdown(
        f"**Output = home use + electricity sold to the grid**  \n"
        f"{output:.2f} {output_sign} {used:.2f} + {sold:.2f} kWh"
    )
    st.markdown(
        f"**End = start{extra} − output − conversion loss**  \n"
        f"{end:.2f} {end_sign} {start:.2f}{added} − {output:.2f} − {loss:.2f} kWh"
    )
    st.caption(
        "Start and End show stored battery energy before and after dispatch. "
        "Figures are rounded independently."
    )
    with st.expander("Monitor each half hour"):
        k = st.selectbox(
            "Interval start (GMT)",
            range(s.steps),
            format_func=lambda j: times[j],
            index=s.steps - 1,
            key="interval_" + "".join(times),
        )
        st.write(f"Delivered **{d['flex_kw'][k]:.2f} kW** of {s.target_kw:g} kW")
        rows = []
        for i, h in homes:
            output = d["discharge_kw"][k][i]
            sold = max(0.0, -d["grid_kw"][k][i])
            soc = d["energy_kwh"][k + 1][i] / h["capacity_kwh"]
            rows.append([i + 1, output, output - sold, sold, soc])
        table(
            ["Home", "kW out", "To home", "To grid", "End"],
            [[j, f"{a:.2f}", f"{b:.2f}", f"{c:.2f}", f"{e:.0%}"] for j, a, b, c, e in rows],
            ["Total", *[f"{sum(row[i] for row in rows):.2f}" for i in (1, 2, 3)], "—"],
        )
        st.caption("Power is in kW. End is the battery charge after this half hour.")


def capacity_line(label: str, unit: str, required: float, available: float) -> str:
    fraction = required / available if available > EPS else None
    width = min(100, fraction * 100) if fraction is not None else 0
    ratio = f"{fraction:.1%}" if fraction is not None else "Unavailable"
    color = "#087468" if available + EPS >= required else "#b14b18"
    return f"""<div class="ratio">
    <span><b>{label}</b> · {required:g} / {available:.2f} {unit}</span>
    <b style="color:{color}">{ratio}</b></div>
    <div class="track"><div style="width:{width:.3f}%;background:{color}"></div></div>"""


def home() -> None:
    with st.container(gap="xxsmall", key="operator"):
        _request()


def _request() -> None:
    st.html("""<style>
    .fleet{display:flex;gap:9px}
    .fleet div{background:#e8f5f1;color:#20635d;border-radius:12px;flex:1;
    padding:8px 13px;font-size:14px}
    .fleet strong{display:block;font-size:clamp(18px,5vw,23px);color:#083f3c}
    table.homes{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
    .homes :is(th,td){font-size:clamp(12px,3.65vw,15px);padding:6px 5px;
    text-align:right;line-height:1.3;border:0;border-bottom:1px solid #dee8eb}
    .homes :is(th,td):first-child{text-align:left}
    .homes thead{background:#eff4f7;color:#334e66}
    .homes tfoot{background:#e8f5f1;color:#07594f;font-weight:700}
    .op{padding-top:13px;font-size:11px;color:#087468;font-weight:700;letter-spacing:1px}
    .opname{font-size:26px;font-weight:750;color:#112943}
    .capacity{font-size:14px;font-variant-numeric:tabular-nums;color:#112943}
    .pair{display:grid;grid-template-columns:1fr 1fr;border-radius:12px;
    margin-bottom:6px;padding:7px 14px;gap:1px 10px}
    .pair header{grid-column:1/-1;font-weight:600;font-size:14px}
    .pair strong{display:block;font-size:clamp(18px,5.4vw,23px);line-height:1.3}
    .pair small{font-size:13px;opacity:.9}
    .request{background:#112943;color:white}
    .supply{background:#e8f5f1;color:#07594f}
    .check{border:1px solid #d5e0e9;border-radius:12px;padding:10px 13px 13px}
    .ratio{display:flex;align-items:center;justify-content:space-between;gap:4px}
    .track{background:#e7edf1;height:7px;margin-top:5px;border-radius:6px;overflow:hidden}
    .track div{height:100%;border-radius:6px}
    .check .ratio{margin-top:6px;font-size:clamp(12px,3.5vw,14px)}
    </style><div class="op">AGGREGATOR　/　HISTORICAL REPLAY</div>
    <div class="opname">Building Flexibility</div>""")
    events, samples, _ = load_selection()
    lookup = {e["internal_scenario_id"]: e for e in events}
    prior = st.session_state.get("selected_event")

    def label(key: str) -> str:
        e = lookup[key]
        return f"{e['delivery_date']:%d %b %Y}  ·  {e['start_uk'][11:16]}–{e['end_uk'][11:16]} GMT"

    key = st.selectbox(
        f"Grid requests · {len(events)} events",
        list(lookup),
        format_func=label,
        index=list(lookup).index(prior) if prior in lookup else 0,
        key="operator_event",
    )
    st.session_state.selected_event = key
    event = lookup[key]
    times = replay_intervals(event, samples[event["resource_id"]])
    assets = current_portfolio().batteries
    all_ids = tuple(i for i, b in enumerate(assets) if b.participating)
    auto = match_scenario(assets, len(times), all_ids)
    eligible = [i for i, (_, kw) in enumerate(availability(auto)) if kw > EPS]
    target = auto.target_kw
    need = target * len(times) * DT
    national = float(event["required_mw_by_window"])
    summary = st.empty()
    with st.expander(f"{len(eligible)} eligible homes · View or edit"):
        selected = st.multiselect(
            "Include homes",
            eligible,
            default=eligible,
            format_func=lambda i: f"Home {i + 1}",
            key=f"homes_{key}",
            persist_state="session",
        )
        details = st.empty()
        st.write(
            "Ready power is the rate each battery can sustain over this event. "
            "Usable energy allows for the reserve and discharge losses. "
            "The replay checks grid connection limits."
        )
    with st.expander("National request details"):
        st.markdown(
            f"**NESO requested {national:g} MW** across providers. "
            f"The simulated local commitment is **{target:g} kW** for every half hour. "
            "It is an example assignment, independent of the national total."
        )
        st.write(f"{target:g} kW × {len(times) * DT:g} hours = {need:g} kWh required.")
    s = match_scenario(assets, len(times), tuple(selected))
    limits = availability(s)
    power = sum(x[1] for x in limits)
    energy = sum(x[0] for x in limits)
    enough = power + EPS >= target and energy + EPS >= need
    signature = (key, s)
    if signature != st.session_state.get("match_context"):
        st.session_state.match_context = signature
        st.session_state.pop("match_report", None)
    with details.container():
        table(
            ["Home", "Size (kWh)", "Charge", "Ready (kW)"],
            [
                [
                    i + 1,
                    f"{assets[i].capacity_kwh:g}",
                    f"{s.batteries[i].initial_soc:.0%}",
                    f"{limits[i][1]:.2f}",
                ]
                for i in sorted(selected)
            ],
            ["Total", f"{sum(assets[i].capacity_kwh for i in selected):g}", "—", f"{power:.2f}"],
        )
    request = f"""<section class="pair request">
    <header>Local request · {len(times) * 30} min</header>
    <div><strong>{target:g} kW</strong><small>Power reduction</small></div>
    <div><strong>{need:g} kWh</strong><small>Energy required</small></div></section>"""
    method = st.radio(
        "Dispatch method",
        METHODS,
        horizontal=True,
        key="dispatch_choice",
        persist_state="session",
        help="RBC serves homes first. MPC replans every half hour. "
        "MILP schedules the whole event once. All use completed readings mode.",
    )
    if st.session_state.get("match_report", {}).get("method") != method:
        st.session_state.pop("match_report", None)
    if "match_report" in st.session_state:
        summary.html(f'<div class="capacity">{request}</div>')
        monitor(s, st.session_state.match_report, times.strftime("%H:%M").tolist())
        st.button(
            "Back to availability",
            width="stretch",
            on_click=st.session_state.pop,
            args=("match_report", None),
        )
        return
    status = "✓ Sufficient capacity" if enough else "Insufficient capacity"
    count = f"{len(selected)} home" + ("" if len(selected) == 1 else "s")
    summary.html(f"""<div class="capacity">{request}
    <section class="pair supply"><header>Available · {count}</header>
    <div><strong>{power:.2f} kW</strong><small>Sustained power</small></div>
    <div><strong>{energy:.2f} kWh</strong><small>Usable energy</small></div></section>
    <section class="check"><b>{status}</b>
    {capacity_line("Power", "kW", target, power)}
    {capacity_line("Energy", "kWh", need, energy)}</section></div>""")
    if not enough:
        gaps = []
        if power + EPS < target:
            gaps.append(f"{target - power:.2f} kW")
        if energy + EPS < need:
            gaps.append(f"{need - energy:.2f} kWh")
        st.warning("Add homes to cover the " + " and ".join(gaps) + " gap.")
    if st.button("Match & dispatch", type="primary", width="stretch", disabled=not enough):
        with st.spinner("Checking delivery and battery reserves…"):
            repo, _ = runtime_repository()
            if repo is None:
                st.error("Connect the historical dataset to replay this request.")
                return
            storage = str(
                getattr(repo.db, "endpoint", getattr(repo.db, "path", repo.objects.cache))
            )
            window = times.insert(0, times[0] - pd.Timedelta(minutes=30))
            forecast = None
            schedules = None
            view = None if repo.writable else mobile_views.snapshot(repo, event, auto)
            if view is not None:
                readings, forecast, _ = view
                if method != "RBC":
                    schedules = load_schedules(repo, key, s, readings, forecast)
                st.session_state.match_report = dispatch_match(
                    s, readings, method, forecast, schedules
                )
                st.rerun()
            dataset = repo.setting("event_dataset")
            if method != "RBC":
                resolved, _, timeline, _, prediction = _forecast(
                    repo, storage, key, event, samples, "LightGBM"
                )
                positions = timeline.get_indexer(window)
                if min(positions) < 0:
                    raise ValueError("Forecast does not cover this request and preceding interval.")
                forecast = prediction[positions]
                dataset = resolved.dataset_id
            readings = _actual(repo, storage, dataset, tuple(window))
            if forecast is not None and not repo.writable:
                schedules = load_schedules(repo, key, s, readings, forecast)
            st.session_state.match_report = dispatch_match(s, readings, method, forecast, schedules)
            st.rerun()
    st.caption("Simulated dispatch only · No live commands")
