"""Scalable engineering figures for the Optimal Control screens."""

from base64 import b64encode
from html import escape

INK = "#102f49"
BLUE = "#2364af"
TEAL = "#00745e"
AMBER = "#b44a07"
GREY = "#496377"


class Figure:
    def __init__(self, width: int, height: int, title: str):
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" font-family="Arial,sans-serif">'
            f'<title>{escape(title)}</title><rect width="100%" height="100%" fill="white"/>'
        ]
        self.parts.append("<defs>")
        for color in (INK, BLUE, TEAL, AMBER):
            self.parts.append(
                f'<marker id="m{color[1:]}" markerWidth="9" markerHeight="9" '
                'refX="8" refY="4.5" orient="auto-start-reverse" markerUnits="userSpaceOnUse">'
                f'<path d="M0 0 L9 4.5 L0 9Z" fill="{color}"/></marker>'
            )
        self.parts.append("</defs>")

    def text(
        self, x: int, y: int, value: str, size: int = 14, color: str = INK, bold: bool = False
    ) -> None:
        self.parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{700 if bold else 400}" text-anchor="middle">{escape(value)}</text>'
        )

    def rect(
        self, x: int, y: int, w: int, h: int, fill: str, stroke: str = "none", r: int = 9
    ) -> None:
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" '
            f'fill="{fill}" stroke="{stroke}"/>'
        )

    def node(self, x: int, y: int, w: int, title: str, note: str = "", dark: bool = False) -> None:
        self.rect(x - w // 2, y - 25, w, 50, INK if dark else "#ffffff", "#c9dbe4")
        self.text(x, y - 3 if note else y + 5, title, 15, "white" if dark else INK, True)
        if note:
            self.text(x, y + 15, note, 13, "#dcf1fa" if dark else GREY)

    def line(self, d: str, color: str = INK, both: bool = False) -> None:
        tip = f"url(#m{color[1:]})"
        extra = f' marker-start="{tip}"' if both else ""
        if color == BLUE:
            extra += ' stroke-dasharray="5 4"'
        width = {BLUE: 1.8, TEAL: 4.6, AMBER: 2.7, INK: 1.8}[color]
        self.parts.append(
            f'<path d="{d}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" marker-end="{tip}"{extra}/>'
        )

    def svg(self) -> str:
        return "".join(self.parts) + "</svg>"


def architecture() -> str:
    g = Figure(1200, 440, "Five-home flexibility · NESO, remote aggregator and home gateways")
    purple = "#67409b"
    for x, label, color in [(12, "Data", BLUE), (116, "Command", AMBER), (264, "Power", TEAL)]:
        g.line(f"M{x} 21 h32", color)
        g.text(x + (79 if color == AMBER else 63), 26, label, 14, color, True)
    g.text(455, 26, "Assumed timing", 14, purple, True)
    g.text(986, 26, "Historical replay · 30-minute data · no live commands", 15, GREY)
    g.rect(4, 48, 205, 384, "#f2f5f8", "#cfdae3", 14)
    g.rect(345, 48, 311, 384, "#ecf4fb", "#bad1eb", 14)
    g.rect(812, 48, 384, 384, "#edf8f5", "#acd9ce", 14)
    g.text(106, 80, "01   Grid operator", 17, INK, True)
    g.node(106, 143, 178, "NESO", "Operations centre", True)
    g.text(106, 208, "National request", 15, INK, True)
    g.text(106, 232, "Power (MW) + window", 14, GREY)
    g.text(106, 257, "As needed", 14, purple, True)
    g.node(106, 361, 178, "Delivery report", "Service performance")
    g.text(277, 116, "Event notice", 14, BLUE, True)
    g.line("M196 143 H358", BLUE)
    g.text(277, 219, "Secure", 14, GREY)
    g.text(277, 238, "service API", 14, GREY)
    g.text(277, 337, "After event", 14, purple, True)
    g.line("M360 257 H353 V361 H196", BLUE)
    g.text(500, 80, "02   Remote aggregator", 17, INK, True)
    g.node(500, 143, 280, "Match homes to local target", "Reduction in kW · battery limits")
    g.line("M443 169 V215")
    g.node(500, 242, 280, "Supervisory controller", "RBC  /  MPC  /  fixed MILP plan", True)
    g.text(500, 290, "RBC / MPC · every 30 min", 14, purple, True)
    g.text(500, 310, "MILP · once per event", 14, purple, True)
    g.node(500, 361, 280, "Demand history → LightGBM", "One forecast per home")
    g.text(500, 412, "30 min averages · daily forecasts", 14, purple, True)
    g.line("M620 335 V269", INK)
    g.text(732, 98, "Internet", 15, INK, True)
    g.text(732, 119, "Broadband / 4G", 14, GREY)
    g.text(732, 187, "Setpoint (kW)", 14, AMBER, True)
    g.text(732, 210, "Every 30 min", 14, purple, True)
    g.line("M641 230 H783 V149 H843", AMBER)
    g.text(732, 318, "Meter + SoC", 14, BLUE, True)
    g.text(732, 340, "Every minute", 14, purple, True)
    g.line("M844 162 H802 V361 H641", BLUE)
    g.text(1004, 79, "03   Five homes · one gateway each", 17, INK, True)
    for i in range(5):
        x = 824 + 73 * i
        g.rect(x, 91, 67, 24, "#d4ebe5", r=5)
        g.text(x + 33, 108, f"Home {i + 1}", 13, TEAL, True)
    g.node(1004, 155, 318, "Local energy gateway", "Relay commands · collect readings")
    g.line("M866 238 V181", BLUE)
    g.text(902, 204, "SoC", 14, BLUE, True)
    g.text(902, 224, "1 s", 14, purple, True)
    g.line("M1004 181 V238", AMBER)
    g.text(1027, 215, "kW", 14, AMBER, True)
    g.node(879, 265, 106, "Battery", "BMS + cells")
    g.node(1004, 265, 106, "Inverter", "Actuator")
    g.node(1120, 265, 88, "AC bus")
    g.line("M933 265 H949", TEAL, True)
    g.line("M1058 265 H1074", TEAL, True)
    g.node(911, 350, 158, "Home loads", "Local consumption")
    g.node(1118, 350, 128, "Grid meter", "Import / export")
    g.line("M1120 291 V324", TEAL, True)
    g.line("M1118 306 H911 V324", TEAL)
    g.line("M1152 324 V310 H1185 V194 H1146 V181", BLUE)
    g.text(1115, 209, "Meter data", 14, BLUE, True)
    g.text(1115, 228, "10 s", 14, purple, True)
    g.line("M1118 376 V396", TEAL, True)
    g.rect(826, 397, 356, 27, INK, r=6)
    g.text(1004, 416, "Local grid · AC service cable", 14, "white", True)
    return g.svg()


def feedback() -> str:
    g = Figure(410, 613, "Feedback control with inverter, battery plant and sensors")
    g.node(104, 35, 190, "Reference r(k)", "Requested reduction")
    g.node(306, 35, 190, "Forecast L̂", "MPC and MILP")
    g.line("M104 61 V107")
    g.line("M306 61 V107")
    g.text(205, 88, "kW · operating limits", 13)
    g.node(205, 134, 304, "Supervisory controller", "RBC  /  MPC  /  fixed MILP plan", True)
    g.rect(69, 120, 28, 28, "#bdeae1", r=14)
    g.text(83, 139, "A", 15, INK, True)
    g.line("M174 160 V217", AMBER)
    g.text(246, 184, "u(k) · requested", 14, AMBER, True)
    g.text(248, 202, "battery power", 14, AMBER)
    g.node(174, 244, 246, "Actuator", "Inverter + local protection")
    g.line("M145 270 V331", AMBER)
    g.text(76, 297, "Applied kW", 14, AMBER)
    g.text(273, 293, "Disturbance L(k)", 14, INK, True)
    g.text(273, 310, "Home demand", 13, GREY)
    g.line("M236 314 V331")
    g.node(174, 358, 272, "Plant · five battery systems", "State E(k) = stored energy", True)
    g.line("M174 384 V422")
    g.node(174, 449, 278, "Outputs y(k)", "Grid exchange + battery state")
    g.line("M174 475 V519", BLUE)
    g.node(174, 546, 284, "Sensors and estimator", "Meters · BMS · demand estimate")
    g.line("M317 546 H383 V134 H359", BLUE)
    g.parts.append(
        '<text transform="translate(370 352) rotate(-90)" text-anchor="middle" '
        'font-size="15" fill="#2364af">Feedback to RBC / MPC · energy and past demand</text>'
    )
    g.text(205, 601, "MILP keeps its plan. Local limits still apply.", 14, GREY)
    return g.svg()


def image_tag(svg: str, alt: str) -> str:
    data = b64encode(svg.encode()).decode()
    return f'<img src="data:image/svg+xml;base64,{data}" alt="{escape(alt)}" style="width:100%"/>'
