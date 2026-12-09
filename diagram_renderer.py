"""
diagram_renderer.py
Generates 3D-styled vector (SVG for Browser) and high-DPI anti-aliased raster
(PNG via Pillow for Word .docx and PDF .pdf) diagrams for Class XI Computer Science:
  - Proper IEEE/ANSI 3D Logic Gates (AND, OR, NOT, NAND, NOR, XOR, XNOR) with
    extruded 3D depth shadows, highlights, inversion bubbles, terminal pins, and
    cleanly aligned orthogonal circuit connections.
  - 3-Variable K-Map grouped loops, Signal Waves & ADC/DAC, SDLC, OSI vs TCP/IP,
    ER Models, Searching/Control Flowcharts, Bitwise masks, and IoT Architecture.
"""

from __future__ import annotations

import html
import io
import math
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

# Palette: White & Light Blue with deep navy outlines & 3D extrusion bevels
C_BG = "#F8FBFF"
C_BORDER = "#BAE6FD"
C_DEPTH = "#0369A1"       # 3D extruded bottom-right face
C_FACE_TOP = "#E0F2FE"    # Bright light-blue gate/box face
C_FACE_ALT = "#DBEAFE"
C_STROKE = "#0C4A6E"      # Crisp dark navy outline
C_WIRE_A = "#0284C7"      # Signal wire blue
C_WIRE_B = "#0369A1"
C_WIRE_Y = "#0F172A"      # Output wire dark slate
C_LOOP1 = "#0284C7"
C_LOOP2 = "#0D9488"
C_TEXT = "#0F172A"
C_SUBTEXT = "#334155"

_PNG_CACHE: Dict[str, bytes] = {}
_SVG_CACHE: Dict[str, str] = {}


def _load_pil_font(size: int, bold: bool = False) -> Any:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    )
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


class _SceneCanvas:
    def __init__(self, width: int, height: int, title: str = "") -> None:
        self.w = width
        self.h = height
        self.title = title
        # Layer ordering: under -> wires -> shapes -> bubbles -> labels
        self._svg_layers: Dict[str, List[str]] = {
            "under": [],
            "wires": [],
            "shapes": [],
            "bubbles": [],
            "labels": [],
        }
        self._pil_layers: Dict[str, List[Callable[[ImageDraw.ImageDraw, int], None]]] = {
            "under": [],
            "wires": [],
            "shapes": [],
            "bubbles": [],
            "labels": [],
        }

    def _add_svg(self, layer: str, s: str) -> None:
        self._svg_layers[layer].append(s)

    def _add_pil(self, layer: str, fn: Callable[[ImageDraw.ImageDraw, int], None]) -> None:
        self._pil_layers[layer].append(fn)

    @staticmethod
    def _gate_points(kind: str, x: float, y: float, w: float, h: float) -> List[Tuple[float, float]]:
        k = kind.upper()
        pts: List[Tuple[float, float]] = []
        steps = 22
        if k in ("AND", "NAND"):
            body_w = w * (0.85 if k == "NAND" else 1.0)
            arc_rx = body_w * 0.48
            flat_x = x + body_w - arc_rx
            cy = y + h / 2.0
            ry = h / 2.0
            pts.append((x, y))
            pts.append((flat_x, y))
            for i in range(steps + 1):
                ang = -math.pi / 2 + math.pi * (i / steps)
                pts.append((flat_x + arc_rx * math.cos(ang), cy + ry * math.sin(ang)))
            pts.append((x, y + h))
            return pts

        if k in ("OR", "NOR", "XOR", "XNOR"):
            has_bubble = k in ("NOR", "XNOR")
            body_w = w * (0.86 if has_bubble else 1.0)
            x0 = x + (w * 0.09 if k in ("XOR", "XNOR") else 0.0)
            tip_x = x + body_w
            cy = y + h / 2.0
            for i in range(steps + 1):
                t = i / steps
                px = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * (x0 + body_w * 0.55) + t ** 2 * tip_x
                py = (1 - t) ** 2 * y + 2 * (1 - t) * t * (y + h * 0.04) + t ** 2 * cy
                pts.append((px, py))
            for i in range(1, steps + 1):
                t = i / steps
                px = (1 - t) ** 2 * tip_x + 2 * (1 - t) * t * (x0 + body_w * 0.55) + t ** 2 * x0
                py = (1 - t) ** 2 * cy + 2 * (1 - t) * t * (y + h * 0.96) + t ** 2 * (y + h)
                pts.append((px, py))
            for i in range(1, steps):
                t = i / steps
                px = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * (x0 + body_w * 0.22) + t ** 2 * x0
                py = (1 - t) ** 2 * (y + h) + 2 * (1 - t) * t * cy + t ** 2 * y
                pts.append((px, py))
            return pts

        tri_w = w * 0.78
        return [(x, y), (x + tri_w, y + h / 2.0), (x, y + h)]

    @staticmethod
    def _xor_back_arc(x: float, y: float, w: float, h: float) -> List[Tuple[float, float]]:
        pts: List[Tuple[float, float]] = []
        steps = 18
        cy = y + h / 2.0
        for i in range(steps + 1):
            t = i / steps
            px = (1 - t) ** 2 * x + 2 * (1 - t) * t * (x + w * 0.20) + t ** 2 * x
            py = (1 - t) ** 2 * y + 2 * (1 - t) * t * cy + t ** 2 * (y + h)
            pts.append((px, py))
        return pts

    @staticmethod
    def _diamond_points(x: float, y: float, w: float, h: float) -> List[Tuple[float, float]]:
        return [(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)]

    def box3d(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str = C_FACE_TOP,
        depth_color: str = C_DEPTH,
        stroke: str = C_STROKE,
        rx: int = 8,
        title: str = "",
        subtitle: str = "",
        title_size: int = 12,
        sub_size: int = 10,
        layer: str = "shapes",
    ) -> None:
        dx, dy = 4, 4
        self._add_svg(
            layer,
            f'<rect x="{x + dx:.1f}" y="{y + dy:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
            f'fill="{depth_color}" opacity="0.88"/>'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>'
            f'<line x1="{x + rx:.1f}" y1="{y + 2:.1f}" x2="{x + w - rx:.1f}" y2="{y + 2:.1f}" '
            f'stroke="#FFFFFF" stroke-width="1.4" opacity="0.85"/>',
        )
        if title:
            ty = y + h / 2 - (6 if subtitle else -4)
            self._add_svg(
                "labels",
                f'<text x="{x + w / 2:.1f}" y="{ty:.1f}" text-anchor="middle" '
                f'font-family="Segoe UI, DejaVu Sans, sans-serif" font-size="{title_size}" '
                f'font-weight="700" fill="{C_TEXT}">{html.escape(title)}</text>',
            )
        if subtitle:
            self._add_svg(
                "labels",
                f'<text x="{x + w / 2:.1f}" y="{y + h / 2 + 12:.1f}" text-anchor="middle" '
                f'font-family="Segoe UI, DejaVu Sans, sans-serif" font-size="{sub_size}" '
                f'fill="{C_SUBTEXT}">{html.escape(subtitle)}</text>',
            )

        def _draw_pil(draw: ImageDraw.ImageDraw, s: int) -> None:
            draw.rounded_rectangle([(x + dx) * s, (y + dy) * s, (x + w + dx) * s, (y + h + dy) * s], radius=rx * s, fill=depth_color)
            draw.rounded_rectangle([x * s, y * s, (x + w) * s, (y + h) * s], radius=rx * s, fill=fill, outline=stroke, width=max(2, int(1.8 * s)))

        self._add_pil(layer, _draw_pil)

        if title or subtitle:
            def _draw_txt(draw: ImageDraw.ImageDraw, s: int) -> None:
                if title:
                    ty = (y + h / 2 - (7 if subtitle else 0)) * s
                    draw.text(((x + w / 2) * s, ty), title, font=_load_pil_font(title_size * s, bold=True), fill=C_TEXT, anchor="mm")
                if subtitle:
                    draw.text(((x + w / 2) * s, (y + h / 2 + 11) * s), subtitle, font=_load_pil_font(sub_size * s, bold=False), fill=C_SUBTEXT, anchor="mm")

            self._add_pil("labels", _draw_txt)

    def oval3d(self, cx: float, cy: float, rx: float, ry: float, label: str = "", size: int = 11) -> None:
        dx, dy = 3, 3
        self._add_svg(
            "shapes",
            f'<ellipse cx="{cx + dx:.1f}" cy="{cy + dy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{C_DEPTH}" opacity="0.85"/>'
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="url(#boxGrad)" stroke="{C_STROKE}" stroke-width="1.8"/>',
        )
        if label:
            self._add_svg(
                "labels",
                f'<text x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle" font-family="Segoe UI, DejaVu Sans, sans-serif" '
                f'font-size="{size}" font-weight="700" fill="{C_TEXT}">{html.escape(label)}</text>',
            )

        def _draw_pil(draw: ImageDraw.ImageDraw, s: int) -> None:
            draw.ellipse([(cx - rx + dx) * s, (cy - ry + dy) * s, (cx + rx + dx) * s, (cy + ry + dy) * s], fill=C_DEPTH)
            draw.ellipse([(cx - rx) * s, (cy - ry) * s, (cx + rx) * s, (cy + ry) * s], fill=C_FACE_TOP, outline=C_STROKE, width=2 * s)
            if label:
                draw.text((cx * s, cy * s), label, font=_load_pil_font(size * s, True), fill=C_TEXT, anchor="mm")

        self._add_pil("shapes", _draw_pil)

    def diamond3d(self, x: float, y: float, w: float, h: float, label: str = "", size: int = 11) -> None:
        pts = self._diamond_points(x, y, w, h)
        pts_sh = [(px + 4, py + 4) for px, py in pts]
        p_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        sh_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts_sh)
        self._add_svg(
            "shapes",
            f'<polygon points="{sh_str}" fill="{C_DEPTH}" opacity="0.85"/>'
            f'<polygon points="{p_str}" fill="#DBEAFE" stroke="{C_STROKE}" stroke-width="1.8"/>',
        )
        if label:
            self._add_svg(
                "labels",
                f'<text x="{x + w / 2:.1f}" y="{y + h / 2 + 4:.1f}" text-anchor="middle" '
                f'font-family="Segoe UI, DejaVu Sans, sans-serif" font-size="{size}" font-weight="700" fill="{C_TEXT}">'
                f'{html.escape(label)}</text>',
            )

        def _draw_pil(draw: ImageDraw.ImageDraw, s: int) -> None:
            draw.polygon([(px * s, py * s) for px, py in pts_sh], fill=C_DEPTH)
            draw.polygon([(px * s, py * s) for px, py in pts], fill="#DBEAFE", outline=C_STROKE, width=2 * s)
            if label:
                draw.text(((x + w / 2) * s, (y + h / 2) * s), label, font=_load_pil_font(size * s, True), fill=C_TEXT, anchor="mm")

        self._add_pil("shapes", _draw_pil)

    def gate3d(
        self,
        kind: str,
        x: float,
        y: float,
        w: float = 96,
        h: float = 58,
        bubble_input_top: bool = False,
        bubble_input_bot: bool = False,
        label_inside: bool = True,
    ) -> Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]:
        """
        Render a 3D beveled IEEE standard logic gate and return exact wire connection pins:
          (top_in_pin, bottom_in_pin, output_pin).
        """
        k = kind.upper()
        dx, dy = 4.5, 4.5
        pts = self._gate_points(k, x, y, w, h)
        pts_sh = [(px + dx, py + dy) for px, py in pts]
        p_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        sh_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts_sh)

        self._add_svg(
            "shapes",
            f'<polygon points="{sh_str}" fill="{C_DEPTH}" stroke="{C_DEPTH}" stroke-width="1.5" stroke-linejoin="round"/>'
            f'<polygon points="{p_str}" fill="url(#gateGrad)" stroke="{C_STROKE}" stroke-width="2.1" stroke-linejoin="round"/>',
        )
        if k in ("XOR", "XNOR"):
            arc = self._xor_back_arc(x, y, w, h)
            arc_d = "M " + " L ".join(f"{px:.1f},{py:.1f}" for px, py in arc)
            self._add_svg("shapes", f'<path d="{arc_d}" fill="none" stroke="{C_STROKE}" stroke-width="2.2" stroke-linecap="round"/>')

        has_out_bubble = k in ("NOT", "NAND", "NOR", "XNOR")
        r_bub = 5.5
        body_tip_x = (
            x + w * 0.78 if k == "NOT"
            else (x + w * 0.85 if k == "NAND" else (x + w * 0.86 if k in ("NOR", "XNOR") else x + w))
        )
        if has_out_bubble:
            bx = body_tip_x + r_bub
            by = y + h / 2.0
            self._add_svg(
                "bubbles",
                f'<circle cx="{bx + 2:.1f}" cy="{by + 2:.1f}" r="{r_bub}" fill="{C_DEPTH}"/>'
                f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{r_bub}" fill="#FFFFFF" stroke="{C_STROKE}" stroke-width="2"/>',
            )
            out_pin = (bx + r_bub, by)
        else:
            out_pin = (body_tip_x, y + h / 2.0)

        # Exact concave curve x-coordinate for OR/NOR/XOR/XNOR at y+0.28h and y+0.72h
        in_x = x + (w * 0.14 if k in ("XOR", "XNOR") else (w * 0.08 if k in ("OR", "NOR") else 0.0))
        if k == "NOT":
            top_in = (x, y + h / 2.0)
            bot_in = (x, y + h / 2.0)
        else:
            top_in = (in_x, y + h * 0.28)
            bot_in = (in_x, y + h * 0.72)

        for has_b, pin in ((bubble_input_top, top_in), (bubble_input_bot, bot_in)):
            if has_b:
                bx_i = pin[0] - 4.5
                self._add_svg(
                    "bubbles",
                    f'<circle cx="{bx_i:.1f}" cy="{pin[1]:.1f}" r="4.5" fill="#FFFFFF" stroke="{C_STROKE}" stroke-width="2"/>',
                )

        if label_inside:
            lx = x + w * (0.33 if k == "NOT" else 0.45)
            ly = y + h / 2.0
            self._add_svg(
                "labels",
                f'<text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="middle" '
                f'font-family="Segoe UI, DejaVu Sans, sans-serif" font-size="11.5" font-weight="800" fill="{C_STROKE}">{html.escape(k)}</text>',
            )

        def _draw_pil(draw: ImageDraw.ImageDraw, s: int) -> None:
            draw.polygon([(px * s, py * s) for px, py in pts_sh], fill=C_DEPTH)
            draw.polygon([(px * s, py * s) for px, py in pts], fill=C_FACE_TOP, outline=C_STROKE, width=2 * s)
            if k in ("XOR", "XNOR"):
                arc = self._xor_back_arc(x, y, w, h)
                draw.line([(px * s, py * s) for px, py in arc], fill=C_STROKE, width=2 * s)

        self._add_pil("shapes", _draw_pil)

        def _draw_bubbles_pil(draw: ImageDraw.ImageDraw, s: int) -> None:
            if has_out_bubble:
                bx = body_tip_x + r_bub
                by = y + h / 2.0
                draw.ellipse([(bx - r_bub + 2) * s, (by - r_bub + 2) * s, (bx + r_bub + 2) * s, (by + r_bub + 2) * s], fill=C_DEPTH)
                draw.ellipse([(bx - r_bub) * s, (by - r_bub) * s, (bx + r_bub) * s, (by + r_bub) * s], fill="#FFFFFF", outline=C_STROKE, width=2 * s)
            for has_b, pin in ((bubble_input_top, top_in), (bubble_input_bot, bot_in)):
                if has_b:
                    cx_b, cy_b = pin[0] - 4.5, pin[1]
                    draw.ellipse([(cx_b - 4.5) * s, (cy_b - 4.5) * s, (cx_b + 4.5) * s, (cy_b + 4.5) * s], fill="#FFFFFF", outline=C_STROKE, width=2 * s)

        self._add_pil("bubbles", _draw_bubbles_pil)

        if label_inside:
            lx = x + w * (0.33 if k == "NOT" else 0.45)
            ly = y + h / 2.0
            self._add_pil("labels", lambda d, s, _lx=lx, _ly=ly, _k=k: d.text((_lx * s, _ly * s), _k, font=_load_pil_font(11 * s, True), fill=C_STROKE, anchor="mm"))

        if bubble_input_top:
            top_in = (top_in[0] - 9.0, top_in[1])
        if bubble_input_bot:
            bot_in = (bot_in[0] - 9.0, bot_in[1])
        return top_in, bot_in, out_pin

    def wire(
        self,
        pts: List[Tuple[float, float]],
        color: str = C_WIRE_A,
        width: float = 2.4,
        arrow: bool = False,
        dot_start: bool = False,
        dot_end: bool = False,
    ) -> None:
        p_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        self._add_svg(
            "wires",
            f'<polyline points="{p_str}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>',
        )
        if dot_start:
            sx, sy = pts[0]
            self._add_svg("bubbles", f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="3.8" fill="{color}"/>')
        if dot_end:
            ex, ey = pts[-1]
            self._add_svg("bubbles", f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="4.0" fill="#FFFFFF" stroke="{color}" stroke-width="2.2"/>')
        if arrow and len(pts) >= 2:
            x1, y1 = pts[-2]
            x2, y2 = pts[-1]
            ang = math.atan2(y2 - y1, x2 - x1)
            sz = 7.5
            a1 = (x2 - sz * math.cos(ang - 0.45), y2 - sz * math.sin(ang - 0.45))
            a2 = (x2 - sz * math.cos(ang + 0.45), y2 - sz * math.sin(ang + 0.45))
            self._add_svg("bubbles", f'<polygon points="{x2:.1f},{y2:.1f} {a1[0]:.1f},{a1[1]:.1f} {a2[0]:.1f},{a2[1]:.1f}" fill="{color}"/>')

        def _draw_wire(draw: ImageDraw.ImageDraw, s: int) -> None:
            draw.line([(px * s, py * s) for px, py in pts], fill=color, width=max(2, int(width * s)), joint="curve")

        self._add_pil("wires", _draw_wire)

        def _draw_dots(draw: ImageDraw.ImageDraw, s: int) -> None:
            if dot_start:
                sx, sy = pts[0]
                draw.ellipse([(sx - 3.8) * s, (sy - 3.8) * s, (sx + 3.8) * s, (sy + 3.8) * s], fill=color)
            if dot_end:
                ex, ey = pts[-1]
                draw.ellipse([(ex - 4.0) * s, (ey - 4.0) * s, (ex + 4.0) * s, (ey + 4.0) * s], fill="#FFFFFF", outline=color, width=2 * s)
            if arrow and len(pts) >= 2:
                x1, y1 = pts[-2]
                x2, y2 = pts[-1]
                ang = math.atan2(y2 - y1, x2 - x1)
                sz = 8.0
                a1 = (x2 - sz * math.cos(ang - 0.45), y2 - sz * math.sin(ang - 0.45))
                a2 = (x2 - sz * math.cos(ang + 0.45), y2 - sz * math.sin(ang + 0.45))
                draw.polygon([(x2 * s, y2 * s), (a1[0] * s, a1[1] * s), (a2[0] * s, a2[1] * s)], fill=color)

        if dot_start or dot_end or arrow:
            self._add_pil("bubbles", _draw_dots)

    def label(
        self,
        x: float,
        y: float,
        txt: str,
        size: int = 12,
        bold: bool = True,
        color: str = C_TEXT,
        anchor: str = "middle",
    ) -> None:
        svg_anc = {"left": "start", "right": "end"}.get(anchor, "middle")
        pil_anc = {"left": "lm", "right": "rm"}.get(anchor, "mm")
        fw = "700" if bold else "400"
        self._add_svg(
            "labels",
            f'<text x="{x:.1f}" y="{y + size * 0.34:.1f}" text-anchor="{svg_anc}" '
            f'font-family="Segoe UI, DejaVu Sans, sans-serif" font-size="{size}" font-weight="{fw}" fill="{color}">'
            f'{html.escape(txt)}</text>',
        )
        self._add_pil("labels", lambda d, s, _x=x, _y=y, _t=txt, _sz=size, _b=bold, _c=color, _a=pil_anc: d.text((_x * s, _y * s), _t, font=_load_pil_font(_sz * s, _b), fill=_c, anchor=_a))

    def line(self, x1: float, y1: float, x2: float, y2: float, color: str = C_BORDER, width: float = 1.5) -> None:
        self._add_svg("wires", f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{width}"/>')
        self._add_pil("wires", lambda d, s: d.line([(x1 * s, y1 * s), (x2 * s, y2 * s)], fill=color, width=max(1, int(width * s))))

    def circle_pin(self, x: float, y: float, r: float = 4.5, fill: str = "#EFF6FF", stroke: str = C_WIRE_A) -> None:
        self._add_svg("bubbles", f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="2.1"/>')
        self._add_pil("bubbles", lambda d, s: d.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], fill=fill, outline=stroke, width=2 * s))

    def round_loop(self, x: float, y: float, w: float, h: float, color: str, rx: int = 15) -> None:
        self._add_svg(
            "bubbles",
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
            f'fill="{color}" fill-opacity="0.12" stroke="{color}" stroke-width="2.6"/>',
        )
        self._add_pil("bubbles", lambda d, s: d.rounded_rectangle([x * s, y * s, (x + w) * s, (y + h) * s], radius=rx * s, outline=color, width=3 * s))

    def wave_path(self, pts: List[Tuple[float, float]], color: str = C_WIRE_A, width: float = 2.6) -> None:
        p_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        self._add_svg("wires", f'<polyline points="{p_str}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')
        self._add_pil("wires", lambda d, s: d.line([(px * s, py * s) for px, py in pts], fill=color, width=max(2, int(width * s))))

    def to_svg(self) -> str:
        hdr = (
            f'<svg viewBox="0 0 {self.w} {self.h}" width="100%" style="max-width:{self.w}px;height:auto;display:block;margin:0 auto;" '
            'xmlns="http://www.w3.org/2000/svg" role="img">'
            '<defs>'
            '<linearGradient id="gateGrad" x1="0%" y1="0%" x2="100%" y2="100%">'
            '<stop offset="0%" stop-color="#FFFFFF"/>'
            '<stop offset="45%" stop-color="#E0F2FE"/>'
            '<stop offset="100%" stop-color="#7DD3FC"/>'
            '</linearGradient>'
            '<linearGradient id="boxGrad" x1="0%" y1="0%" x2="0%" y2="100%">'
            '<stop offset="0%" stop-color="#FFFFFF"/>'
            '<stop offset="100%" stop-color="#DBEAFE"/>'
            '</linearGradient>'
            '</defs>'
            f'<rect x="1" y="1" width="{self.w - 2}" height="{self.h - 2}" rx="12" fill="{C_BG}" stroke="{C_BORDER}" stroke-width="1.6"/>'
        )
        title_svg = ""
        if self.title:
            title_svg = (
                f'<text x="16" y="22" font-family="Segoe UI, DejaVu Sans, sans-serif" '
                f'font-size="12.5" font-weight="800" fill="{C_DEPTH}">{html.escape(self.title)}</text>'
            )
        ordered = []
        for layer in ("under", "wires", "shapes", "bubbles", "labels"):
            ordered.extend(self._svg_layers[layer])
        return hdr + title_svg + "".join(ordered) + "</svg>"

    def to_png_bytes(self) -> bytes:
        s = 2
        im = Image.new("RGB", (self.w * s, self.h * s), C_BG)
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle([s, s, (self.w - 2) * s, (self.h - 2) * s], radius=12 * s, fill=C_BG, outline=C_BORDER, width=2 * s)
        if self.title:
            draw.text((16 * s, 16 * s), self.title, font=_load_pil_font(12 * s, True), fill=C_DEPTH, anchor="lm")
        for layer in ("under", "wires", "shapes", "bubbles", "labels"):
            for fn in self._pil_layers[layer]:
                fn(draw, s)
        final_im = im.resize((int(self.w * 1.4), int(self.h * 1.4)), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        final_im.save(buf, format="PNG", optimize=True)
        return buf.getvalue()


def _build_scene(diagram_id: str) -> Optional[_SceneCanvas]:
    did = diagram_id.strip().lower()

    if did == "nand_gate":
        c = _SceneCanvas(640, 210, "3D Logic Symbol & Truth Table — 2-Input NAND Gate")
        top_in, bot_in, out_p = c.gate3d("NAND", 125, 62, w=120, h=92)
        c.circle_pin(48, top_in[1])
        c.label(28, top_in[1], "A", size=14, color=C_WIRE_A)
        c.circle_pin(48, bot_in[1])
        c.label(28, bot_in[1], "B", size=14, color=C_WIRE_A)
        c.wire([(48, top_in[1]), top_in], color=C_WIRE_A, width=2.8)
        c.wire([(48, bot_in[1]), bot_in], color=C_WIRE_B, width=2.8)
        c.wire([out_p, (315, out_p[1])], color=C_WIRE_Y, width=2.8, dot_end=True)
        c.label(325, out_p[1], "Y = (A · B)'", size=13, anchor="left", color=C_DEPTH)

        c.box3d(445, 42, 172, 138, fill="#FFFFFF", rx=8, layer="under")
        c.label(531, 58, "Truth Table", size=11.5, color=C_DEPTH)
        c.line(450, 70, 612, 70, color=C_BORDER)
        c.label(531, 82, "A   B   |   Y", size=11, color=C_STROKE)
        for idx, row_t in enumerate(("0   0   |   1", "0   1   |   1", "1   0   |   1", "1   1   |   0")):
            c.label(531, 102 + idx * 19, row_t, size=11, bold=False, color=C_TEXT)
        return c

    if did == "nor_gate":
        c = _SceneCanvas(640, 210, "3D Logic Symbol & Truth Table — 2-Input NOR Gate")
        top_in, bot_in, out_p = c.gate3d("NOR", 125, 62, w=124, h=92)
        c.circle_pin(48, top_in[1])
        c.label(28, top_in[1], "A", size=14, color=C_WIRE_A)
        c.circle_pin(48, bot_in[1])
        c.label(28, bot_in[1], "B", size=14, color=C_WIRE_A)
        c.wire([(48, top_in[1]), top_in], color=C_WIRE_A, width=2.8)
        c.wire([(48, bot_in[1]), bot_in], color=C_WIRE_B, width=2.8)
        c.wire([out_p, (315, out_p[1])], color=C_WIRE_Y, width=2.8, dot_end=True)
        c.label(325, out_p[1], "Y = (A + B)'", size=13, anchor="left", color=C_DEPTH)

        c.box3d(445, 42, 172, 138, fill="#FFFFFF", rx=8, layer="under")
        c.label(531, 58, "Truth Table", size=11.5, color=C_DEPTH)
        c.line(450, 70, 612, 70, color=C_BORDER)
        c.label(531, 82, "A   B   |   Y", size=11, color=C_STROKE)
        for idx, row_t in enumerate(("0   0   |   1", "0   1   |   0", "1   0   |   0", "1   1   |   0")):
            c.label(531, 102 + idx * 19, row_t, size=11, bold=False, color=C_TEXT)
        return c

    if did == "circuit_ab_plus_c":
        c = _SceneCanvas(660, 225, "3D Logic Circuit Diagram: Y = A · B + C")
        and_top, and_bot, and_out = c.gate3d("AND", 145, 50, w=104, h=72)
        or_top, or_bot, or_out = c.gate3d("OR", 375, 86, w=108, h=76)

        c.circle_pin(46, and_top[1])
        c.label(26, and_top[1], "A", size=14, color=C_WIRE_A)
        c.circle_pin(46, and_bot[1])
        c.label(26, and_bot[1], "B", size=14, color=C_WIRE_A)
        c.circle_pin(46, 172)
        c.label(26, 172, "C", size=14, color=C_WIRE_B)

        c.wire([(46, and_top[1]), and_top], color=C_WIRE_A, width=2.7)
        c.wire([(46, and_bot[1]), and_bot], color=C_WIRE_A, width=2.7)
        mid_x = 315
        c.wire([and_out, (mid_x, and_out[1]), (mid_x, or_top[1]), or_top], color=C_DEPTH, width=2.7)
        c.label(292, and_out[1] - 12, "A · B", size=11.5, color=C_DEPTH)
        c.wire([(46, 172), (335, 172), (335, or_bot[1]), or_bot], color=C_WIRE_B, width=2.7)
        c.wire([or_out, (545, or_out[1])], color=C_WIRE_Y, width=3.0, dot_end=True)
        c.label(555, or_out[1], "Y = A·B + C", size=13, anchor="left", color=C_DEPTH)
        return c

    if did == "circuit_apb_plus_c":
        c = _SceneCanvas(680, 235, "3D Logic Circuit Diagram: Y = A' · B + C")
        not_in, _, not_out = c.gate3d("NOT", 104, 46, w=72, h=48)
        and_top, and_bot, and_out = c.gate3d("AND", 248, 56, w=96, h=70)
        or_top, or_bot, or_out = c.gate3d("OR", 435, 96, w=104, h=74)

        c.circle_pin(42, not_in[1])
        c.label(22, not_in[1], "A", size=14, color=C_WIRE_A)
        c.circle_pin(42, and_bot[1])
        c.label(22, and_bot[1], "B", size=14, color=C_WIRE_A)
        c.circle_pin(42, 180)
        c.label(22, 180, "C", size=14, color=C_WIRE_B)

        c.wire([(42, not_in[1]), not_in], color=C_WIRE_A, width=2.6)
        c.wire([not_out, (214, not_out[1]), (214, and_top[1]), and_top], color=C_WIRE_A, width=2.6)
        c.label(208, not_out[1] - 12, "A'", size=11.5, color=C_DEPTH)
        c.wire([(42, and_bot[1]), and_bot], color=C_WIRE_A, width=2.6)
        c.wire([and_out, (390, and_out[1]), (390, or_top[1]), or_top], color=C_DEPTH, width=2.6)
        c.label(384, and_out[1] - 12, "A'·B", size=11, color=C_DEPTH)
        c.wire([(42, 180), (402, 180), (402, or_bot[1]), or_bot], color=C_WIRE_B, width=2.6)
        c.wire([or_out, (580, or_out[1])], color=C_WIRE_Y, width=2.9, dot_end=True)
        c.label(588, or_out[1], "Y = A'·B + C", size=12, anchor="left", color=C_DEPTH)
        return c

    if did in ("seven_gates", "five_gates"):
        gates = (
            [("AND", "Y = A·B"), ("OR", "Y = A+B"), ("NOT", "Y = A'"), ("NAND", "Y = (A·B)'"), ("NOR", "Y = (A+B)'")]
            if did == "five_gates"
            else [("AND", "Y = A·B"), ("OR", "Y = A+B"), ("NOT", "Y = A'"), ("NAND", "Y = (A·B)'"), ("NOR", "Y = (A+B)'"), ("XOR", "Y = A⊕B"), ("XNOR", "Y = (A⊕B)'")]
        )
        rows = 2 if len(gates) <= 6 else 3
        c = _SceneCanvas(690, 62 + rows * 102, f"3D Standard IEEE Logic Gates ({len(gates)} Gates)")
        cols = 3
        for idx, (gname, expr) in enumerate(gates):
            r = idx // cols
            col = idx % cols
            gx = 35 + col * 225
            gy = 52 + r * 102
            c.box3d(gx - 12, gy - 12, 204, 86, fill="#FFFFFF", rx=10, layer="under")
            tin, bin_, out_p = c.gate3d(gname, gx + 42, gy + 4, w=78, h=46)
            if gname == "NOT":
                c.wire([(gx + 14, tin[1]), tin], color=C_WIRE_A, width=2.1, dot_start=True)
                c.label(gx + 4, tin[1], "A", size=10, color=C_WIRE_A)
            else:
                c.wire([(gx + 14, tin[1]), tin], color=C_WIRE_A, width=2.1, dot_start=True)
                c.wire([(gx + 14, bin_[1]), bin_], color=C_WIRE_A, width=2.1, dot_start=True)
                c.label(gx + 4, tin[1], "A", size=10, color=C_WIRE_A)
                c.label(gx + 4, bin_[1], "B", size=10, color=C_WIRE_A)
            c.wire([out_p, (gx + 146, out_p[1])], color=C_WIRE_Y, width=2.1, dot_end=True)
            c.label(gx + 162, out_p[1], "Y", size=10, color=C_DEPTH)
            c.label(gx + 90, gy + 61, expr, size=10.5, color=C_DEPTH)
        return c

    if did == "demorgan":
        c = _SceneCanvas(680, 265, "De Morgan's Theorems — 3D Gate Equivalence Circuits")
        c.label(340, 44, "Theorem 1:  (A + B)' = A' · B'", size=12, color=C_DEPTH)
        t1, b1, o1 = c.gate3d("NOR", 110, 64, w=98, h=54)
        c.wire([(60, t1[1]), t1], dot_start=True)
        c.wire([(60, b1[1]), b1], dot_start=True)
        c.wire([o1, (245, o1[1])], color=C_WIRE_Y, dot_end=True)
        c.label(46, t1[1], "A", size=11)
        c.label(46, b1[1], "B", size=11)
        c.label(330, 91, "===", size=16, color=C_DEPTH)
        t2, b2, o2 = c.gate3d("AND", 435, 64, w=96, h=54, bubble_input_top=True, bubble_input_bot=True)
        c.wire([(385, t2[1]), t2], dot_start=True)
        c.wire([(385, b2[1]), b2], dot_start=True)
        c.wire([o2, (585, o2[1])], color=C_WIRE_Y, dot_end=True)
        c.label(372, t2[1], "A", size=11)
        c.label(372, b2[1], "B", size=11)

        c.label(340, 148, "Theorem 2:  (A · B)' = A' + B'", size=12, color=C_DEPTH)
        t3, b3, o3 = c.gate3d("NAND", 110, 168, w=98, h=54)
        c.wire([(60, t3[1]), t3], dot_start=True)
        c.wire([(60, b3[1]), b3], dot_start=True)
        c.wire([o3, (245, o3[1])], color=C_WIRE_Y, dot_end=True)
        c.label(46, t3[1], "A", size=11)
        c.label(46, b3[1], "B", size=11)
        c.label(330, 195, "===", size=16, color=C_DEPTH)
        t4, b4, o4 = c.gate3d("OR", 435, 168, w=98, h=54, bubble_input_top=True, bubble_input_bot=True)
        c.wire([(385, t4[1]), t4], dot_start=True)
        c.wire([(385, b4[1]), b4], dot_start=True)
        c.wire([o4, (585, o4[1])], color=C_WIRE_Y, dot_end=True)
        c.label(372, t4[1], "A", size=11)
        c.label(372, b4[1], "B", size=11)
        return c

    if did == "kmap_1367":
        c = _SceneCanvas(650, 252, "3-Variable K-Map Simplification: F(A, B, C) = \u03a3(1, 3, 6, 7)")
        gx, gy, cw, ch = 120, 88, 82, 56
        c.label(gx - 35, gy - 14, "A \\ BC", size=12, color=C_DEPTH)
        for col_i, hdr in enumerate(("00", "01", "11", "10")):
            c.label(gx + col_i * cw + cw / 2, gy - 16, hdr, size=12.5, color=C_STROKE)
        grid_vals = [["0", "1", "1", "0"], ["0", "0", "1", "1"]]
        min_idx = [["m0", "m1", "m3", "m2"], ["m4", "m5", "m7", "m6"]]
        for r in range(2):
            c.label(gx - 28, gy + r * ch + ch / 2, f"A={r}", size=12, color=C_STROKE)
            for col_i in range(4):
                bx = gx + col_i * cw
                by = gy + r * ch
                fill_c = "#E0F2FE" if grid_vals[r][col_i] == "1" else "#FFFFFF"
                c.box3d(bx, by, cw - 6, ch - 6, fill=fill_c, rx=6, title=grid_vals[r][col_i], subtitle=min_idx[r][col_i], title_size=14, sub_size=9, layer="under")
        c.round_loop(gx + cw - 4, gy - 4, cw * 2 + 2, ch + 2, C_LOOP1, rx=14)
        c.label(gx + cw * 2, gy - 36, "Pair (m1, m3) = A'·C", size=11, color=C_LOOP1)
        c.round_loop(gx + cw * 2 - 4, gy + ch - 4, cw * 2 + 2, ch + 2, C_LOOP2, rx=14)
        c.label(540, 162, "Pair (m6, m7) = A·B", size=11, color=C_LOOP2)
        c.label(540, 194, "F = A'·C + A·B", size=13, color=C_DEPTH)
        return c

    if did == "truth_table_abc_apb":
        c = _SceneCanvas(705, 240, "3D Logic Circuit Diagram: Y = A · B · C + A' · B")
        t1, b1, o1 = c.gate3d("AND", 210, 44, w=96, h=58)
        n_in, _, n_out = c.gate3d("NOT", 104, 134, w=68, h=44)
        t2, b2, o2 = c.gate3d("AND", 210, 140, w=96, h=58)
        to, bo, oo = c.gate3d("OR", 418, 92, w=104, h=68)

        # Mid pin on 3-input AND gate
        mid_pin_1 = (210, 44 + 29)
        c.circle_pin(44, t1[1])
        c.label(24, t1[1], "A", size=13, color=C_WIRE_A)
        c.circle_pin(44, mid_pin_1[1])
        c.label(24, mid_pin_1[1], "B", size=13, color=C_WIRE_A)
        c.circle_pin(44, b1[1])
        c.label(24, b1[1], "C", size=13, color=C_WIRE_B)

        c.wire([(44, t1[1]), t1], color=C_WIRE_A)
        c.wire([(78, t1[1]), (78, n_in[1]), n_in], dot_start=True, color=C_WIRE_B)
        c.wire([(44, mid_pin_1[1]), mid_pin_1], color=C_WIRE_A)
        c.wire([(188, mid_pin_1[1]), (188, b2[1]), b2], dot_start=True, color=C_WIRE_A)
        c.wire([(44, b1[1]), b1], color=C_WIRE_B)
        c.wire([n_out, (192, n_out[1]), (192, t2[1]), t2], color=C_WIRE_B)
        c.wire([o1, (370, o1[1]), (370, to[1]), to], color=C_DEPTH)
        c.wire([o2, (370, o2[1]), (370, bo[1]), bo], color=C_DEPTH)
        c.wire([oo, (560, oo[1])], color=C_WIRE_Y, dot_end=True)
        c.label(568, oo[1], "Y = A·B·C + A'·B", size=11.5, anchor="left", color=C_DEPTH)
        return c

    if did in ("signal_waves", "adc_dac"):
        c = _SceneCanvas(660, 225, "Analog vs Digital Signals & ADC/DAC Conversion")
        c.box3d(24, 42, 290, 82, fill="#FFFFFF", rx=8, layer="under")
        c.label(169, 58, "Continuous Analog Wave", size=11.5, color=C_WIRE_A)
        sine = [(42 + x * 4, 96 + math.sin(x * 0.45) * 18) for x in range(62)]
        c.wave_path(sine, color=C_WIRE_A, width=2.4)

        c.box3d(342, 42, 290, 82, fill="#FFFFFF", rx=8, layer="under")
        c.label(487, 58, "Discrete Digital Signal (0 / 1)", size=11.5, color=C_DEPTH)
        sq = [(360, 110), (402, 110), (402, 78), (446, 78), (446, 110), (490, 110), (490, 78), (534, 78), (534, 110), (610, 110)]
        c.wave_path(sq, color=C_DEPTH, width=2.6)

        c.box3d(42, 148, 128, 52, title="Analog Sensor", subtitle="Mic / Temp")
        c.box3d(206, 148, 112, 52, title="ADC", subtitle="Sample -> Bits")
        c.box3d(354, 148, 112, 52, title="Digital CPU", subtitle="Process 0/1")
        c.box3d(502, 148, 118, 52, title="DAC / Out", subtitle="Speaker / UI")
        c.wire([(174, 174), (204, 174)], arrow=True, color=C_DEPTH)
        c.wire([(322, 174), (352, 174)], arrow=True, color=C_DEPTH)
        c.wire([(470, 174), (500, 174)], arrow=True, color=C_DEPTH)
        return c

    if did == "sdlc":
        c = _SceneCanvas(680, 220, "3D Software Development Life Cycle (SDLC)")
        steps_top = [("1. Planning", "Feasibility"), ("2. Analysis", "SRS Doc"), ("3. Design", "SDD / ERD"), ("4. Coding", "Source Code")]
        for i, (t, sub) in enumerate(steps_top):
            bx = 28 + i * 162
            c.box3d(bx, 48, 134, 56, title=t, subtitle=sub, title_size=11.5, sub_size=9.5)
            if i < 3:
                c.wire([(bx + 138, 76), (bx + 160, 76)], arrow=True, color=C_DEPTH)
        steps_bot = [("7. Maintenance", "Patches"), ("6. Deployment", "Live Launch"), ("5. Testing", "QA / UAT")]
        for i, (t, sub) in enumerate(steps_bot):
            bx = 110 + i * 185
            c.box3d(bx, 136, 150, 56, title=t, subtitle=sub, title_size=11.5, sub_size=9.5)
        c.wire([(580, 108), (580, 164), (558, 164)], arrow=True, color=C_DEPTH)
        c.wire([(480, 164), (448, 164)], arrow=True, color=C_DEPTH)
        c.wire([(295, 164), (263, 164)], arrow=True, color=C_DEPTH)
        c.wire([(110, 164), (62, 164), (62, 108)], arrow=True, color=C_WIRE_A)
        return c

    if did == "osi_tcpip":
        c = _SceneCanvas(680, 315, "3D Comparison: OSI 7-Layer Model vs TCP/IP 4-Layer Model")
        c.label(160, 44, "OSI Reference Model (7 Layers)", size=11.5, color=C_DEPTH)
        c.label(515, 44, "TCP/IP Suite (4 Layers)", size=11.5, color=C_DEPTH)
        osi = ["7. Application (HTTP/DNS)", "6. Presentation (TLS/JPEG)", "5. Session (RPC/Dialog)", "4. Transport (TCP/UDP)", "3. Network (IP/Router)", "2. Data Link (MAC/Switch)", "1. Physical (Cable/Bits)"]
        for i, lbl in enumerate(osi):
            c.box3d(38, 60 + i * 34, 245, 28, title=lbl, title_size=10)
        tcp = [
            (60, 96, "4. Application Layer", "HTTP, DNS, SMTP"),
            (162, 28, "3. Transport Layer", ""),
            (196, 28, "2. Internet Layer (IP)", ""),
            (230, 62, "1. Network Access", "Ethernet, Wi-Fi"),
        ]
        for yy, hh, t, sub in tcp:
            c.box3d(385, yy, 250, hh, title=t, subtitle=sub, title_size=10.5, sub_size=9.5)
        c.wire([(288, 108), (382, 108)], arrow=True, color=C_WIRE_A)
        c.wire([(288, 176), (382, 176)], arrow=True, color=C_WIRE_A)
        c.wire([(288, 210), (382, 210)], arrow=True, color=C_WIRE_A)
        c.wire([(288, 260), (382, 260)], arrow=True, color=C_WIRE_A)
        return c

    if did in ("er_11_1m_mn", "er_model"):
        c = _SceneCanvas(680, 270, "3D Entity-Relationship (ER) Diagrams & Cardinalities")
        c.box3d(34, 48, 128, 44, title="Student", title_size=11)
        c.diamond3d(226, 46, 128, 48, label="1 : 1  Has", size=10.5)
        c.box3d(420, 48, 148, 44, title="ID Card", title_size=11)
        c.wire([(166, 70), (226, 70)])
        c.wire([(354, 70), (420, 70)])
        c.oval3d(618, 70, 44, 18, label="CardNo", size=9.5)
        c.line(568, 70, 574, 70, color=C_STROKE)

        c.box3d(34, 118, 128, 44, title="Department", title_size=11)
        c.diamond3d(226, 116, 128, 48, label="1 : M  Enrolls", size=10.5)
        c.box3d(420, 118, 148, 44, title="Students", title_size=11)
        c.wire([(166, 140), (226, 140)])
        c.wire([(354, 140), (420, 140)])

        c.box3d(34, 192, 116, 44, title="Student (M)", title_size=10.5)
        c.box3d(220, 190, 194, 48, title="Enrollment Junction", subtitle="FK: StuID, CourseID", title_size=10.5, sub_size=9)
        c.box3d(478, 192, 120, 44, title="Course (N)", title_size=10.5)
        c.wire([(154, 214), (218, 214)], arrow=True)
        c.wire([(476, 214), (418, 214)], arrow=True)
        return c

    if did == "iot_irrigation":
        c = _SceneCanvas(680, 195, "3D IoT Smart Irrigation System Architecture")
        c.box3d(26, 66, 134, 62, title="Soil Sensors", subtitle="Moisture < 30%", title_size=11, sub_size=9.5)
        c.box3d(194, 66, 136, 62, title="Controller", subtitle="MCU + GSM/Wi-Fi", title_size=11, sub_size=9.5)
        c.box3d(364, 66, 136, 62, title="Cloud Logic", subtitle="Threshold Check", title_size=11, sub_size=9.5)
        c.box3d(532, 40, 124, 52, title="Water Valve", subtitle="Actuator: ON", title_size=10.5, sub_size=9)
        c.box3d(532, 108, 124, 52, title="Farmer App", subtitle="Live Alert UI", title_size=10.5, sub_size=9)
        c.wire([(164, 97), (192, 97)], arrow=True, color=C_DEPTH)
        c.wire([(334, 97), (362, 97)], arrow=True, color=C_DEPTH)
        c.wire([(504, 86), (530, 66)], arrow=True, color=C_WIRE_A)
        c.wire([(504, 108), (530, 134)], arrow=True, color=C_WIRE_A)
        return c

    if did == "searching_trace":
        c = _SceneCanvas(660, 195, "3D Search Comparison: Linear Search O(n) vs Binary Search O(log n)")
        c.label(330, 46, "Sorted Array: Finding KEY = 27", size=11.5, color=C_DEPTH)
        vals = ["5", "12", "19", "27", "42", "60"]
        for idx, v in enumerate(vals):
            bx = 95 + idx * 82
            fill_c = "#BAE6FD" if v == "27" else ("#EFF6FF" if idx >= 3 else "#FFFFFF")
            c.box3d(bx, 66, 68, 44, fill=fill_c, title=v, subtitle=f"idx {idx}", title_size=12.5, sub_size=9)
        c.label(330, 134, "Pass 1: BEG=0, END=5, MID=2 (19 < 27 -> Search Right Half)", size=10.5, color=C_WIRE_B)
        c.label(330, 156, "Pass 2: BEG=3, END=5, MID=4 (42 > 27)  ->  Pass 3: MID=3 FOUND 27!", size=10.5, color=C_DEPTH)
        return c

    if did in ("control_flow", "try_except", "atm_flow", "calc_flow"):
        if did == "try_except":
            c = _SceneCanvas(640, 215, "3D Python Exception Handling Flow (try / except / else / finally)")
            c.box3d(38, 48, 128, 48, title="try block", subtitle="Risky code")
            c.diamond3d(220, 42, 124, 60, label="Error?", size=11)
            c.box3d(412, 48, 148, 48, title="else block", subtitle="Runs if No Error")
            c.box3d(220, 136, 124, 48, title="except block", subtitle="Handle fault")
            c.box3d(412, 136, 148, 48, title="finally block", subtitle="Always Executes")
            c.wire([(170, 72), (218, 72)], arrow=True)
            c.wire([(346, 72), (410, 72)], arrow=True, color=C_LOOP2)
            c.label(378, 59, "No", size=10, color=C_LOOP2)
            c.wire([(282, 106), (282, 134)], arrow=True, color=C_DEPTH)
            c.label(300, 118, "Yes", size=10, color=C_DEPTH)
            c.wire([(486, 100), (486, 134)], arrow=True)
            c.wire([(348, 160), (410, 160)], arrow=True)
            return c
        if did == "calc_flow":
            c = _SceneCanvas(660, 210, "3D Python Calculator Decision & Division Guard Flow")
            c.box3d(20, 48, 130, 50, title="1. Input a, b, op", subtitle="(+, -, *, /)")
            c.diamond3d(195, 42, 124, 62, label="Valid op?", size=10.5)
            c.diamond3d(360, 42, 124, 62, label="'/' & b==0?", size=10)
            c.box3d(520, 48, 120, 50, title="Compute Result", subtitle="Print Answer")
            c.box3d(360, 136, 144, 46, fill="#EFF6FF", title="ZeroDivide Guard", subtitle="Print safe error")
            c.wire([(154, 73), (193, 73)], arrow=True)
            c.wire([(321, 73), (358, 73)], arrow=True)
            c.wire([(486, 73), (518, 73)], arrow=True, color=C_LOOP2)
            c.label(502, 58, "No", size=9.5, color=C_LOOP2)
            c.wire([(422, 108), (422, 134)], arrow=True, color=C_DEPTH)
            c.label(440, 120, "Yes", size=9.5, color=C_DEPTH)
            return c
        if did == "atm_flow":
            c = _SceneCanvas(660, 210, "3D ATM Simulation State & PIN Verification Flow")
            c.box3d(20, 52, 128, 52, title="1. Enter PIN", subtitle="Max 3 attempts")
            c.diamond3d(194, 46, 118, 64, label="PIN OK?", size=10.5)
            c.box3d(356, 38, 280, 52, title="ATM While Loop Menu", subtitle="1.Balance | 2.Deposit | 3.Withdraw | 4.Exit")
            c.box3d(194, 142, 134, 46, fill="#EFF6FF", title="Card Locked", subtitle="3 wrong PINs")
            c.wire([(152, 78), (192, 78)], arrow=True)
            c.wire([(314, 72), (354, 64)], arrow=True, color=C_LOOP2)
            c.label(334, 54, "Yes", size=9.5, color=C_LOOP2)
            c.wire([(253, 112), (253, 140)], arrow=True, color=C_DEPTH)
            c.label(270, 126, "No", size=9.5, color=C_DEPTH)
            return c
        c = _SceneCanvas(660, 200, "3D Python Control Flow (Sequence, Selection & Loop)")
        c.box3d(24, 52, 134, 52, title="1. Sequence", subtitle="Step-by-step")
        c.diamond3d(206, 46, 126, 64, label="2. if / else?", size=10.5)
        c.box3d(376, 36, 116, 42, title="True Branch", subtitle="Executes A")
        c.box3d(376, 94, 116, 42, title="False Branch", subtitle="Executes B")
        c.box3d(522, 54, 116, 52, title="3. while / for", subtitle="Repeats Block")
        c.wire([(162, 78), (204, 78)], arrow=True)
        c.wire([(334, 70), (374, 57)], arrow=True)
        c.wire([(334, 86), (374, 115)], arrow=True)
        return c

    if did == "bitwise":
        c = _SceneCanvas(640, 210, "3D Bitwise Binary Register View (a = 10, b = 4)")
        c.box3d(42, 46, 556, 142, fill="#FFFFFF", rx=10, layer="under")
        rows_b = [
            ("a = 10 (binary)", "0  0  0  0    1  0  1  0", C_WIRE_A),
            ("b =  4 (binary)", "0  0  0  0    0  1  0  0", C_WIRE_B),
            ("a & b  (AND = 0)", "0  0  0  0    0  0  0  0", C_DEPTH),
            ("a | b  (OR = 14)", "0  0  0  0    1  1  1  0", C_DEPTH),
            ("a ^ b  (XOR=14)", "0  0  0  0    1  1  1  0", C_DEPTH),
        ]
        for idx, (lbl, bits, col) in enumerate(rows_b):
            yy = 66 + idx * 24
            c.label(66, yy, lbl, size=11, anchor="left", color=C_TEXT)
            c.label(340, yy, bits, size=12, anchor="left", color=col)
            if idx == 1:
                c.line(58, yy + 12, 578, yy + 12, color=C_BORDER, width=1.6)
        return c

    if did == "selection_sort":
        c = _SceneCanvas(660, 210, "3D Trace: Selection Sort Pass-by-Pass Minimum Swapping")
        rows_s = [
            ("Initial", ["29", "10", "14", "37", "13"], 0),
            ("Pass 1 ", ["10", "29", "14", "37", "13"], 1),
            ("Pass 2 ", ["10", "13", "14", "37", "29"], 2),
            ("Sorted ", ["10", "13", "14", "29", "37"], 5),
        ]
        for r_i, (lbl, vals, sorted_cnt) in enumerate(rows_s):
            yy = 44 + r_i * 40
            c.label(54, yy + 14, lbl, size=11, color=C_DEPTH)
            for c_i, v in enumerate(vals):
                fill_c = "#BAE6FD" if c_i < sorted_cnt else "#FFFFFF"
                c.box3d(118 + c_i * 86, yy, 68, 28, fill=fill_c, title=v, title_size=11)
        return c

    if did == "bubble_sort":
        c = _SceneCanvas(660, 200, "3D Bubble Sort: Swapping Adjacent Elements")
        pairs = [("45 > 12 (Swap)", ["12", "45", "88", "3", "27"]), ("88 > 3  (Swap)", ["12", "45", "3", "88", "27"]), ("Pass 1 End", ["12", "45", "3", "27", "88"])]
        for r_i, (lbl, vals) in enumerate(pairs):
            yy = 48 + r_i * 46
            for c_i, v in enumerate(vals):
                fill_c = "#BAE6FD" if (r_i == 2 and c_i == 4) else "#FFFFFF"
                c.box3d(42 + c_i * 78, yy, 62, 32, fill=fill_c, title=v, title_size=11)
            c.label(455, yy + 16, lbl, size=11, anchor="left", color=C_DEPTH)
        return c

    if did in ("ct_pillars", "abstraction"):
        c = _SceneCanvas(670, 195, "3D Four Pillars of Computational Thinking & Abstraction")
        boxes = [("1. Decomposition", "Break into parts"), ("2. Patterns", "Spot repeats"), ("3. Abstraction", "Filter details"), ("4. Algorithm", "Step-by-step plan")]
        for i, (t, s_t) in enumerate(boxes):
            bx = 24 + i * 162
            c.box3d(bx, 62, 138, 66, title=t, subtitle=s_t, title_size=10.5, sub_size=9.5)
            if i < 3:
                c.wire([(bx + 142, 95), (bx + 160, 95)], arrow=True, color=C_DEPTH)
        return c

    if did in ("er_one_many", "er_junction", "db_schema_fk", "dbms_arch", "db_objects", "db_processing"):
        c = _SceneCanvas(670, 195, "3D Relational Database Architecture & Objects Flow")
        c.box3d(28, 62, 136, 62, title="Tables / Forms", subtitle="Input & PK/FK")
        c.box3d(244, 62, 160, 62, title="DBMS / Queries", subtitle="Filter, Join, Avg")
        c.box3d(484, 62, 152, 62, title="Reports / UI", subtitle="Verified Result")
        c.wire([(168, 93), (242, 93)], arrow=True, color=C_DEPTH)
        c.wire([(408, 93), (482, 93)], arrow=True, color=C_DEPTH)
        return c

    if did in ("analytics_pipeline", "search_funnel", "research_cycle", "collection_strategies", "comms_tools", "survey_stats", "operators_eval"):
        labels_map = {
            "analytics_pipeline": [("1. Collect", "Marks/Attend"), ("2. Clean", "Remove dups"), ("3. Analyze", "Pass % / Avg"), ("4. Visualize", "Charts / Action")],
            "search_funnel": [("Web Pages", "Billions"), ("site: / filetype:", "Domain & PDF"), ("Exact Phrase", "Verified Hit")],
            "research_cycle": [("1. Question", "Define goal"), ("2. Consent", "Ethical plan"), ("3. Collect", "Survey/Test"), ("4. Analyze", "Charts & Cite")],
            "collection_strategies": [("Surveys", "Large counts"), ("Interviews", "Deep 'Why'"), ("Observations", "Live behavior"), ("Simulations", "Safe tests")],
            "comms_tools": [("Spreadsheet", "Calc & Charts"), ("Slides", "Live talk"), ("Infographic", "Quick visual"), ("PDF Report", "Formal proof")],
            "survey_stats": [("Raw Tags", "'pos','neg'"), ("Normalize", ".strip().lower()"), ("Count %", "Category Ratio")],
            "operators_eval": [("x = 10", "Initial Memory"), ("x += 5", "Arithmetic ALU"), ("x = 15", "Updated State")],
        }[did]
        c = _SceneCanvas(670, 185, f"3D Flow Diagram — {did.replace('_', ' ').title()}")
        step_w = 138 if len(labels_map) == 4 else 168
        gap = 160 if len(labels_map) == 4 else 206
        start_x = 26 if len(labels_map) == 4 else 48
        for i, (t, sub) in enumerate(labels_map):
            bx = start_x + i * gap
            c.box3d(bx, 60, step_w, 62, title=t, subtitle=sub, title_size=11, sub_size=9.5)
            if i < len(labels_map) - 1:
                c.wire([(bx + step_w + 4, 91), (bx + gap - 2, 91)], arrow=True, color=C_DEPTH)
        return c

    c = _SceneCanvas(640, 175, f"3D Concept Diagram — {did.replace('_', ' ').title()}")
    c.box3d(38, 60, 146, 62, title="Input Stage", subtitle="Raw Data / Signals")
    c.box3d(244, 60, 152, 62, title="Core Process", subtitle="Rules & Logic")
    c.box3d(456, 60, 146, 62, title="Output Stage", subtitle="Result / Action")
    c.wire([(188, 91), (242, 91)], arrow=True, color=C_DEPTH)
    c.wire([(400, 91), (454, 91)], arrow=True, color=C_DEPTH)
    return c


def render_diagram_svg(diagram_spec: str) -> str:
    """Return a 3D inline SVG string for browser rendering."""
    key = diagram_spec.strip().lower()
    if key in _SVG_CACHE:
        return _SVG_CACHE[key]
    scene = _build_scene(key)
    svg = scene.to_svg() if scene else ""
    _SVG_CACHE[key] = svg
    return svg


def render_diagram_png(diagram_spec: str) -> bytes:
    """Return crisp supersampled 3D PNG bytes for Word (.docx) and PDF (.pdf)."""
    key = diagram_spec.strip().lower()
    if key in _PNG_CACHE:
        return _PNG_CACHE[key]
    scene = _build_scene(key)
    png = scene.to_png_bytes() if scene else b""
    _PNG_CACHE[key] = png
    return png
