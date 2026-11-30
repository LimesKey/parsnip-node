#!/usr/bin/env python3
"""Decode a TPS25751 app-config image back into named register fields.

Field names, bit offsets and enum labels come from TI's own register XML (the
one the USBCPD Application Customization Tool loads), so the decode matches the
tool by construction. The XML is TI-licensed and is not committed: fetch it with
`./fetch-ti-assets.sh` (it lands in ti/).

  decode.py IMAGE                 every non-virtual field of every register
  decode.py IMAGE --changed       only fields that differ from the XML GUI_Default
  decode.py IMAGE --diff OTHER    only fields that differ between two images
  decode.py IMAGE --reg 0x5c      one register

IMAGE is the tool's JSON export (configuration.data.selected_ace) or a
lowRegion / fullFlash .bin. The .bin also holds records the tool derives from
the questionnaire (BQ parameters in 0x95, source PDP, ...), which the JSON lacks,
so decode the .bin to see what the chip will actually load.
"""
import argparse, json, re, sys, xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
XML = HERE / "ti" / "TPS25751x_D_intel_Register_Detail_V0.8.xml"


def load_xml(path):
    regs = {}
    for r in ET.parse(path).getroot().iter("Register"):
        addr = (r.findtext("Address") or "").strip()
        if not addr:
            continue  # GUI-only register
        addr, fields = int(addr, 16), []
        for grp in r.iter("Group"):
            for f in grp.iter("Field"):
                if f.findtext("Virtual_Control", "False").strip().lower() == "true":
                    continue  # GUI-only, never in the image
                fields.append(dict(
                    group=grp.get("Name", "").strip(),
                    name=f.findtext("Display_Name", "").strip(),
                    off=int(f.findtext("Offset")), n=int(f.findtext("Bit_Length")),
                    enum=parse_enum(f.findtext("Scale_Units", "")),
                    default=f.findtext("GUI_Default", "").strip()))
        regs[addr] = dict(name=r.findtext("Display_Name", "").strip(),
                          nbytes=int(r.findtext("Byte_Length")), fields=fields)
    return regs


def parse_enum(s):
    out = {}
    for item in re.split(r"[;,]", s.strip().strip("[]")):
        label, _, val = item.rpartition("=")
        try:
            out[int(val, 0)] = label.strip()
        except ValueError:
            return {}  # a scale, not an enum
    return out


def default_int(s):
    m = re.search(r"Port1=([^;\]]+)", s)
    try:
        return int((m.group(1) if m else s).strip(), 0)
    except ValueError:
        return None


def records_from_json(path):
    ace = json.loads(Path(path).read_text())["configuration"]["data"]["selected_ace"]
    return {e["register"]: bytes(e["data"]) for e in ace}


def parse_records(blob, p):
    """Records are `0F reg 00 len-1 data...`, back to back, until a non-0F byte."""
    recs = {}
    while p + 4 <= len(blob) and blob[p] == 0x0F and blob[p + 2] == 0:
        n = blob[p + 3] + 1
        recs[blob[p + 1]] = blob[p + 4:p + 4 + n]
        p += 4 + n
    return recs


BQ_REGS = {0x01: "VREG", 0x03: "ICHG", 0x05: "VINDPM", 0x06: "IINDPM", 0x08: "Precharge (VBAT_LOWV|IPRECHG)",
           0x09: "Termination (ITERM)", 0x0B: "VOTG", 0x0D: "IOTG", 0x0F: "Charger Control 0",
           0x10: "Charger Control 1 (WATCHDOG)", 0x11: "Charger Control 2 (AUTO_INDET_EN)",
           0x12: "Charger Control 3 (EN_OTG)", 0x13: "Charger Control 4 (EN_ACDRV1/2)",
           0x14: "Charger Control 5 (IBAT_REG, EN_EXTILIM)"}


def bq_events(blob, end):
    """The I2C-controller event table that follows the record chain.

    Entry = event, op, index, payload[op & 0x1F]; op 0x6n is a write of n bytes
    (register then data, big-endian). Read off the tool's output, so treat it as
    a best effort: the count is checked against record 0x62.
    """
    out, p = [], end
    while p + 3 <= len(blob) and blob[p] and blob[p + 1] and (blob[p + 1] & 0x1F):
        ev, op, idx = blob[p:p + 3]
        pay = blob[p + 3:p + 3 + (op & 0x1F)]
        out.append((ev, op, idx, pay))
        p += 3 + (op & 0x1F)
    return out


def records_from_bin(path):
    """App-config records of a lowRegion or fullFlash .bin.

    The record format was read off the tool's own output (lowRegion offset
    0x9A on, fullFlash = 2 KiB header whose first word points at a lowRegion
    copy at 0x800); TI does not document it. The chain is found by scanning
    for the longest run of well-formed records.
    """
    blob = Path(path).read_bytes()
    starts = [p for p in range(len(blob)) if blob[p] == 0x0F]
    start = max(starts, key=lambda p: len(parse_records(blob, p)), default=0)
    best = parse_records(blob, start)
    if len(best) < 5:
        sys.exit(f"{path}: no app-config record chain found")
    end = start + sum(4 + len(d) for d in best.values())
    # the event table sits a little after the chain (a 16-bit table is between)
    records_from_bin.events = max((bq_events(blob, q) for q in range(end, min(end + 1024, len(blob)))
                                   if blob[q + 1:q + 2] in (b"\x62", b"\x63")), key=len, default=[])
    return best


def field_value(data, f):
    return (int.from_bytes(data, "little") >> f["off"]) & ((1 << f["n"]) - 1)


def rows(regs, recs, only=None):
    for reg, data in sorted(recs.items()):
        if only is not None and reg != only:
            continue
        info = regs.get(reg)
        if info is None:
            yield reg, "?", "", "(not in XML)", int.from_bytes(data, "little"), ""
            continue
        for f in info["fields"]:
            v = field_value(data, f)
            yield reg, info["name"], f["group"], f["name"], v, f["enum"].get(v, ""), f


def fmt(r):
    reg, rname, grp, fname, v, label = r[:6]
    where = f"{grp}: " if grp and not grp.endswith("Group0") else ""
    return f"0x{reg:02X} {rname:<34} {where}{fname:<44} = {v:#x} {label}".rstrip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("image")
    ap.add_argument("--xml", default=str(XML))
    ap.add_argument("--changed", action="store_true")
    ap.add_argument("--diff")
    ap.add_argument("--reg", type=lambda s: int(s, 0))
    ap.add_argument("--set", action="append", default=[], metavar="REG:GROUP:FIELD=VAL",
                    help="edit a field of a JSON IMAGE by name (repeatable), needs --out")
    ap.add_argument("--out", help="write the edited JSON here")
    ap.add_argument("--bq", action="store_true", help="print the I2C-controller "
                    "(BQ25798) transaction table of a .bin")
    a = ap.parse_args()
    regs = load_xml(a.xml)

    if a.set:
        if not (a.out and a.image.endswith(".json")):
            sys.exit("--set edits a tool JSON and needs --out")
        doc = json.loads(Path(a.image).read_text())
        ace = {e["register"]: e for e in doc["configuration"]["data"]["selected_ace"]}
        for s in a.set:
            lhs, val = s.rsplit("=", 1)
            reg, grp, name = lhs.split(":", 2)
            reg = int(reg, 0)
            f = [f for f in regs[reg]["fields"] if f["group"] == grp and f["name"] == name]
            if len(f) != 1:
                sys.exit(f"--set {s}: {len(f)} fields match")
            f, e = f[0], ace[reg]
            word = int.from_bytes(bytes(e["data"]), "little")
            mask = ((1 << f["n"]) - 1) << f["off"]
            word = (word & ~mask) | ((int(val, 0) << f["off"]) & mask)
            e["data"] = list(word.to_bytes(len(e["data"]), "little"))
        Path(a.out).write_text(json.dumps(doc, indent=2) + "\n")
        return

    def load(p):
        if p.endswith(".json"):
            return records_from_json(p)
        return records_from_bin(p)

    recs = load(a.image)
    if a.bq:
        ev = getattr(records_from_bin, "events", [])
        want = recs.get(0x62, b"\0" * 4)[3] if 0x62 in recs else None
        print(f"{len(ev)} I2C events (record 0x62 says {want})")
        for e, op, idx, pay in ev:
            if op & 0x60 == 0x60 and pay:
                val = int.from_bytes(pay[1:], "big")
                print(f"  event 0x{e:02X}: write 0x{pay[0]:02X} {BQ_REGS.get(pay[0], ''):<38} "
                      f"= 0x{val:0{2 * (len(pay) - 1)}X}")
            else:
                print(f"  event 0x{e:02X}: op 0x{op:02X} idx {idx} {pay.hex(' ')}  (not a write)")
        return
    if a.diff:
        key = lambda r: (r[0], r[2], r[3], (r[6]["off"], r[6]["n"]) if len(r) > 6 else None)
        other = {key(r): r for r in rows(regs, load(a.diff), a.reg)}
        for r in rows(regs, recs, a.reg):
            o = other.get(key(r))
            if o is None or o[4] != r[4]:
                print(fmt(r), f"   (was {o[4]:#x} {o[5]})" if o else "   (new)")
        return
    for r in rows(regs, recs, a.reg):
        if a.changed and len(r) > 6 and default_int(r[6]["default"]) == r[4]:
            continue
        print(fmt(r))


if __name__ == "__main__":
    main()
