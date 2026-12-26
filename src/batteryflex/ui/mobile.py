"""Phone-first navigation and data views."""

import pandas as pd
import streamlit as st

from batteryflex.dispatch_event import event_start_batteries, resources, standard_scenario
from batteryflex.lcl_source import DOI
from batteryflex.neso_intervals import event_intervals
from batteryflex.storage.settings import runtime_repository
from batteryflex.ui import lcl_lab
from batteryflex.ui.mobile_lab import lab, methods
from batteryflex.ui.neso_events import reviewed_selection
from batteryflex.ui.portfolio import _configuration_table, current_portfolio

PAGES = ("Home", "Data", "Batteries", "Lab")
ICONS = ("home", "dataset", "battery_charging_full", "science")


def go(page: str) -> None:
    st.session_state.page = page


def home() -> None:
    st.title("Building Energy Lab")
    st.write(
        "How can five homes cut peak grid demand? Compare three ways to schedule "
        "their batteries and minimise cost."
    )
    st.html("""<style>
    .flow{display:grid;grid-template-columns:1fr 1fr;gap:8px;text-align:center;font-size:15px}
    .flow div{padding:10px 4px;background:#e6f5f1;border-radius:12px;color:#07594f}
    .flow .wide{grid-column:span 2}
    .flow .dark{background:#112943;color:white}
    .flow span{grid-column:span 2;color:#087468;line-height:1}
    </style><section class="flow">
    <div>NESO event<br><b>When to act</b></div><div>London homes<br><b>Power demand</b></div>
    <span>↓</span><div class="wide dark">5 homes · 1 battery per home</div>
    <span>↓</span><div class="wide">
    <b>RBC　 ·　 MPC　 ·　 MILP</b><br>Compare delivery and cost</div></section>""")
    with st.expander("Assumptions and sources"):
        events, samples, _ = reviewed_selection()
        s = standard_scenario(event_start_batteries(current_defaults()), (0,))
        st.write(
            "NESO dates and national requests are historical. We match each event to a "
            "separate day of London demand from 2013. These observations were recorded in "
            "different years."
        )
        st.write(
            f"The local target is {s.target_kw:g} kW every half hour, independent of the "
            f"national request. Only event intervals count. The baseline is demand without "
            f"batteries."
        )
        st.write(
            f"Battery sizes, starting charge and limits are simulated. The final reserve is "
            f"{s.reserve_soc:.0%} and the preferred final charge is {s.target_soc:.0%}. Export "
            f"is allowed during events, capped at discharge power unless specified."
        )
        st.write(
            f"Default rates per kWh are £{s.import_price:g} for imports, £{s.export_price:g} "
            f"credit for exports, £{s.degradation_price:g} for wear and £{s.terminal_price:g} "
            f"for missing the preferred charge. Scores are simulated, not settlement payments."
        )
        st.markdown(f"[Low Carbon London · 4TU.ResearchData · CC BY 4.0]({DOI})")
        for i, url in enumerate(
            dict.fromkeys(samples[e["resource_id"]].source_url for e in events), 1
        ):
            st.markdown(f"[NESO Open Data · source {i}]({url})")
    for p, name, icon in zip(
        PAGES[1:],
        ("Explore data", "Homes and batteries", "Optimisation lab"),
        ICONS[1:],
        strict=True,
    ):
        st.button(
            name,
            icon=f":material/{icon}:",
            width="stretch",
            on_click=go,
            args=(p,),
            type="primary" if p == "Lab" else "secondary",
        )


def current_defaults() -> tuple:
    from batteryflex.portfolio import default_portfolio

    return default_portfolio().batteries


def select_event() -> tuple:
    events, samples, _ = reviewed_selection()
    lookup = {e["internal_scenario_id"]: e for e in events}
    prior = st.session_state.get("selected_event")
    key = st.selectbox(
        "NESO event",
        list(lookup),
        index=list(lookup).index(prior) if prior in lookup else None,
        format_func=lambda k: str(lookup[k]["delivery_date"]),
        key="event_" + st.session_state.page,
    )
    st.session_state.selected_event = key
    if key is None:
        st.stop()
    event = lookup[key]
    return key, event, samples, event_intervals(samples[event["resource_id"]], event)


def explorer() -> None:
    st.title("Explore data")
    if (
        st.segmented_control(
            "Dataset",
            ["NESO events", "Low Carbon London"],
            default="NESO events",
            label_visibility="collapsed",
            width="stretch",
        )
        == "NESO events"
    ):
        _, e, _, rows = select_event()
        st.subheader("Event details")
        st.table(
            pd.DataFrame(
                {
                    "Event": ["Date", "Start (GMT)", "End (GMT)", "Duration"],
                    "Value": [
                        str(e["delivery_date"]),
                        str(e["start_time"]),
                        str(e["end_time"]),
                        f"{e['duration_minutes']} min",
                    ],
                }
            ),
            hide_index=True,
        )
        st.subheader("National request")
        st.dataframe(
            [
                {
                    "Start (GMT)": str(r["start_utc"])[11:16],
                    "Request (MW)": r["national_requirement_mw"],
                }
                for r in rows
            ],
            hide_index=True,
        )
        return
    frame, _, selected, _, _ = lcl_lab.load_prepared(str(lcl_lab.DATA_DIRECTORY), 0)
    household = st.selectbox("Household", selected.household_id.tolist(), index=None)
    if household is None:
        return
    rows = frame[frame.household_id == household].sort_values("interval_start_gmt")
    days = rows.interval_start_gmt.dt.date
    day = st.selectbox("Observation day", days.unique().tolist())
    rows = rows[days == day]
    df = pd.DataFrame(
        {
            "GMT": rows.interval_start_gmt.dt.strftime("%H:%M"),
            "Demand (kW)": rows.average_power_kw,
            "Energy (kWh)": rows.source_kwh,
        }
    )
    st.line_chart(df, x="GMT", y="Demand (kW)", color="#087468", height=225)
    st.dataframe(df, hide_index=True, height=260)


def batteries() -> None:
    st.title("Homes and batteries")
    repo, _ = runtime_repository()
    assets = event_start_batteries(current_portfolio(repo).batteries)
    st.write(
        f"**{len(assets)} homes · {len(assets)} batteries · "
        f"{sum(b.capacity_kwh for b in assets):g} kWh installed**"
    )
    st.write(
        "Each London home has its own demand profile and one simulated battery. "
        "A controller coordinates the five homes to meet one grid request. "
        "Each battery can power its home and export surplus electricity."
    )
    st.dataframe(
        [
            {
                "Home": str(i),
                "kWh": b.capacity_kwh,
                "Max kW": b.discharge_limit_kw,
                "Start": f"{b.initial_soc:.0%}",
            }
            for i, b in enumerate(assets, 1)
        ],
        hide_index=True,
    )
    with st.expander("Battery details"):
        for i, b in enumerate(assets, 1):
            st.markdown(
                f"**Home {i} · {b.household_id} · "
                f"{'Active' if b.participating else 'Excluded'}**  "
                f"\nCharge up to {b.charge_limit_kw:g} kW · range "
                f"{b.min_soc:.0%}–{b.max_soc:.0%} · round-trip efficiency "
                f"{b.charge_efficiency * b.discharge_efficiency:.1%}"
            )
    if repo and repo.writable:
        with st.expander("Edit configuration"):
            _configuration_table()
    st.subheader("Event capability")
    st.write("The same batteries serve every event. Longer events can limit sustained power.")
    _, e, _, rows = select_event()
    limits = resources(standard_scenario(assets, tuple(range(len(rows)))))
    hours = e["duration_minutes"] / 60
    energy = limits["usable_at_final_reserve_kwh"]
    st.metric("Energy above reserve", f"{energy:.2f} kWh")
    st.write(
        f"Over **{hours:g} h**, the average discharge is limited to "
        f"**{min(energy / hours, limits['power_kw']):.2f} kW** or less, before connection limits."
    )


def main() -> None:
    st.set_page_config(
        page_title="Building Energy Lab", page_icon=":material/home:", layout="centered"
    )
    st.html("""<style>
    .st-key-dock{position:fixed;bottom:0;left:50%;transform:translateX(-50%);max-width:710px;
    width:100%;background:white;border-top:1px solid #d5e0e9;
    padding:7px 6px max(8px,env(safe-area-inset-bottom));z-index:99}
    .st-key-dock button{padding:4px;flex-direction:column;min-height:48px;gap:1px}
    .st-key-dock button p{font-size:13px}
    .st-key-body{padding-bottom:100px;margin-top:-3.75rem}
    .st-key-body h1{font-size:clamp(1.55rem,8vw,2.45rem)}
    .st-key-body button{min-height:44px}
    </style>""")
    page = st.session_state.setdefault("page", "Home")
    with st.container(key="dock", horizontal=True, gap="xxsmall"):
        for name, icon in zip(PAGES, ICONS, strict=True):
            st.button(
                name,
                icon=f":material/{icon}:",
                key="nav" + name,
                width="stretch",
                type="primary"
                if name == page or (page == "Methods" and name == "Lab")
                else "tertiary",
                on_click=go,
                args=(name,),
            )
    with st.container(key="body"):
        try:
            {
                "Home": home,
                "Data": explorer,
                "Batteries": batteries,
                "Lab": lambda: lab(select_event, go),
                "Methods": lambda: methods(go),
            }[page]()
        except (ValueError, RuntimeError, OSError, KeyError) as exc:
            st.error(f"Unable to load this view. {exc}")
