"""Inspect a PPTX template or reference deck: layouts, media, theme, and color histogram.

Usage:
    python inspect_pptx.py --pptx template.pptx
    python inspect_pptx.py --pptx reference.pptx --palette
    python inspect_pptx.py --pptx template.pptx --extract-media ./assets
"""

from __future__ import annotations

import argparse
from collections import Counter
import os
from pathlib import Path
import posixpath
import xml.etree.ElementTree as ET
import zipfile

NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def inspect_structure(z: zipfile.ZipFile) -> None:
    """Print slide dimensions, themes, slide layouts, and per-slide content summary."""
    names = set(z.namelist())
    pres = ET.fromstring(z.read("ppt/presentation.xml"))
    sz = pres.find("p:sldSz", NS)
    if sz is not None:
        cx, cy = int(sz.attrib["cx"]), int(sz.attrib["cy"])
        print(f"Slide size: {cx / 914400:.3f} in x {cy / 914400:.3f} in (type={sz.attrib.get('type')})")

    media = sorted(n for n in names if n.startswith("ppt/media/"))
    print(f"Media ({len(media)}):", [(os.path.basename(m), z.getinfo(m).file_size) for m in media])

    for tn in sorted(n for n in names if n.startswith("ppt/theme/theme") and n.endswith(".xml")):
        tr = ET.fromstring(z.read(tn))
        cs = tr.find(".//a:clrScheme", NS)
        cols = {}
        if cs is not None:
            for c in cs:
                tag = c.tag.split("}")[-1]
                ch = list(c)[0] if len(c) else None
                cols[tag] = (ch.attrib.get("val") or ch.attrib.get("lastClr")) if ch is not None else None
        print(f"Theme {os.path.basename(tn)} ({tr.attrib.get('name')}):", cols)

    layouts = sorted(
        (n for n in names if n.startswith("ppt/slideLayouts/slideLayout") and n.endswith(".xml")),
        key=lambda s: int("".join(filter(str.isdigit, os.path.basename(s))) or 0),
    )
    print(f"SlideLayouts ({len(layouts)}):")
    for idx, ln in enumerate(layouts):
        lr = ET.fromstring(z.read(ln))
        csld = lr.find("p:cSld", NS)
        lname = csld.attrib.get("name", "") if csld is not None else ""
        phs = [
            (ph.attrib.get("type", "body"), ph.attrib.get("idx", ""))
            for sp in lr.findall(".//p:sp", NS)
            if (ph := sp.find(".//p:ph", NS)) is not None
        ]
        print(f"  [{idx}] {os.path.basename(ln)}: name={lname!r} type={lr.attrib.get('type')} phs={phs}")

    prels = ET.fromstring(z.read("ppt/_rels/presentation.xml.rels"))
    rmap = {rel.attrib["Id"]: rel.attrib["Target"] for rel in prels}
    sld_ids = pres.findall(".//p:sldIdLst/p:sldId", NS)
    print(f"Slides ({len(sld_ids)}):")
    for i, sid in enumerate(sld_ids, 1):
        rid = sid.attrib[f"{{{NS['r']}}}id"]
        target = posixpath.normpath(posixpath.join("ppt", rmap[rid].lstrip("/")))
        sr = ET.fromstring(z.read(target))
        srel_path = posixpath.join(posixpath.dirname(target), "_rels", posixpath.basename(target) + ".rels")
        layout_ref, media_refs = None, []
        if srel_path in names:
            for rel in ET.fromstring(z.read(srel_path)):
                rt, tg = rel.attrib["Type"], rel.attrib["Target"]
                if "slideLayout" in rt:
                    layout_ref = os.path.basename(tg)
                elif any(k in rt for k in ("image", "video", "media")):
                    media_refs.append((rt.split("/")[-1], os.path.basename(tg)))
        texts = []
        for sp in sr.findall(".//p:sp", NS):
            t = " | ".join(
                txt for p in sp.findall(".//a:p", NS)
                if (txt := "".join(x.text or "" for x in p.findall(".//a:t", NS)).strip())
            )
            if t:
                texts.append(t[:80])
        print(f"  Slide {i} ({os.path.basename(target)}, layout={layout_ref}, media={media_refs}):")
        for t in texts[:6]:
            print("   -", t)


def inspect_palette(z: zipfile.ZipFile) -> None:
    """Print color frequency histogram across all slides for style matching."""
    slides = sorted(
        (n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")),
        key=lambda s: int("".join(filter(str.isdigit, os.path.basename(s))) or 0),
    )
    fills, grads, texts, lines, schemes = Counter(), Counter(), Counter(), Counter(), Counter()
    for sn in slides:
        sr = ET.fromstring(z.read(sn))
        for el in sr.findall(".//p:spPr/a:solidFill/a:srgbClr", NS):
            fills[el.attrib["val"].upper()] += 1
        for el in sr.findall(".//p:spPr/a:gradFill//a:srgbClr", NS):
            grads[el.attrib["val"].upper()] += 1
        for el in sr.findall(".//a:rPr/a:solidFill/a:srgbClr", NS):
            texts[el.attrib["val"].upper()] += 1
        for el in sr.findall(".//a:ln/a:solidFill/a:srgbClr", NS):
            lines[el.attrib["val"].upper()] += 1
        for el in sr.findall(".//a:schemeClr", NS):
            schemes[el.attrib["val"]] += 1

    print("\n=== Color Histogram ===")
    print("Top Solid Fills:", fills.most_common(15))
    if grads:
        print("Top Gradient Stops:", grads.most_common(10))
    print("Top Text Colors:", texts.most_common(15))
    print("Top Line Colors:", lines.most_common(12))
    print("Top Scheme Colors:", schemes.most_common(10))


def extract_media(z: zipfile.ZipFile, out_dir: Path) -> None:
    """Extract embedded media files (e.g. template cover backgrounds) into out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in sorted(z.namelist()):
        if name.startswith("ppt/media/"):
            dest = out_dir / os.path.basename(name)
            dest.write_bytes(z.read(name))
            print(f"Extracted {name} -> {dest}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect PPTX structure, palette, and media.")
    parser.add_argument("--pptx", required=True, type=Path, help="Path to .pptx file")
    parser.add_argument("--palette", action="store_true", help="Show color usage histogram across slides")
    parser.add_argument("--extract-media", type=Path, default=None, help="Directory to extract ppt/media/* files")
    args = parser.parse_args()

    with zipfile.ZipFile(args.pptx) as z:
        inspect_structure(z)
        if args.palette:
            inspect_palette(z)
        if args.extract_media is not None:
            extract_media(z, args.extract_media)


if __name__ == "__main__":
    main()
