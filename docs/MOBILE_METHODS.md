# Building Energy Lab | Controller notes

## What can we know at 17:00?

The meter records energy over half hours. Dividing the energy in kWh by 0.5 hours gives the average power in kW. An instantaneous meter reading at 17:00 cannot tell us the average for 17:00–17:30.

**Completed readings** is the default. We assume the measurement for 16:30–17:00 arrives at 17:00 with no reporting delay. The first decision uses the observation immediately before the event on the mapped 2013 replay day. No actual demand from the upcoming interval enters the scheduling decision.

**Ideal feedback** is a sensitivity test. RBC and MPC see the average for 17:00–17:30 at 17:00. This introduces look-ahead bias. It illustrates what better demand information might change. It cannot establish real-time performance. MILP keeps the same forecast schedule in both modes.

## What each method does

| Controller | Decision at 17:00 in Completed readings | Decision at 17:30 |
|---|---|---|
| Rule-based control (RBC) | Estimate each home's demand from 16:30–17:00. Protect the reserve and cover estimated demand first. Share any remaining request among batteries with spare power. | Repeat the rules with updated charge and the newly completed reading. |
| Model predictive control (MPC) | Update the first forecast using the last forecast error. Optimise over the available horizon and apply one action. | Move the horizon forward, update each battery's stored energy and the first forecast, then solve again. |
| Standalone mixed-integer linear programming (MILP) | Use a single schedule calculated from the original forecast for the whole event. | Apply the next scheduled action, subject to operating limits. |

MPC uses a MILP solver for each plan. The standalone method uses the same type of solver only once. All three methods apply battery and grid limits during replay. Actual demand determines import and export at each household meter.

### Example for one home

The last forecast was 0.4 kW. The completed reading is 0.7 kW. The original forecast for the next interval is 0.5 kW.

- RBC estimates 0.7 kW.
- MPC estimates 0.5 + 0.5 × (0.7 − 0.4) = 0.65 kW. Later forecasts remain unchanged. The first estimate cannot be negative.
- MILP retains its original 0.5 kW forecast for this interval.

The gain of 0.5 is an illustrative design choice. It has not been tuned or validated on a separate dataset. Correcting an error can make the next estimate worse if demand changes direction.

## Reading the results

A 10 kW request for one hour means 10 kWh of demand reduction relative to uncontrolled household demand. Both serving local loads and exporting contribute. Each home has its own meter. One home can buy while another sells.

Target met measures delivery. Cost measures purchases minus export revenue plus battery wear and penalties for missed delivery and low final charge. Lower is better. Negative cost means sales covered the costs included in the event model. The model excludes the cost of charging before the event or refilling afterwards.

For 6 November 2025, MPC bought 0.305 kWh with completed readings and zero with ideal feedback. Both met the full request. That difference is due to the information given to the controller. The events use historical NESO dates and mapped 2013 household demand. These are simulations, not measured financial returns.
