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
    g = Figure(410, 1058, "Proposed timing and physical links for five homes")
    timing = "#67409b"

    def period(x: int, y: int, label: str) -> None:
        g.text(x, y, label, 14, timing, True)

    for x, label, color in [(5, "Data", BLUE), (88, "Command", AMBER), (215, "Power", TEAL)]:
        g.line(f"M{x} 17 h24", color)
        g.text(x + (67 if color == AMBER else 50), 22, label, 14, color, True)
    period(352, 22, "◷ Timing")
    g.node(205, 68, 380, "01   Grid operations centre", "NESO · flexibility request", True)
    g.line("M39 94 V162", BLUE)
    g.line("M371 162 V95", BLUE)
    g.text(116, 114, "Event + window", 14, BLUE)
    g.text(294, 114, "Delivery report", 14, BLUE)
    period(116, 133, "As needed")
    period(294, 133, "After each event")
    g.text(205, 154, "Secure service API", 13, GREY)
    g.rect(5, 165, 400, 285, "#ecf4fb", "#bad1eb", 14)
    g.text(205, 191, "02   Remote aggregator control centre", 17, INK, True)
    g.node(107, 234, 182, "Demand history", "Meter data by home")
    g.node(303, 234, 182, "LightGBM", "5 household forecasts")
    g.line("M199 234 H211")
    period(107, 280, "30 min averages")
    period(303, 280, "Daily forecast")
    g.line("M303 288 V310")
    g.text(111, 302, "Local kW target + limits", 13)
    g.node(205, 337, 360, "Match homes → select controller", "Match once per request", True)
    period(205, 385, "RBC / MPC · update every 30 min")
    period(205, 407, "MILP · plan once per event")
    g.text(205, 434, "Operator dashboard · verify delivery", 14, GREY)
    g.line("M30 451 V545", AMBER)
    g.line("M380 545 V452", BLUE)
    g.text(205, 473, "Internet · broadband or cellular", 15, INK, True)
    g.text(114, 496, "↓ Battery setpoint", 14, AMBER, True)
    g.text(294, 496, "Meter + SoC ↑", 14, BLUE, True)
    period(114, 516, "Every 30 min")
    period(294, 516, "Every 1 min")
    g.text(205, 537, "Separate secure link to each home", 13, GREY)
    g.rect(5, 547, 400, 426, "#edf8f5", "#acd9ce", 14)
    g.text(205, 572, "03   Five separate homes", 17, INK, True)
    for i in range(5):
        x = 18 + 76 * i
        g.rect(x, 584, 69, 27, "#d4ebe5", r=5)
        g.text(x + 34, 602, f"Home {i + 1}", 13, TEAL, True)
    g.text(205, 635, "Inside each home · repeated five times", 14, INK, True)
    g.node(205, 675, 320, "Local energy gateway", "Forward commands on arrival")
    g.line("M205 701 V783", AMBER)
    g.line("M64 783 V701", BLUE)
    g.line("M354 899 V859 H392 V713 H343 V701", BLUE)
    g.text(110, 733, "SoC", 14, BLUE, True)
    period(110, 755, "1 s")
    g.text(230, 733, "kW", 14, AMBER, True)
    g.text(322, 733, "Meter data", 14, BLUE, True)
    period(322, 755, "10 s")
    g.node(64, 810, 104, "Battery", "BMS + cells")
    g.node(198, 810, 118, "Inverter", "Hold setpoint")
    g.node(322, 810, 90, "AC bus")
    g.line("M117 810 H137", TEAL, True)
    g.line("M259 810 H275", TEAL, True)
    g.node(106, 925, 156, "Home loads", "Local consumption")
    g.node(322, 925, 130, "Grid meter", "Import / export")
    g.line("M322 837 V898", TEAL, True)
    g.line("M321 871 H106 V898", TEAL)
    g.line("M322 952 V1012", TEAL, True)
    g.text(156, 995, "AC service cable · continuous power", 14, TEAL, True)
    g.rect(9, 1014, 392, 39, INK)
    g.text(205, 1039, "Local distribution network", 16, "white", True)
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
