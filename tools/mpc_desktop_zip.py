#!/usr/bin/env python3
"""Join the MPC desktop builds of one plugin (tools/build_mpc_desktop.sh, one folder per OS) into one plugin folder zip for
MPC 3 on Windows and macOS (docs/DESKTOP_VST3.md, "MPC desktop software"):

    tools/mpc_desktop_zip.py OUT.zip FOLDER [FOLDER ...]

Each FOLDER is a built "<Manufacturer> - VST - <Name>" folder. plugin.json is merged (each build adds its own keys:
windows-intel64, macOS-arm64, macOS-intel64); every other file must be the same in all of them, apart from each build's
own binary. The zip's only top-level entry is the folder, ready to unzip into "<Documents>/MPC 3/VST2 Plugins". A README is
added. Standard library only.
"""
import json
import os
import sys
import zipfile

DESKTOP_KEYS = ("windows-intel64", "windows-arm64", "macOS-arm64", "macOS-intel64")
README = """{name} for the MPC desktop software (MPC 3 on Windows and macOS, version 3.10.2 or later)

1. Unzip. Move the folder "{folder}" into the "MPC 3/VST2 Plugins" folder in your Documents folder
   (make the folder if it is not there).
2. In MPC 3 choose Tools > Rescan 'External' Plugins, or restart MPC 3.
3. {name} is under External Plugins in the plugin browser.

macOS: if MPC 3 does not list it after a download, run this once in Terminal, then rescan:
   xattr -dr com.apple.quarantine ~/Documents/"MPC 3/VST2 Plugins/{folder}"

For a standalone MPC (MPC Live, One, X, Key, Force), use the release's MPC zip instead.
"""


def files_of(folder):
    out = {}
    for root, dirs, names in os.walk(folder):
        dirs.sort()
        for n in sorted(names):
            p = os.path.join(root, n)
            out[os.path.relpath(p, folder).replace(os.sep, "/")] = p
    return out


def main(out, folders):
    names = {os.path.basename(os.path.normpath(f)) for f in folders}
    if len(names) != 1:
        raise SystemExit("the folders are different plugins: %s" % sorted(names))
    folder = names.pop()
    pj, own, common = {}, set(), {}
    for f in folders:
        p = json.load(open(os.path.join(f, "plugin.json")))
        for k in DESKTOP_KEYS:
            if k in p:
                own.add(p[k].split("/")[0])
        base = {k: v for k, v in p.items() if k not in DESKTOP_KEYS}
        if pj and {k: v for k, v in pj.items() if k not in DESKTOP_KEYS} != base:
            raise SystemExit("plugin.json differs between the builds (beyond the desktop keys)")
        pj.update(p)
    if not any(k in pj for k in DESKTOP_KEYS):
        raise SystemExit("no desktop build in plugin.json")
    for f in folders:
        for rel, path in files_of(f).items():
            top = rel.split("/")[0]
            if rel == "plugin.json" or top in own:
                continue
            data = open(path, "rb").read()
            if rel in common and common[rel][1] != data:
                raise SystemExit("%s differs between the builds" % rel)
            common[rel] = (path, data)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(folder + "/plugin.json", json.dumps(pj, indent=2) + "\n")
        for rel, (path, data) in sorted(common.items()):
            z.writestr(folder + "/" + rel, data)
        for f in folders:   # each build's own binary (a .dll, or a .vst bundle: keep the executable bit)
            for rel, path in files_of(f).items():
                if rel.split("/")[0] in own:
                    zi = zipfile.ZipInfo(folder + "/" + rel)
                    zi.external_attr = (os.stat(path).st_mode & 0o777 | 0o100000) << 16
                    zi.compress_type = zipfile.ZIP_DEFLATED
                    z.writestr(zi, open(path, "rb").read())
        z.writestr("README.txt", README.format(name=pj.get("name", folder), folder=folder))
    print("%s: %s (%s)" % (out, folder, ", ".join(k for k in DESKTOP_KEYS if k in pj)))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2:])
