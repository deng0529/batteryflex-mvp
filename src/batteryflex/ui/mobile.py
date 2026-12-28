"""Phone-first navigation and data views."""

import pandas as pd
import streamlit as st

from batteryflex.dispatch_event import event_start_batteries, resources, standard_scenario
from batteryflex.lcl_source import DOI
from batteryflex.neso_intervals import event_intervals
from batteryflex.storage import mobile_views
from batteryflex.storage.settings import runtime_repository
from batteryflex.ui import lcl_lab
from batteryflex.ui.control_design import architecture_view, battery_model, design
from batteryflex.ui.mobile_lab import lab
from batteryflex.ui.neso_events import reviewed_selection
from batteryflex.ui.operator import home
from batteryflex.ui.portfolio import _configuration_table, current_portfolio

PAGES = ("Home", "Data", "Batteries", "Control")
ICONS = ("home", "dataset", "battery_charging_full", "account_tree")


def go(page: str) -> None:
    st.session_state.page = page


def controls() -> None:
    section = st.segmented_control(
        "View",
        ["Architecture", "Control system", "Compare"],
        default="Architecture",
        width="stretch",
        label_visibility="collapsed",
        persist_state="session",
        key="control_view",
    )
    if section == "Compare":
        lab(select_event)
        return
    elif section == "Control system":
        design()
        return
    else:
        architecture_view()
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


def current_defaults() -> tuple:
    from batteryflex.portfolio import default_portfolio

    return default_portfolio().batteries


def select_event(*, comparison: bool = False) -> tuple:
    events, samples, _ = reviewed_selection()
    lookup = {e["internal_scenario_id"]: e for e in events}
    prior = st.session_state.get("selected_event")
    key = st.selectbox(
        "NESO event",
        list(lookup),
        index=0 if comparison else (list(lookup).index(prior) if prior in lookup else None),
        format_func=lambda k: str(lookup[k]["delivery_date"]),
        key="compare_event" if comparison else "event_" + st.session_state.page,
    )
    if not comparison:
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
        left, right = st.columns(2, gap="large")
        with left:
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
        with right:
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
    repo, _ = runtime_repository()
    homes = mobile_views.profiles(repo) if repo and not repo.writable else []
    if not homes:
        frame, _, selected, _, _ = lcl_lab.load_prepared(str(lcl_lab.DATA_DIRECTORY), 0)
        choices = selected.household_id.tolist()
    else:
        choices = homes
    household = st.selectbox("Household", choices, index=None)
    if household is None:
        return
    if homes:
        rows = mobile_views.profile(repo, household)
    else:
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
    left, right = st.columns(2, gap="large")
    with left:
        st.line_chart(df, x="GMT", y="Demand (kW)", color="#087468", height=225)
    with right:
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
    left, right = st.columns(2, gap="large")
    with left:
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
        battery_model()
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
    with right:
        st.subheader("Event capability")
        st.write("The same batteries serve every event. Longer events can limit sustained power.")
        _, e, _, rows = select_event()
        limits = resources(standard_scenario(assets, tuple(range(len(rows)))))
        hours = e["duration_minutes"] / 60
        energy = limits["usable_at_final_reserve_kwh"]
        st.metric("Energy above reserve", f"{energy:.2f} kWh")
        st.write(
            f"Over **{hours:g} h**, the average discharge is limited to "
            f"**{min(energy / hours, limits['power_kw']):.2f} kW** or less, "
            "before connection limits."
        )


def main() -> None:
    st.set_page_config(
        page_title="Building Flexibility", page_icon=":material/home:", layout="wide"
    )
    st.html("""<style>
    .stMainBlockContainer{max-width:1440px;padding:4rem 4vw 2rem}
    .st-key-body h1{font-size:clamp(1.55rem,4vw,2.15rem)}
    .st-key-body button{min-height:44px}
    .st-key-dock button{min-height:44px}
    @media(min-width:850px){
    .st-key-dock{border-bottom:1px solid #d5e0e9;padding-bottom:8px}
    .st-key-dock button p{font-size:16px;font-weight:600}
    .st-key-body .opname{font-size:34px}
    .st-key-body .pair{padding:16px 20px}
    .st-key-body .capacity{display:grid;grid-template-columns:1fr 1fr;gap:14px}
    .st-key-body .check{grid-column:1/-1}
    .st-key-body .pair:only-child{grid-column:1/-1}
    }
    @media(max-width:849px){
    .stMainBlockContainer{padding:4rem 1rem 1rem}
    /* The Cloud badge sits outside the app frame. Reserve its own bottom strip. */
    :root{--cloud-clearance:calc(80px + env(safe-area-inset-bottom,0px))}
    .st-key-dock{position:fixed;bottom:var(--cloud-clearance);left:50%;transform:translateX(-50%);max-width:710px;
    width:100%;background:white;border-top:1px solid #d5e0e9;
    padding:7px 6px;z-index:99;box-sizing:border-box}
    .st-key-dock::after{content:"";position:absolute;top:100%;left:0;width:100%;
    height:var(--cloud-clearance);background:white;pointer-events:none}
    .st-key-dock:has(>div:nth-child(4)),
    .st-key-dock [data-testid="stHorizontalBlock"]:has(>div:nth-child(4)){
    display:grid!important;grid-template-columns:repeat(4,minmax(0,1fr));gap:4px!important}
    .st-key-dock>div,.st-key-dock [data-testid="stHorizontalBlock"]>div{
    min-width:0!important;width:100%!important}
    .st-key-dock button{padding:4px;flex-direction:column;min-height:56px;gap:1px;width:100%}
    .st-key-dock button>div,.st-key-dock button :has(>[data-testid="stIconMaterial"]){
    flex-direction:column!important;gap:1px!important;justify-content:center;align-items:center}
    .st-key-dock button [data-testid="stMarkdownContainer"]{text-align:center}
    .st-key-dock button p{font-size:13px;white-space:normal;line-height:15px}
    .st-key-body{padding-bottom:calc(100px + var(--cloud-clearance));margin-top:-1.1rem}
    .st-key-operator .op{padding-top:1px}
    .st-key-body [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]){
        flex-wrap:wrap}
    .st-key-body [data-testid="stColumn"]{min-width:100%}
    }
    @media(max-width:520px){
    .st-key-dock button p{font-size:12px;line-height:14px}
    .st-key-control_view button{padding-inline:4px}
    .st-key-control_view button p{font-size:13px}
    }
    @media(max-width:370px){
    .st-key-dock button [data-testid="stIconMaterial"]{display:none}
    .st-key-dock button{padding:3px;gap:0}
    .st-key-dock button p{font-size:11px}
    }
    </style>""")
    page = st.session_state.setdefault("page", "Home")
    with st.container(key="dock", horizontal=True, gap="xxsmall"):
        for name, icon in zip(PAGES, ICONS, strict=True):
            st.button(
                "Optimal Control" if name == "Control" else name,
                icon=f":material/{icon}:",
                key="nav" + name,
                width="stretch",
                type="primary" if name == page else "tertiary",
                on_click=go,
                args=(name,),
            )
    with st.container(key="body"):
        try:
            {
                "Home": home,
                "Data": explorer,
                "Batteries": batteries,
                "Control": controls,
            }[page]()
        except (ValueError, RuntimeError, OSError, KeyError) as exc:
            st.error(f"Unable to load this view. {exc}")
