"""Check that relative markdown links (and #anchors) in the given files resolve.

Usage: python -I check_links.py <repo_root> <file> [<file> ...]
Anchors use GitHub's heading slug rules plus explicit <a id="..."> tags.
"""
import os
import re
import sys

root = os.path.abspath(sys.argv[1])
files = sys.argv[2:]
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")
HEAD = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
AID = re.compile(r'<a id="([^"]+)"')
FENCE = re.compile(r"^\s*```")


def slug(text):
    text = re.sub(r"`", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = text.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(path):
    out, seen, fence = set(), {}, False
    for line in open(path, encoding="utf-8"):
        if FENCE.match(line):
            fence = not fence
            continue
        if fence:
            continue
        for a in AID.findall(line):
            out.add(a)
        m = HEAD.match(line)
        if m:
            s = slug(m.group(1))
            n = seen.get(s, 0)
            out.add(s if n == 0 else f"{s}-{n}")
            seen[s] = n + 1
    return out


bad = total = 0
for f in files:
    fpath = os.path.join(root, f)
    fence = False
    for no, line in enumerate(open(fpath, encoding="utf-8"), 1):
        if FENCE.match(line):
            fence = not fence
            continue
        if fence:
            continue
        for target in LINK.findall(line):
            if re.match(r"^[a-z]+:", target):
                continue
            total += 1
            path, _, frag = target.partition("#")
            dest = os.path.normpath(os.path.join(os.path.dirname(fpath), path)) if path else fpath
            ok = os.path.exists(dest)
            why = "missing file"
            if ok and frag and dest.endswith(".md"):
                ok = frag in anchors(dest)
                why = "missing anchor"
            if not ok:
                bad += 1
                print(f"BROKEN {f}:{no}: {target} ({why})")
print(f"checked {total} relative links in {len(files)} files; broken: {bad}")
sys.exit(1 if bad else 0)
