"""Physical deployment and mathematical description of event dispatch."""

import streamlit as st

from batteryflex.ui.control_example import applied, moves, numbers, readings, result
from batteryflex.ui.control_figures import architecture, feedback, image_tag
from batteryflex.ui.control_matrix import matrix_guide


def diagram(svg: str, title: str) -> None:
    st.html('<div style="max-width:460px;margin:auto">' + image_tag(svg, title) + "</div>")


def architecture_view() -> None:
    chart = image_tag(architecture(), "NESO, remote aggregator and five home gateways")
    st.html(
        """<style>
        .architecture-map{max-width:1400px;margin:auto}
        .architecture-map img{display:block}
        .architecture-map details{display:none}
        @media(max-width:950px){
          .architecture-map details{display:block}
          .architecture-map summary{color:#087468;font-weight:600;padding:10px 0}
          .architecture-map .zoom{overflow-x:auto}
          .architecture-map .zoom img{min-width:1050px}
        }
        </style><div class="architecture-map">"""
        + chart
        + "<details><summary>Enlarge diagram · swipe to explore</summary>"
        + '<div class="zoom">'
        + chart
        + "</div></details></div>"
    )
    with st.expander("Communication and timing", expanded=False):
        st.info(
            "Example · 17:00–18:30 event. Send setpoints at 17:00, 17:30 and 18:00. "
            "RBC or MPC calculates three times. MILP calculates one three-step schedule. "
            "At 18:30 the event ends."
        )
        st.markdown("""
**Grid requests** arrive when needed. A day may have none or several. Each request
specifies its own delivery window. Match the homes when a request arrives.

**Local readings** come from two sources. The gateway reads the battery state estimate
every second and local meter power every 10 seconds. Each minute it sends the latest
state of charge and average meter power to the aggregator. Each complete half-hour
therefore contains 1,800 state estimates, 180 meter readings and 30 uploads per home.

**Forecasts and control** use half-hour demand averages. Assume a daily forecast run
for each home. During an event, RBC recalculates and MPC solves again at each
half-hour boundary using the latest available state and completed demand. MPC adjusts
the next forecast without retraining. Standalone MILP solves once before delivery.

**Commands** go out at the start of each half-hour, including the first one. For MILP
the centre reads the next scheduled value. The gateway forwards each command on arrival.
The inverter holds it until the next update or event end, subject to local protection.
The interval is the time between updates, not the solver runtime or network delay.

**Replay** uses completed half-hour readings and simulated battery states. It does
not reconstruct second-by-second readings or model communication delays.
""")
        st.markdown("**Where do measurements and forecasts come from?**")
        st.markdown("""
**Grid operator.** The event specifies a national request and time window. The aggregator uses
a separate local reduction target for its five homes.

**At each home.** A gateway reads the grid meter and inverter power, and obtains state of
charge (SoC) from the battery management system (BMS). With no other generation, home demand
equals net grid import plus net battery discharge. The gateway sends readings to the remote
centre and relays its commands to the inverter.

**At the aggregator.** Store completed readings by home, train one LightGBM model per home
before dispatch and issue forecasts. New readings update the history for later retraining. MPC
corrects its next estimate without retraining the model.

**In this replay.** NESO events supply the timing. Historical Low Carbon London household
profiles supply demand independently of NESO. Battery states are simulated. The network links
and gateways illustrate a possible deployment.
""")


def optimisation_summary() -> None:
    st.html("""<div style="display:flex;align-items:center;gap:10px">
    <b style="background:#bdeae1;color:#102f49;border-radius:50%;padding:5px 11px">A</b>
    <strong style="font-size:1.25rem">MPC &amp; fixed MILP plan</strong></div>""")
    st.caption("Five homes · 2 hours · 4 half-hours · first solve")
    st.latex(r"""\begin{aligned}
    \min_x\quad &J(x)=f^\top x\in\mathbb R^{1\times1}\\
    \text{subject to}\quad &A_e x=b_e,\quad A_g x\le b_g\\
    &l\le x\le u,\quad x_{\mathcal B}\in\{0,1\}^{44}
    \end{aligned}""")
    st.markdown("**147 × 158 constraint matrix** · 45 equalities and 102 inequalities")
    st.latex(r"""\begin{aligned}
    x,f,l,u &\in\mathbb R^{158\times1}\\
    A_e &\in\mathbb R^{45\times158},& b_e&\in\mathbb R^{45\times1}\\
    A_g &\in\mathbb R^{102\times158},& b_g&\in\mathbb R^{102\times1}
    \end{aligned}""")
    st.markdown(
        "**J** is total cost in pounds. **f** holds prices and penalties. "
        "**l, u** bound each variable.  \n"
        "**x** stacks 114 continuous decisions (power flows, energy and deficits) "
        "and 44 binary switches indexed by ℬ."
    )
    st.latex(r"x=\mathrm{col}(c,d,E,I,X,b,v,s,z,q)")
    st.markdown(
        "**Controller output** · Extract charge c and discharge d from the "
        "optimal vector $x^*$ to obtain five signed commands in kW."
    )
    st.latex(r"\mathbf u(k)=c_k^\star-d_k^\star\in\mathbb R^{5\times1}")
    st.write(
        "MPC applies the first move and solves again every 30 minutes. "
        "Fixed MILP uses all four moves from one solve."
    )
    st.markdown(
        "**Solver** · Python `scipy.optimize.milp` → HiGHS  \n"
        "Mixed-integer linear programming · branch-and-cut with LP relaxations"
    )
    if st.button("View matrices and solver steps", key="summary_matrix", width="stretch"):
        matrix_guide()


def design() -> None:
    st.html("""<style>
    .st-key-summary .katex-display{margin:0.25rem 0;overflow-x:auto;padding:4px}
    .st-key-summary .katex{font-size:1.18em}
    .st-key-summary p{line-height:1.4}
    @media(max-width:520px){.st-key-summary .katex{font-size:0.87em}}
    </style>""")
    st.subheader("Feedback control")
    left, right = st.columns([0.43, 0.57], gap="medium")
    with left:
        diagram(feedback(), "Controller, actuator, plant and sensor feedback")
    with right, st.container(key="summary", border=True, gap="xsmall"):
        optimisation_summary()
    st.subheader("Dispatch algorithms")

    st.html("""<style>
    [class*="st-key-flow_"] summary {background:#edf5fa;border-radius:9px}
    [class*="st-key-flow_"] summary p {font-weight:600;color:#143850}
    [class*="st-key-flow_"] .katex {font-size:0.96em}
    [class*="st-key-flow_"] .katex-display {overflow-x:auto;padding:5px 0}
    </style>""")
    for col, method in zip(st.columns(3), ("RBC", "MPC", "MILP"), strict=True):
        with col, st.expander(method + " flowchart", expanded=False):
            st.caption("Five homes · 17:00–18:00. Open a step for the equations and example.")
            with st.container(key="flow_" + method, gap="xxsmall"):
                flow(method)


def battery_model() -> None:
    with st.expander("Battery model and meter readings"):
        st.write(
            "For each home i and half-hour k, E is stored energy in kWh, C is capacity and Δ = "
            "0.5 h. Charge c and discharge d are nonnegative AC powers in kW. The signed "
            "command u is positive for charging."
        )
        st.latex(r"u_{ik}=c_{ik}-d_{ik}")
        st.latex(r"E_{k+1}=E_k+\Delta(\eta_c c_k-d_k/\eta_d)")
        st.latex(r"\mathrm{SoC}_k=E_k/C")
        st.write(
            "Home indices are omitted in single-home equations. The two efficiencies account "
            "for charging and discharging losses. Use estimated demand L during planning and "
            "recorded demand during replay."
        )
        st.latex(r"g_k=I_k-X_k=L_k+u_k")
        st.write(
            "Positive meter power g means import I. Negative means export X. During discharge "
            "the home uses min(L, d) and any excess goes to the grid."
        )
        st.latex(r"F_k=\sum_i(d_{ik}-c_{ik})")
        st.write(
            "F is the reduction from uncontrolled demand across all homes. Both avoided imports "
            "and exports count towards the request R."
        )


def balances() -> None:
    st.latex(r"g_k=I_k-X_k=L_k+c_k-d_k")
    st.latex(r"E_{k+1}=E_k+\Delta(\eta_c c_k-d_k/\eta_d)")
    st.write(
        "For one home in interval k, L is demand, c is AC charging power and d is "
        "AC discharge. I is grid import, X is export and g is signed meter power. "
        "All six are in kW. Use estimated L to plan and recorded L to replay."
    )
    st.write(
        "E is stored energy in kWh before and after a step of Δ hours. "
        "ηc and ηd are charging and discharge efficiencies, both fractions. "
        "Divide by ηd to include energy lost during discharge."
    )


def step(label: str) -> st.delta_generator.DeltaGenerator:
    st.html('<div style="text-align:center;color:#39708c;line-height:15px">↓</div>')
    return st.expander(label)


def branch(label: str) -> None:
    st.html(
        f'<div style="margin:auto;background:#ffefcc;color:#723900;'
        f"clip-path:polygon(50% 0,100% 50%,50% 100%,0 50%);text-align:center;"
        f'padding:25px 0;font-size:13px;font-weight:bold">{label}</div>'
    )


def protection(method: str) -> None:
    st.write(
        "Clip each command to physical bounds at actual demand. Apply the event "
        "export guard before updating the battery. Negative u requests discharge."
    )
    st.write(
        "For home i, u is requested battery power and v is power after clipping "
        "to the feasible lower and upper bounds ℓ and h. L is recorded demand "
        "and X is export before trimming. All are in kW. [x]₊ means max(0, x)."
    )
    st.latex(r"v_i=\mathrm{clip}(u_i,\ell_i,h_i)")
    st.latex(r"X_i=[-L_i-v_i]_+")
    st.write(
        "When exports exist, trim them proportionally by the excess reduction "
        "above R. With no exports, apply v unchanged."
    )
    st.latex(r"\rho=\min(1,[-\sum_i v_i-R]_+/\sum_i X_i)")
    st.latex(r"u_i^{app}=v_i+\rho X_i")
    st.write(
        "R is requested reduction in kW. ρ is the fraction of export removed, "
        "zero when there is no export. Applied power uᵃᵖᵖ is in kW."
    )
    applied(method)


def flow(method: str) -> None:
    colors = {"RBC": "#99430c", "MPC": "#2364af", "MILP": "#00745e"}
    st.html(
        f'<div style="color:white;text-align:center;border-radius:22px;padding:8px;'
        f'background:{colors[method]}"><b>Start · {method}</b></div>'
    )
    with step("1 · Initialise"):
        st.markdown(
            "Home **i** starts at interval **k = 0**.  \n"
            "**Cᵢ (kWh)** · full battery capacity  \n"
            "**SoCᵢ,₀ (%)** · initial state of charge. Divide by 100 before multiplying.  \n"
            "**Eᵢ,₀ (kWh)** · energy stored before dispatch, including the reserve."
        )
        st.latex(r"E_{i,0}=C_i\,\mathrm{SoC}_{i,0}")
        numbers("Each battery starts at 90% of 10 kWh. Home 1 starts with")
        st.latex(r"E_{1,0}=10\times0.90=9\ \mathrm{kWh}")
        st.write(
            "The five homes start with 45 kWh combined. Each can discharge at "
            "3 kW with 95% efficiency. The minimum and reserve are both 20% "
            "(2 kWh). Preferred final charge is 50% (5 kWh)."
        )
        st.write(
            "R = 10 kW is the requested reduction across all homes in each "
            "interval. T = 2 intervals of Δ = 0.5 hours require 10 kWh total."
        )
        st.write(
            "At 17:00 the last completed reading and both forecasts are 0.50 kW "
            "for Home 1 and 2.25 kW each for Homes 2–5. Actual demand is "
            "revealed after each interval."
        )
    if method == "RBC":
        rules()
    else:
        planner(method == "MPC")
    with step("6 · Update state and meter"):
        st.write(
            "Applied power in kW is positive for charging. [x]₊ keeps only the positive "
            "part of x. SoC is the fraction of capacity C (kWh) still stored."
        )
        st.latex(r"c=[u^{app}]_+,\quad d=[-u^{app}]_+")
        balances()
        st.latex(r"\mathrm{SoC}_{k+1}=E_{k+1}/C")
        readings(method)
    branch("Event complete?")
    back = 5 if method == "MILP" else 2
    st.caption(f"↺ No · Advance one interval and return to step {back}.")
    with step("7 · Yes — verify delivery"):
        st.latex(r"F_k=\sum_i(d_{ik}-c_{ik})")
        st.write(
            "c and d are each home's charging and discharging powers in kW. "
            "Sum over homes i to get reduction F in interval k. Compare with "
            "the requested reduction R in kW."
        )
        result(method)


def rules() -> None:
    with step("2 · Estimate load and limits"):
        st.markdown(
            "**L̂ᵢ,ₜ (kW)** · estimate for interval t. Use measured demand L from "
            "the last completed half-hour.  \n"
            "**aᵢ (kW)** · starting command closest to zero within the minimum ℓ "
            "and maximum h power limits. Negative means discharge."
        )
        st.latex(r"\hat L_{i,t}=L_{i,t-1},\quad a_i=\mathrm{clip}(0,\ell_i,h_i)")
        st.markdown(
            "**Bᵢ (kWh)** · protected energy. Use the larger of the physical "
            "minimum and reserve fraction r times capacity Cᵢ."
        )
        st.latex(r"B_i=\max(E_i^{\min},rC_i)")
        st.markdown(
            "**Aᵢ (kW)** · additional discharge available beyond aᵢ. "
            "Subtract Bᵢ from stored energy Eᵢ in kWh. Multiply by discharge "
            "efficiency ηd and divide by Δ hours. [x]₊ means max(0, x)."
        )
        st.latex(r"\small A_i=[a_i+\min(-\ell_i,[E_i-B_i]_+\eta_{d,i}/\Delta)]_+")
        numbers(
            "17:00 · Home 1 estimates 0.50 kW. Idle is feasible, so a₁ = 0 kW. "
            "B₁ = max(2, 0.20 × 10) = 2 kWh. The battery has 9 − 2 = 7 kWh "
            "above reserve. At 95% efficiency it could supply 7 × 0.95 / 0.5 "
            "= 13.3 kW for half an hour. The inverter limits A₁ to 3 kW."
        )
        st.write(
            "17:30 · Home 1 now uses the completed 3 kW reading. It has "
            "8.474 kWh left after step 6. The 3 kW inverter limit still binds."
        )
    with step("3 · Set the discharge budget"):
        st.markdown(
            "**Q (kW)** · extra power all five batteries must supply together. "
            "Adjust request R for starting commands aᵢ and cap it at total "
            "available power A."
        )
        st.latex(r"Q=\min([R+\sum_i a_i]_+,\sum_i A_i)")
        st.markdown(
            "**Hᵢ (kW)** · estimated demand that battery i can cover in its "
            "own home after the starting command. It cannot exceed Aᵢ."
        )
        st.latex(r"H_i=\min(A_i,[\hat L_{i,t}+a_i]_+)")
        numbers(
            "Both intervals · five batteries offer 5 × 3 = 15 kW. "
            "Q = min(10 + 0, 15) = 10 kW, equivalent to 5 kWh over 30 minutes."
        )
        st.write(
            "17:00 · H₁ = 0.50 kW. Total H = 0.50 + 4 × 2.25 = 9.50 kW. "
            "Q exceeds local use. Follow Yes."
        )
        st.write("17:30 · H₁ = 3 kW. Total H = 3 + 4 × 2.25 = 12 kW. Q is smaller. Follow No.")
    branch("Q exceeds local use?")
    with st.expander("4 · No — scale local use"):
        st.write(
            "If Q is zero, keep a. If local use covers Q, scale all home allocations together."
        )
        st.latex(r"D_i=QH_i/\sum_j H_j")
        st.write(
            "Dᵢ is additional discharge assigned to home i in kW. "
            "The sum over j includes all five homes. If Q is zero, Dᵢ is zero."
        )
        numbers(
            "17:30 · Scale by 10/12. Home 1 receives 3 × 10/12 = 2.50 kW. "
            "Each other home receives 2.25 × 10/12 = 1.875 kW."
        )
    with st.expander("4 · Yes — share surplus"):
        st.write(
            "Otherwise cover H first. Split the balance according to the spare part S of each "
            "proportional share."
        )
        st.latex(r"S_i=[QA_i/\sum_j A_j-H_i]_+")
        st.latex(r"D_i=H_i+(Q-\sum_j H_j)S_i/\sum_j S_j")
        st.write(
            "Sᵢ is the spare part of the proportional power share after local "
            "use. Dᵢ is the resulting discharge allocation. Both are in kW. "
            "The sums over j include all homes."
        )
        numbers(
            "17:00 · Each proportional share is 10 × 3 / 15 = 2 kW. "
            "S₁ = max(0, 2 − 0.50) = 1.50 kW. Every other S is zero. "
            "Home 1 takes the full 0.50 kW surplus."
        )
        st.latex(r"D_1=0.5+0.5(1.5/1.5)=1\ \mathrm{kW}")
        st.write("Homes 2–5 each receive 2.25 kW. Total = 1 + 4 × 2.25 = 10 kW.")
    with step("5 · Apply the rule"):
        st.latex(r"u_i=a_i-D_i")
        st.write(
            "Subtract allocated discharge D from idle power a to get command u, "
            "all in kW. Home 1 requests 0 − 1 = −1 kW at 17:00."
        )
        moves("RBC")
        protection("RBC")


def planner(rolling: bool) -> None:
    with step("2 · Update forecast" if rolling else "2 · Load event forecast"):
        st.write(
            "A LightGBM model trained on each home's historical readings supplies "
            "the baseline forecast f. The model stays fixed during dispatch."
        )
        if rolling:
            st.write(
                "At time t read the current battery energies and last completed demand. In "
                "Completed readings mode, correct only the first LightGBM prediction f using half "
                "the last forecast error."
            )
            st.latex(r"\hat L_t=[f_t+0.5(L_{t-1}-f_{t-1})]_+")
            st.write(
                "L is measured demand, f is the original forecast and L̂ is the updated "
                "estimate, all in kW. The correction gain 0.5 is dimensionless. "
                "Later forecasts stay fixed. [x]₊ removes negative estimates."
            )
            st.write(
                "t is the current interval. H is the maximum number of intervals "
                "to plan. h is the exclusive end index, capped at event end T."
            )
            numbers(
                "17:00 · Home 1 has zero prior error. Its estimate is "
                "0.50 + 0.5 × (0.50 − 0.50) = 0.50 kW. Plan both intervals."
            )
            st.write(
                "17:30 · The first reading is now available. Update Home 1 to "
                "0.50 + 0.5 × (3 − 0.50) = 1.75 kW. Each other forecast remains "
                "2.25 kW. Plan only the last half-hour."
            )
            st.latex(r"h=\min(t+H,T)")

        else:
            st.write("Use every original prediction from the start to the end of the event.")
            st.latex(r"\hat L_{ik}=f_{ik},\quad 0\le k<T")
            st.write(
                "i identifies a home. k is the interval index starting at zero. "
                "T counts intervals. L̂ and f are planned and original demand in kW."
            )
            numbers(
                "Both intervals · Home 1 stays at 0.50 kW. Homes 2–5 each stay "
                "at 2.25 kW. The predicted total is 0.50 + 4 × 2.25 = 9.50 kW."
            )
    with step("3 · Solve rolling MILP" if rolling else "3 · Solve once for the event"):
        st.write(
            "Solve again at each interval using updated energy."
            if rolling
            else "Solve once with t = 0 and h = T. Keep all commands."
        )
        numbers(
            "17:00 · The plan covers two half-hours. The 10 kW request exceeds "
            "forecast demand of 9.5 kW by 0.5 kW. Each interval delivers 5 kWh, "
            "including 0.25 kWh exported. Several allocations tie."
        )
        st.write(
            "Each kWh delivered saves a £20 shortfall penalty. Wear costs 2p/kWh. "
            "Avoiding a purchase saves 25p/kWh, while exporting earns 5p/kWh. "
            "The solver therefore covers forecast demand before exporting."
        )
        st.write("Planned cost in pence for both intervals, with no penalties")
        st.latex(r"J_0=2(2\times5-5\times0.25)=17.5")
        if rolling:
            st.write(
                "17:30 · Recalculate using updated stored energy and demand of "
                "1.75 + 4 × 2.25 = 10.75 kW. Planned imports are "
                "(10.75 − 10) × 0.5 = 0.375 kWh. Remaining cost in pence"
            )
            st.latex(r"J_1=25(0.375)+2(5)=19.375")
            st.caption("This replaces the original second interval. Do not add the two plans.")
        else:
            st.write("17:30 · No second solve. The original schedule still assumes 9.5 kW.")
        st.caption("Shared by MPC and MILP · separate two-hour example")
        if st.button(
            "Matrix and solver details",
            key="matrix_mpc" if rolling else "matrix_milp",
            width="stretch",
        ):
            matrix_guide()
    branch("Feasible plan?")
    with st.expander("4 · No — stop and diagnose"):
        st.write(
            "Without a usable solution the run stops here. No new command is issued "
            "and there is no automatic RBC fallback. A timeout alone does not prove "
            "infeasibility. Check solver status, starting charge, reachable reserve "
            "and connection limits before retrying. A missed target can incur a "
            "penalty while the plan remains feasible."
        )
        numbers(
            "This branch is skipped. Each battery can provide 3 kW for one hour "
            "and retain 9 − 3 / 0.95 ≈ 5.84 kWh, above the 2 kWh reserve. "
            "The solver finds a feasible schedule."
        )
    with st.expander("4 · Yes — take first move" if rolling else "4 · Yes — store schedule"):
        st.latex(r"u_{i,k}=c^*_{i,k}-d^*_{i,k}")
        st.write(
            "Take only k = t. Discard subsequent commands and solve again next time."
            if rolling
            else "Store every k. Later feedback affects local protection only."
        )
        st.write(
            "The star marks the chosen solution. Subtract discharge d from "
            "charge c for the command u in kW at home i in interval k."
        )
        moves("MPC" if rolling else "MILP")
    with step("5 · Apply first move" if rolling else "5 · Apply scheduled move"):
        protection("MPC" if rolling else "MILP")
