"""B-1: summarise the aggregate evidence JSONs into markdown tables and apply the ADR-0001 overturn rule.
Reads only evidence/2026-11-09-b1-perception/*.json (aggregates). Prints to stdout and writes summary.json.

  spikes/b-1-perception/.venv/Scripts/python.exe spikes/b-1-perception/py/summarize.py
"""
from __future__ import annotations

import json
import sys

from common import EVIDENCE, write_result

# ADR-0001: overturn to browser if WASM p95 <= Python p95 + transfer p95 (+10 %), and render >= 30 FPS.
# Transfer p95 is B-6's measurement (not available): use the overview § 4 budget lines 2 + 3 (4 + 3 ms)
# as a stand-in, clearly labelled as a budget, not a measurement.
TRANSFER_P95_BUDGET_MS = 7.0


def load(prefix):
    out = {}
    for p in sorted(EVIDENCE.glob(f"{prefix}*.json")):
        if p.name.endswith("-network.json"):
            continue
        out[p.stem] = json.loads(p.read_text(encoding="utf-8"))
    return out


def row(name, d):
    L = d.get("latencyMs", {}).get("total", {})
    r = d.get("resources") or {}
    q = d.get("quality") or {}
    cpu = r.get("processCpuPctOfOneCore", r.get("browserCpuPctOfOneCore"))
    ram = r.get("peakWorkingSetMB", r.get("browserWorkingSetMBMaxSampled"))
    sysc = r.get("systemCpuPctDuringRun")
    raf = (d.get("mainThreadRaf") or {}).get("fps")
    lag = (q.get("fixtureEstimatedLag") or {}).get("ms")
    res = (q.get("fixtureResidualStdPx") or {}).get("medianOverJoints")
    acc = (q.get("jitterAccelRmsPx") or {}).get("medianOverJoints")
    g = d.get("quietGate") or {}
    gate = f"{g.get('baselineSystemCpuPct')}{'' if g.get('met') else ' NOT MET'}" if g else ""
    gpu = d.get("gpuUsed")
    gpu = "no" if not gpu else ("RTX 3050" if "NVIDIA" in str(gpu) else ("AMD iGPU" if "AMD" in str(gpu) else str(gpu)))
    return (f"| {name} | {d.get('status')} | {gate} | {gpu} | {L.get('p50', '')} | {L.get('p95', '')} | {d.get('throughputFps', '')} | "
            f"{cpu if cpu is not None else ''} | {ram if ram is not None else ''} | {sysc if sysc is not None else ''} | {raf if raf is not None else ''} | "
            f"{lag if lag is not None else ''} | {res if res is not None else ''} | {acc if acc is not None else ''} |")


HEADER = ("| Run | Status | baseline CPU % (10 s) | GPU | total p50 ms | total p95 ms | throughput fps | CPU % of one core | peak RAM MB | system CPU % | main-thread rAF fps | "
          "fixture lag ms | fixture jitter px (median joint) | accel jitter px |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")


def main():
    py = load("py-fixture-")
    web = load("web-fixture-")
    live = {**load("py-live-"), **load("web-live-")}
    print("## Python path (fixtures)\n" + HEADER)
    for k, d in py.items():
        print(row(k, d))
    print("\n## Browser path (fixtures)\n" + HEADER)
    for k, d in web.items():
        print(row(k, d))
    if live:
        print("\n## Live (attended)\n" + HEADER)
        for k, d in live.items():
            print(row(k, d))

    # Overturn rule on the same workload (pose full + hands + selfie segmenter), faster config of each path.
    def p95(d):
        return d["latencyMs"]["total"]["p95"]
    import re

    def cfg_key(k):  # strip the repeat marker so repeats of one configuration group together
        return re.sub(r"-r\d+(?=-|$)", "", k)

    def worst_over_repeats(cands):  # conservative: the worse p95 of the repeats of each configuration
        g = {}
        for k, d in cands.items():
            g.setdefault(cfg_key(k), []).append((p95(d), k, d))
        return {ck: max(v, key=lambda t: t[0]) for ck, v in g.items()}

    py_cands = worst_over_repeats({k: d for k, d in py.items() if cfg_key(k) == "py-fixture-mp-full-stack" and d.get("status") == "OK"})
    web_cands = worst_over_repeats({k: d for k, d in web.items() if k.endswith("full_hands_seg") and "dgpu" in k and d.get("status") == "OK"})
    verdict = {}
    if py_cands and web_cands:
        pk = min(py_cands, key=lambda c: py_cands[c][0])
        wk = min(web_cands, key=lambda c: web_cands[c][0])
        P, W = py_cands[pk][0], web_cands[wk][0]
        threshold = (P + TRANSFER_P95_BUDGET_MS) * 1.10
        raf = web_cands[wk][2].get("mainThreadRaf", {}).get("fps")
        pk, wk = py_cands[pk][1], web_cands[wk][1]
        verdict = {
            "workload": "pose_landmarker_full + hand_landmarker (2 hands) + selfie_segmenter, fixture nasa_meir_full_length.jpg",
            "repeatPolicy": "per configuration, the WORSE p95 of the repeats; then the faster configuration of each path",
            "pythonFastest": pk, "pythonP95Ms": P, "browserFastest": wk, "browserP95Ms": W,
            "transferP95Ms": TRANSFER_P95_BUDGET_MS, "transferSource": "BUDGET (overview § 4 lines 2+3), not measured; B-6 owns the measurement",
            "thresholdMs": round(threshold, 2), "latencyConditionMet": W <= threshold,
            "renderProxyFps": raf, "renderConditionMet": (raf is not None and raf >= 30),
            "renderNote": "proxy only: 2D-canvas draw per rAF on the main thread, not the Three.js renderer (B-4)",
        }
        verdict["overturnToBrowser"] = bool(verdict["latencyConditionMet"] and verdict["renderConditionMet"])
        # sensitivity: transfer cost at which the verdict flips
        verdict["breakEvenTransferP95Ms"] = round(W / 1.10 - P, 2)
        print("\n## ADR-0001 overturn rule\n" + json.dumps(verdict, indent=2))
    eps = {}
    for p in sorted(EVIDENCE.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for e in (d.get("network") or {}).get("nonLoopbackEndpoints", []):
            k = (e["remoteIp"], e["remotePort"])
            eps.setdefault(k, {**e, "runs": []})["runs"].append(p.stem)
        for e in d.get("nonLoopbackRequests", []) or []:
            k = (e["url"], e["method"])
            v = eps.setdefault(k, {"url": e["url"], "method": e["method"], "postBytes": [], "runs": []})
            v["postBytes"].append(e["postBytes"]); v["runs"].append(p.stem)
    endpoints = []
    for v in eps.values():
        v = dict(v)
        v["runs"] = sorted(set(v["runs"]))
        if "postBytes" in v:
            pb = v.pop("postBytes")
            v["requests"] = len(pb); v["postBytesMin"] = min(pb); v["postBytesMax"] = max(pb)
        endpoints.append(v)
    print("\n## Network endpoints\n" + json.dumps(endpoints, indent=1))
    write_result("summary", {"task": "B-1", "overturnRule": verdict, "endpoints": endpoints})


if __name__ == "__main__":
    sys.exit(main())
