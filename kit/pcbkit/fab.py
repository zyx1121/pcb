"""Fabrication outputs for JLCPCB: Gerbers and drill files in one zip, the assembly BOM and the CPL.

Everything is measured from the board's aux origin (set it to the bottom-left corner of the outline).

CPL, two differences from KiCad's position file:
- Rotation: JLCPCB's 3D model of a part has its own zero, which can differ between parts in the same
  package. So there is no built-in table: [fab] rotate lists patterns and degrees counter-clockwise, each one
  checked in the placement preview on cart.jlcpcb.com. A pattern matches the footprint name or the part's
  LCSC number ("^C7484$"). Order: an entry for the LCSC number, then the angle from the part's EasyEDA
  footprint to the KiCad one (easyeda.py, what the preview uses), then a footprint-name entry, then 0.
  The jlc gate fails where an LCSC entry disagrees with the EasyEDA angle (waive it with the reason).
- Bottom side: KiCad gives a flipped part's angle as seen from the bottom. JLCPCB reads every angle as seen
  from the top, so a bottom part goes out as 180 minus its KiCad angle, then the correction is added (the
  same rule as Fabrication Toolkit and kicad-jlcpcb-tools). The EasyEDA angle is read for top parts only;
  bottom parts with more than 2 pads are listed for the preview check. Some JLCPCB engineers have asked for
  the angle minus 180 instead (kicad-jlcpcb-tools issue 636, open): the two agree at 0 and 180 and differ by
  180 at 90 and 270, so check bottom parts at 90 or 270 in the preview and with the engineer.
- Position: JLCPCB centres each model on the point. KiCad anchors a through-hole footprint on pin 1, so
  through-hole parts get the centre of their body (the F.Fab outline).

BOM: built from the netlist, one line per value, footprint and LCSC number. References are listed one by one
(JLCPCB does not read "LED1-LED8"). Parts in [fab] hand, not fitted, excluded from the BOM or position files,
or board-only drop out. [fab] split turns one footprint into several placed parts (a fuse made of two clips).
"""
from __future__ import annotations

import csv
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from . import easyeda, kicad
from .config import Config

def jlc_rotation(rot: float, side: str, add: float = 0) -> float:
    """The CPL angle for a KiCad footprint angle: bottom parts are mirrored to the top view first, then the
    correction is added, in degrees counter-clockwise."""
    base = (180 - rot) if side == "Bottom" else rot
    return (base + add) % 360


def fields(comp) -> dict[str, str]:
    out = {f.get("name"): (f.text or "") for f in comp.iter("field")}
    for p in comp.iter("property"):
        out.setdefault(p.get("name"), p.get("value") or "")
    return out


def parts(netlist: Path) -> dict[str, dict]:
    """ref -> value, footprint, lcsc, mpn, dnp from the netlist."""
    out = {}
    for c in ET.parse(netlist).getroot().iter("comp"):
        f = fields(c)
        props = {p.get("name") for p in c.iter("property")}
        out[c.get("ref")] = {
            "value": c.findtext("value") or "",
            "footprint": (c.findtext("footprint") or "").split(":")[-1],
            "lcsc": (f.get("LCSC") or f.get("LCSC Part #") or f.get("JLCPCB") or "").strip(),
            "mpn": (f.get("MPN") or "").strip(),
            "skip": bool(props & {"dnp", "exclude_from_bom", "exclude_from_board"}),
        }
    return out


def local_pads(fp) -> dict[str, tuple[float, float]]:
    """Pad number -> centre in mm in the footprint's own frame (rotation undone, y down)."""
    p = kicad.pcbnew()
    o, a = fp.GetPosition(), math.radians(fp.GetOrientationDegrees())
    out = {}
    for q in fp.Pads():
        n = q.GetNumber()
        if n and n not in out:
            v = q.GetPosition() - o
            x, y = p.ToMM(v.x), p.ToMM(v.y)
            out[n] = (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))
    return out


# Two-pad parts that go in one way only; a 180 degree error passes every pad-based check
POLAR = re.compile(r"^(CP_|C_Elec|CP_Elec|D_|LED_|Diode_)")


def cpl_rows(cfg: Config, unmatched: set[str] | None = None, log: list[dict] | None = None,
             look: dict[str, set[str]] | None = None) -> list[list]:
    """CPL rows. Footprints with no [fab] rotate entry and no EasyEDA angle go into `unmatched`; `log` gets one
    entry per placed part: ref, side, the rotate entry's degrees (None without one) and EasyEDA's angle."""
    p = kicad.pcbnew()
    board = kicad.load(cfg.pcb)
    org = board.GetDesignSettings().GetAuxOrigin()
    table = [(re.compile(a), d) for a, d in cfg.rotate]
    net = parts(cfg.netlist) if cfg.netlist and cfg.netlist.exists() else {}
    lcsc = {r: d["lcsc"] for r, d in net.items()}
    cache = cfg.root / ".pcbkit" / "easyeda"
    rows = []
    for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
        ref = fp.GetReference()
        if ref in cfg.hand or fp.IsDNP() or fp.IsExcludedFromPosFiles() or fp.IsBoardOnly() or not fp.Pads() \
                or net.get(ref, {}).get("skip"):  # not fitted in the schematic: the BOM drops it, so must the CPL
            continue
        name = str(fp.GetFPID().GetLibItemName())
        rot = fp.GetOrientationDegrees()
        side = "Bottom" if fp.IsFlipped() else "Top"
        if ref in cfg.split:  # one row per piece, at the middle of that piece's pads
            for piece, pad in cfg.split[ref]:
                ps = [q.GetPosition() for q in fp.Pads() if q.GetNumber() == pad]
                rows.append([piece, sum(q.x for q in ps) / len(ps), sum(q.y for q in ps) / len(ps), side,
                             jlc_rotation(rot, side)])
                if log is not None:
                    log.append({"ref": piece, "side": side, "rule": None, "easyeda": None})
            continue
        code = lcsc.get(ref, "")
        by_code = next((d for pat, d in table if code and pat.search(code)), None)
        by_name = next((d for pat, d in table if pat.search(name)), None)
        easy = None
        if code and side == "Top" and len({q.GetNumber() for q in fp.Pads()}) > 2:
            try:
                ep = easyeda.pads(code, cache)
                easy = easyeda.offset(local_pads(fp), ep) if ep else None
            except OSError:
                easy = None
        if log is not None:
            log.append({"ref": ref, "side": side, "rule": by_code, "easyeda": easy, "lcsc": code})
        if look is not None:  # parts whose angle only JLCPCB's preview can confirm
            numbers = {q.GetNumber() for q in fp.Pads() if q.GetNumber()}
            if len(numbers) > 2 and easyeda.single_row(local_pads(fp)):
                look.setdefault("facing", set()).add(ref)
            elif len(numbers) == 2 and POLAR.search(name):
                look.setdefault("polarity", set()).add(ref)
            if side == "Bottom" and len(numbers) > 2 and by_code is None:
                look.setdefault("bottom", set()).add(ref)
        # an entry for the LCSC number overrides, then the EasyEDA angle, then a footprint pattern
        add = next((a for a in (by_code, easy, by_name) if a is not None), None)
        if add is None:
            add = 0
            if unmatched is not None and len({q.GetNumber() for q in fp.Pads()}) > 2:
                unmatched.add(name)  # two-pad parts look the same both ways round
        if fp.GetAttributes() & p.FP_THROUGH_HOLE:
            x, y = body_centre(p, fp)
        else:
            x, y = fp.GetPosition().x, fp.GetPosition().y
        rows.append([ref, x, y, side, jlc_rotation(rot, side, add)])
    return [[r, f"{p.ToMM(x - org.x):.4f}mm", f"{p.ToMM(org.y - y):.4f}mm", s, f"{a:.0f}"] for r, x, y, s, a in rows]


def check(cfg: Config) -> list[str]:
    """CPL problems that the placement preview would show: parts on a side JLCPCB is not assembling, and
    LCSC rotate entries that disagree with the part's EasyEDA footprint."""
    log: list[dict] = []
    cpl_rows(cfg, log=log)
    bad = []
    off = sorted(e["ref"] for e in log if e["side"] not in cfg.sides)
    if off:
        bad.append(f"on a side not assembled ([fab] sides = {cfg.sides}): {', '.join(off)}; "
                   "add the side, or list the parts in [fab] hand")
    for e in log:
        if e["rule"] is not None and e["easyeda"] is not None and e["rule"] % 360 != e["easyeda"]:
            bad.append(f"rotation {e['ref']} ({e['lcsc']}): [fab] rotate adds {e['rule']:.0f}, its EasyEDA "
                       f"footprint needs {e['easyeda']}")
    return bad


def body_centre(p, fp):
    xs, ys = [], []
    for g in fp.GraphicalItems():
        if g.GetLayer() == p.F_Fab and g.GetClass() != "PCB_TEXT":
            b = g.GetBoundingBox()
            xs += [b.GetX(), b.GetX() + b.GetWidth()]
            ys += [b.GetY(), b.GetY() + b.GetHeight()]
    if not xs:
        c = fp.GetBoundingBox(False, False).GetCenter()
        return c.x, c.y
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def bom_rows(cfg: Config, placed: set[str]) -> tuple[list[list], list[str]]:
    groups: dict[tuple, list[str]] = {}
    for ref, part in parts(cfg.netlist).items():
        pieces = [n for n, _ in cfg.split[ref]] if ref in cfg.split else [ref]
        pieces = [n for n in pieces if n in placed and ref not in cfg.hand and not part["skip"]]
        if pieces:
            # one line per LCSC number: JLCPCB merges two lines with the same number into one it leaves
            # unselected, quantity 0 (2026-11-27, two buttons with different values)
            g = (part["lcsc"], part["footprint"]) if part["lcsc"] else (part["value"], part["footprint"], "")
            v, refs = groups.setdefault(g, ([], []))
            if part["value"] not in v:
                v.append(part["value"])
            refs.extend(pieces)
    key = lambda r: (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r) or 0))  # noqa: E731
    rows = [["/".join(v), ",".join(sorted(refs, key=key)), g[1], g[0] if len(g) == 2 else ""]
            for g, (v, refs) in groups.items()]
    rows.sort(key=lambda r: key(r[1].split(",")[0]))
    missing = [r[1] for r in rows if not r[3]]
    return rows, missing


def copper_layers(cfg: Config) -> list[str]:
    n = kicad.load(cfg.pcb).GetCopperLayerCount()
    return ["F.Cu", *[f"In{i}.Cu" for i in range(1, n - 1)], "B.Cu"]


def run(cfg: Config) -> list[str]:
    out = cfg.fab_out
    gerber = out / "gerber"
    gerber.mkdir(parents=True, exist_ok=True)
    for f in gerber.iterdir():
        f.unlink()
    layers = copper_layers(cfg) + ["F.Paste", "B.Paste", "F.Silkscreen", "B.Silkscreen", "F.Mask", "B.Mask", "Edge.Cuts"]
    kicad.cli("pcb", "export", "gerbers", str(cfg.pcb), "-o", str(gerber), "--layers", ",".join(layers),
              "--use-drill-file-origin")
    kicad.cli("pcb", "export", "drill", str(cfg.pcb), "-o", str(gerber) + "/", "--format", "excellon",
              "--excellon-units", "mm", "--excellon-separate-th", "--drill-origin", "plot",
              "--generate-map", "--map-format", "gerberx2")
    zpath = out / f"{cfg.pcb.stem}-gerber.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(gerber.iterdir()):
            z.write(f, f.name)
    unmatched: set[str] = set()
    look: dict[str, set[str]] = {}
    cpl = cpl_rows(cfg, unmatched, look=look)
    with open(out / "cpl-jlc.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows(cpl)
    report = [f"gerber: {zpath.name}, {len(list(gerber.iterdir()))} files", f"cpl: {len(cpl)} parts"]
    if cfg.netlist:
        rows, missing = bom_rows(cfg, {r[0] for r in cpl})
        with open(out / "bom-jlc.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, quoting=csv.QUOTE_ALL)
            w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
            w.writerows(rows)
        report.append(f"bom: {len(rows)} lines" + (f", no LCSC number: {'; '.join(missing)}" if missing else ""))
    if unmatched:
        report.append("rotation 0 added, no [fab] rotate entry and no EasyEDA footprint (check these in JLCPCB's preview): " + ", ".join(sorted(unmatched)))
    if look.get("facing"):
        report.append("single row, pin 1 cannot tell which way the body faces (check in JLCPCB's preview, then "
                      "set the LCSC number in [fab] rotate): " + ", ".join(sorted(look["facing"])))
    if look.get("polarity"):
        report.append("polarized two-pad parts (check the + or cathode mark in JLCPCB's preview): "
                      + ", ".join(sorted(look["polarity"])))
    if look.get("bottom"):
        report.append("bottom side, angle mirrored to the top view and not checked against EasyEDA (check in "
                      "JLCPCB's preview, then set the LCSC number in [fab] rotate): "
                      + ", ".join(sorted(look["bottom"])))
    if cfg.hand:
        report.append("by hand: " + ", ".join(cfg.hand))
    return report
