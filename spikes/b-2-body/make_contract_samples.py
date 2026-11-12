"""Write contract-valid sample BodyModel / Measurements JSON for one SYNTHETIC body.

  spikes/b-2-body/.venv/Scripts/python.exe spikes/b-2-body/make_contract_samples.py \
      --accuracy evidence/2026-11-09-b2-body/accuracy.json --out evidence/2026-11-09-b2-body

Uncertainty = RMS error of the synthetic study for condition "typical|kp+sil" and
scale method "user_height_self_report" (a lower bound for real people).
"""
from __future__ import annotations

import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import netguard  # noqa: F401,E402

import argparse  # noqa: E402
import json  # noqa: E402

from body import PHENOTYPES, AnnyBody  # noqa: E402
from contract_out import body_model, measurements, uncertainty_from_accuracy, validate  # noqa: E402
from fit import floor_align  # noqa: E402
from measure import MEASUREMENT_NAMES, largest_component, measure_body  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--accuracy", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    acc = json.loads(pathlib.Path(a.accuracy).read_text(encoding="utf-8"))
    cond, meth = "typical|kp+sil", "user_height_self_report"
    unc = uncertainty_from_accuracy(acc, cond, meth)
    srel = acc["end_to_end"][cond]["scale_relative_error_pct"][meth]
    scale_rel = round(((srel["bias"] ** 2 + srel["sd"] ** 2) ** 0.5) / 100.0, 4)
    ab = AnnyBody()
    b = floor_align(ab.make({k: 0.5 for k in PHENOTYPES}))  # the mean Anny body, synthetic
    m = measure_body(largest_component(b.vertices, b.faces), b.bones, step=0.005)
    mm = {k: m[k] for k in MEASUREMENT_NAMES}
    bm = body_model(b, mm, scale_method="user_height", scale_rel_unc=scale_rel)
    ms = measurements(mm, unc, scale_method="user_height", scale_rel_unc=scale_rel)
    out = pathlib.Path(a.out)
    errs = {"body-model": validate(bm, "body-model.schema.json"), "measurements": validate(ms, "measurements.schema.json")}
    (out / "sample-body-model.synthetic.json").write_text(json.dumps(bm, indent=1), encoding="utf-8")
    (out / "sample-measurements.synthetic.json").write_text(json.dumps(ms, indent=1), encoding="utf-8")
    print(json.dumps({"schema_errors": errs, "condition": cond, "scale_method": meth, "scale_rel_unc": scale_rel}))
    sys.exit(1 if any(errs.values()) else 0)


if __name__ == "__main__":
    main()
