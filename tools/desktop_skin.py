#!/usr/bin/env python3
"""Flatten a built MPC skin (TUI.json and its images) into the plain list the desktop VST3 editor draws
(wrapper/vst3_editor.c), and copy the images it uses:

    desktop_skin.py <skin folder> <out folder>

<skin folder> is gen_vst.py's `build/skin/<vendor> - VST - <name>` (either skin shape: MPC OS 3.x pages named by
`componentName`, or 2.x pages inline). <out folder> gets `desktop.skin` and the PNGs. Read like studio.py preview reads a
skin, so what the editor shows is what the offline preview shows, with live values.

desktop.skin: one item per line, tab-separated, the first field its kind, then key=value fields. Items are drawn in file
order; a click goes to the last visible `hit` under the pointer. `if=p:i,...` shows an item only while parameter p is at
option i (IndexedEnabling: when= panels, open popups). Parameters are the VST2 indices (params.h).
    mpcskin 1
    size    w= h=                             the page, in MPC pixels (1280 x 628)
    tab     name=                             a page; the items after it belong to it
    img     x y w h src= [if=]                a still image
    film    x y w h src= param= frames= [if=] a filmstrip frame chosen by the value (knobs, sliders, pictures)
    btn     x y w h on= off= param= id= n= [if=]   on/off image: on while the value is option id of n (n = 1: while on)
    label   x y w h param= kind=value|name text= just=l|c|r upper= colour=AARRGGBB size= style= [if=]
    hit     x y w h param= mode=radio|toggle|drag id= n= [if=]
    graph   x y w h param= n= mode=fill|bipolar|line colour= src= size= ends= [if=]   n values side by side, parameters param ..
                                              param+n-1, each 0..1 up the box, joined into one smooth shape: filled from the
                                              bottom, filled from the middle, or a line (size px thick, in src's colour).
                                              From a row of Akai's SDK ColourBar or TrackAndThumb sliders, as a skin_post.py
                                              adds them; a lone one is a graph of one value (a plain bar).
                                              Also a row of "Pitch" Envelopes on constant times (a line). ends=1: the first
                                              value is on the box's left edge and the last on its right, else each is in the
                                              middle of its column.
    meter   x y w h param= off= on= [if=]      an SDK Meter: the off image, and the on image revealed from the bottom up to the
                                              value (direction Up; its peak-hold line is not drawn here)
    trace   x y w h param= colour= size= secs= [if=]   an SDK Plotter with history: the value's last secs seconds as a line
                                              across the box, newest at the right edge, 0..1 up it (dataMin 0, dataMax 1)
    point   x y w h src= px= py= [if=]        an image placed by two parameters (an SDK XYPad; its touch is not drawn here:
                                              desktop_items "xy" gives the mouse that job)
    xy      x y w h key= edge= [if=]          desktop only: a press, drag, release or wheel inside goes to the engine as
                                              set_param(key, "down|drag|up|wheel+|wheel- <x> <y>"), x and y 0..1 across
                                              the box (top left 0 0). From vst.json "desktop_items" (third argument):
                                              lines "<page> xy x= y= w= h= key=", in layout.conf's coordinates; <page> is
                                              a page's name as the desktop tabs show it (a Q-Link page's title), or * for all.
                                              edge=: a press up to that many px outside counts too, where no control is
                                              (points at the edge are drawn half outside).
"""
import json
import os
import re
import shutil
import sys


def handles(c):
    """IndexedEnabling conditions: [(option index, option count, parameter index)] (studio.handles)."""
    return [tuple(int(g) for g in m.groups()) for m in
            (re.match(r"IndexedEnabling/(\d+)/(\d+)/Parameter (\d+)$", h) for h in c["bounds"].get("additionalInvalidatingHandles", []))
            if m]


def rect(b):
    return [int(round(float(v))) for v in b["bounds"].split()]


def remap(c):
    """handle name -> parameter index, from a component's "handle remapping" ("Data" -> "Parameter 12")."""
    out = {}
    for m in c["handle remapping"]["map"]:
        g = re.match(r"Parameter (\d+)$", m.get("value", ""))
        if g:
            out[m.get("key", "Data")] = int(g.group(1))
    return out


def par(name, params, default=-1):
    """the parameter a part's handleName means: "Parameter 12" itself, or a name its component remaps"""
    g = re.match(r"Parameter (\d+)$", name or "")
    return int(g.group(1)) if g else params.get(name, default)


ENV_LEVELS = ["pitchEnvelopeLevel1Handle", "pitchEnvelopeLevel2Handle", "pitchEnvelopeLevel3Handle", "pitchEnvelopeSustainHandle",
              "pitchEnvelopeLevel5Handle"]


def sdk_part(sd, x, y, w, h, params, img):
    """desktop.skin fields of an Akai SDK part (Slider ColourBar / TrackAndThumb, XYPad), or None"""
    dd = sd.get("data", {})
    if sd["type"] == "Meter" and dd.get("peakImage") and dd.get("direction", "Up") == "Up":
        return ("meter", x, y, w, h, "param=%d\toff=%s\ton=%s" % (par(dd.get("peakHandle"), params), img(dd.get("inactiveImage", "")) if dd.get("inactiveImage") else "",
                                                                   img(dd["peakImage"])))
    if sd["type"] == "Plotter" and dd.get("drawHistory") and (float(dd.get("dataMin", 0)), float(dd.get("dataMax", 1))) == (0.0, 1.0):
        return ("trace", x, y, w, h, "param=%d\tcolour=%s\tsize=%g\tsecs=%g" % (par(dd.get("dataHandle"), params), dd["lineColourStart"],
                                                                                 float(dd.get("lineWidth", 2)), float(dd.get("historyTime", 10))))
    if sd["type"] == "XYPad" and dd.get("image"):
        return ("point", x, y, w, h, "src=%s\tpx=%d\tpy=%d" % (img(dd["image"]), par(dd["xPositionHandle"], params), par(dd["yPositionHandle"], params)))
    if sd["type"] == "Envelope" and dd.get("envelopeType") == "Pitch":   # a piece of a longer line
        # (MPC, measured on a Live II with every time at 1 and no handles: 2 px in from the box on every side, then five stretches of
        # (width - 7) / 5 px, the fourth a flat hold)
        ps, n = [par(dd[k], params) for k in ENV_LEVELS], 1
        while n < 4 and ps[n] == ps[0] + n:
            n += 1
        if n < 2:
            return None
        return ("line", x + 2, y + 2, (w - 7) // 5, h - 4, ps[0], "mode=line\tcolour=%s\tsize=%g" % (dd["lineColour"], float(dd.get("lineWidth", 3))), n)
    if sd["type"] != "Slider" or dd.get("direction", "Vertical") != "Vertical":
        return None
    p = par(dd.get("handleName", "Data"), params)
    if dd.get("sliderType") == "ColourBar":      # MPC draws it 2 px inside its box on every side
        return ("graph", x + 2, y + 2, w - 4, h - 4, p, "mode=%s\tcolour=%s" % ("bipolar" if dd.get("isBipolar") else "fill", dd["valueColour"]))
    if dd.get("sliderType") == "TrackAndThumb" and dd.get("revealedImage"):   # a picture shown up to the value: filled, its top's colour
        return ("graph", x, y, w, h, p, "mode=fill\tsrc=%s\tcolour=reveal" % img(dd["revealedImage"]))
    if dd.get("sliderType") == "TrackAndThumb" and dd.get("thumbImage"):
        return ("graph", x, y, w, h, p, "mode=line\tsrc=%s" % img(dd["thumbImage"]))
    return None


def join_graphs(lines):
    """pieces of a graph (tuples: x, y, w, h, param, rest, cond[, values: a line, w between two]) that stand side by side -> one "graph" line each; the
    other lines pass through. Bars on consecutive parameters make a graph of n columns. Two make it ends=1, its first value on the
    left edge and its last on the right: a first and a last bar half as wide as the rest, and lines that overlap or meet."""
    out, run = [], None

    def flush():
        if run:
            x, y, w, h, p, rest, cond, n, ends = run
            out.append("graph\tx=%d\ty=%d\tw=%d\th=%d\tparam=%d\tn=%d\t%s%s%s" % (x, y, w, h, p, n, rest, "\tends=1" if ends else "", cond))
    col = 0                                                   # the width of the run's whole columns
    for ln in lines:
        if isinstance(ln, str):
            flush(); run = None
            out.append(ln)
            continue
        x, y, w, h, p, rest, cond = ln[:7]
        line = len(ln) > 7
        n = ln[7] if line else 1
        if line and run and (y, h, rest, cond) == (run[1], run[3], run[5], run[6]):
            k = p - run[4]
            if 0 <= k < run[7] and x == run[0] + k * w:        # starts on a value the run already has
                run[7] = max(run[7], k + n)
                run[2] = (run[7] - 1) * w
                continue
        if not line and run and (x, y, h, rest, cond) == (run[0] + run[2], run[1], run[3], run[5], run[6]):
            if p == run[4] + run[7]:
                if run[7] == 1 and w == 2 * col:              # the first bar was half a column
                    run[8], col = 1, w
                if w == col or (run[8] and 2 * w == col):
                    run[2] += w; run[7] += 1
                    continue
        flush()
        run, col = [x, y, w * (n - 1) if line else w, h, p, rest, cond, n, int(line)], w
    flush()
    return out


def clean(s):
    return str(s).replace("\t", " ").replace("\n", " ")


def extra_items(path):
    """vst.json "desktop_items": {tab name: [item line]} (layout coordinates: y includes MPC's 86 px header)."""
    out = {}
    if not path:
        return out
    for raw in open(path):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tab, kind, rest = line.split(None, 2)
        f = dict(x.split("=", 1) for x in rest.split())
        if kind != "xy":
            sys.exit("%s: unknown desktop item %r" % (path, kind))
        geo = "x=%d\ty=%d\tw=%d\th=%d" % (int(f["x"]), int(f["y"]) - 86, int(f["w"]), int(f["h"]))
        out.setdefault(tab.upper(), []).append("xy\t%s\tkey=%s" % (geo, f["key"]) + ("\tedge=%d" % int(f["edge"]) if "edge" in f else "") + ("\tif=%s" % f["if"] if "if" in f else ""))
    return out


def convert(skin_dir, out_dir, extra_path=None):
    tui = os.path.join(skin_dir, "TUI.json")
    if not os.path.exists(tui):
        tui = os.path.join(skin_dir, "Plugin Skins", "TUI.json")
    src_dir = os.path.dirname(tui)
    t = json.load(open(tui))["pageData"]
    defs = {d["key"]: d["value"] for d in t["componentDefinitions"]["localComponentDefinitions"]}
    os.makedirs(out_dir, exist_ok=True)
    images = set()
    lines = ["mpcskin\t1"]
    size = None

    def img(name):
        images.add(name)
        return clean(name)

    for tab in t["tabs"]:
        page = tab["componentDefinition"] if "componentDefinition" in tab else defs[tab["componentName"]]
        if size is None:
            x0, y0, w0, h0 = [int(float(v)) for v in str(tab.get("initialSize", "0 0 1280 628")).split()]
            size = (w0, h0)
            lines.append("size\tw=%d\th=%d" % size)
        lines.append("tab\tname=%s" % clean(tab["tabName"]))
        for c in page["componentsData"]:
            cd = c["componentData"]
            x, y, w, h = rect(c["bounds"])
            cond = ",".join("%d:%d" % (p, i) for i, n, p in handles(c))
            cond = ("\tif=" + cond) if cond else ""
            geo = "x=%d\ty=%d\tw=%d\th=%d" % (x, y, w, h)
            if cd["type"] == "Image":
                if cd["data"].get("image"):
                    lines.append("img\t%s\tsrc=%s%s" % (geo, img(cd["data"]["image"]), cond))
                continue
            def add_sdk(part, c_cond):
                if part[0] in ("graph", "line"):
                    lines.append(part[1:7] + (c_cond,) + part[7:])
                elif part[0] in ("meter", "trace"):
                    lines.append("%s\tx=%d\ty=%d\tw=%d\th=%d\t%s%s" % (part + (c_cond,)))
                else:
                    lines.append("point\tx=%d\ty=%d\tw=%d\th=%d\t%s%s" % (part[1:] + (c_cond,)))
            part = sdk_part(cd, x, y, w, h, {}, img)
            if part:
                add_sdk(part, cond)
                continue
            d = defs.get(cd["type"])
            if d is None:
                continue
            params = remap(c)
            data_p = params.get("Data", -1)
            group = None   # the Button's (id, n, param) and rect, which say how a tap sets the value
            btn_rect = None
            value_rects = []   # value labels: one over the button takes the touch (shadow_skin.py, list rows)
            has_knob = False
            for s in d["componentsData"]:
                sd = s["componentData"]
                if s["bounds"].get("whenVisible") == "WhenFocussed" or sd["type"] == "Focus":
                    continue
                sx, sy, sw, sh = rect(s["bounds"])
                sgeo = "x=%d\ty=%d\tw=%d\th=%d" % (x + sx, y + sy, sw, sh)
                dd = sd.get("data", {})
                p = params.get(dd.get("handleName", "Data"), data_p)
                part = sdk_part(sd, x + sx, y + sy, sw, sh, params, img)
                if part:
                    inner = ",".join("%d:%d" % (q, i) for i, n, q in handles(s))
                    add_sdk(part, cond + (("," if cond else "\tif=") + inner if inner else ""))
                elif sd["type"] == "Image" and dd.get("image"):
                    lines.append("img\t%s\tsrc=%s%s" % (sgeo, img(dd["image"]), cond))
                elif sd["type"] == "Knob" and dd.get("filmStrip"):
                    has_knob = True
                    lines.append("film\t%s\tsrc=%s\tparam=%d\tframes=%d%s" % (sgeo, img(dd["filmStrip"]), p, int(dd.get("numFrames") or 127), cond))
                elif sd["type"] == "Knob" and dd.get("knobType") == "ValueSlider":   # a value you drag: its text is the control
                    has_knob = True
                    ts = dd["textStyle"]
                    lines.append("label\t%s\tparam=%d\tkind=value\ttext=\tjust=%s\tupper=0\tcolour=%s\tsize=%g\tstyle=%s%s" % (
                        sgeo, p, "c" if "horizontallyCentred" in ts.get("justification", "") else "l", ts["colour"],
                        float(ts["font"]["height"]), clean(ts["font"].get("style", "SemiBold")), cond))
                elif sd["type"] == "Button":
                    on, off = dd.get("onImage") or "", dd.get("offImage") or ""
                    bid, n = int(dd.get("buttonId", 1)), int(dd.get("numButtonsInGroup", 1))
                    if group is None:
                        group, btn_rect = (bid, n, p), (sx, sy, sw, sh)
                    lines.append("btn\t%s\ton=%s\toff=%s\tparam=%d\tid=%d\tn=%d%s" % (sgeo, img(on) if on else "", img(off) if off else "", p, bid, n, cond))
                elif sd["type"] == "Label":
                    ts = dd.get("textStyle", {})
                    just = ts.get("justification", "")
                    j = "c" if "horizontallyCentred" in just else "r" if "right" in just else "l"
                    kind = "name" if dd.get("type") == "Name" else "value"
                    if kind == "value":
                        value_rects.append((sx, sy, sw, sh))
                    lines.append("label\t%s\tparam=%d\tkind=%s\ttext=%s\tjust=%s\tupper=%d\tcolour=%s\tsize=%g\tstyle=%s%s" % (
                        sgeo, p, kind, clean(cd.get("name", "")) if kind == "name" else "", j, int(ts.get("case") == "Upper Case"),
                        ts.get("colour", "ffffffff"), float(ts.get("font", {}).get("height", 20)), clean(ts.get("font", {}).get("style", "SemiBold")), cond))
            acts = {(a["onAction"], a["handler"]) for a in d.get("actions", [])}
            # On MPC a Button takes a touch itself (segments, popup options, toggles), unless a value label lies over it
            # (then the component needs its own Mouse Down -> Toggle Switch; without one it does not respond to touch).
            covered = btn_rect is not None and any(
                lx < btn_rect[0] + btn_rect[2] and btn_rect[0] < lx + lw and ly < btn_rect[1] + btn_rect[3] and btn_rect[1] < ly + lh
                for lx, ly, lw, lh in value_rects)
            tap = ("Mouse Down", "Toggle Switch") in acts or (group is not None and not covered)
            if d.get("ignoreMousePresses"):
                tap = False
            if tap and (data_p >= 0 or group):
                bid, n, gp = group or (1, 1, data_p)
                mode = "radio" if n > 1 else "toggle"
                lines.append("hit\t%s\tparam=%d\tmode=%s\tid=%d\tn=%d%s" % (geo, gp, mode, bid, n, cond))
            elif data_p >= 0 and has_knob and ("Mouse Down", "Q-Link") in acts:
                lines.append("hit\t%s\tparam=%d\tmode=drag\tid=0\tn=0%s" % (geo, data_p, cond))
    lines = join_graphs(lines)
    for name in sorted(images):
        s = os.path.join(src_dir, name)
        if os.path.exists(s):
            shutil.copyfile(s, os.path.join(out_dir, os.path.basename(name)))
        else:
            sys.stderr.write("warning: desktop skin: %s is missing\n" % name)
    extra = extra_items(extra_path)
    if extra:   # each tab's desktop-only items after its own (drawn last, so they take the clicks)
        out, cur = [], None
        for ln in lines + ["tab\tname="]:
            if ln.startswith("tab\t"):
                out += (extra.pop(cur, []) + extra.get("*", [])) if cur is not None else []
                cur = ln.split("name=", 1)[1].upper()
            out.append(ln)
        lines = out[:-1]
        extra.pop("*", None)
        if extra:
            sys.exit("desktop_items: no page named %s" % ", ".join(sorted(extra)))
    open(os.path.join(out_dir, "desktop.skin"), "w").write("\n".join(lines) + "\n")
    return len(t["tabs"]), len(lines), len(images)


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    tabs, n, imgs = convert(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None)
    print("desktop skin: %d pages, %d items, %d images" % (tabs, n, imgs))
