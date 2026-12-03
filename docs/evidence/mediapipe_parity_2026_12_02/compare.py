"""So landmark giữa hai thư mục npz (cùng video, cùng mốc thời gian) và kết quả nhận diện từ score.py."""
import json, sys
from pathlib import Path
import numpy as np
base, cand = Path(sys.argv[1]), Path(sys.argv[2])
sign = lambda name: "_K" in name or name.startswith("S0")
pres_b = pres_c = n = 0; both = 0; err = []; swapped = 0; missing = []
for f in sorted(base.glob("*.npz")):
    g = cand / f.name
    if not g.exists(): missing.append(f.name); continue
    a, b = np.load(f), np.load(g)
    if not np.array_equal(a["t"], b["t"]): missing.append(f.name + " (khác mốc)"); continue
    xa, xb = a["x"].reshape(-1, 2, 21, 3), b["x"].reshape(-1, 2, 21, 3)
    ha, hb = np.abs(xa).sum((2, 3)) > 0, np.abs(xb).sum((2, 3)) > 0
    if "UNK" not in f.name.upper():
        n += len(ha); pres_b += ha.any(1).sum(); pres_c += hb.any(1).sum()
    m = ha & hb; both += m.sum()
    if m.any(): err.append(np.sqrt(((xa[m][..., :2] - xb[m][..., :2]) ** 2).sum(-1)).ravel())
    swapped += ((ha[:, 0] & hb[:, 1] & ~ha[:, 1] & ~hb[:, 0]) | (ha[:, 1] & hb[:, 0] & ~ha[:, 0] & ~hb[:, 1])).sum()
e = np.concatenate(err) if err else np.zeros(1)
out = {"sign_frames": int(n), "hand_rate_base_pct": round(100 * pres_b / n, 3), "hand_rate_cand_pct": round(100 * pres_c / n, 3),
       "hand_rate_diff_pp": round(100 * (pres_c - pres_b) / n, 3), "hands_both": int(both),
       "xy_err_median": float(np.median(e)), "xy_err_p95": float(np.percentile(e, 95)), "xy_err_max": float(e.max()),
       "lr_swapped_frames": int(swapped), "missing": missing[:5], "n_missing": len(missing)}
if len(sys.argv) > 4:
    rb, rc = json.load(open(sys.argv[3]))["per_video"], json.load(open(sys.argv[4]))["per_video"]
    changed = sorted(k for k in rb if rb[k] != rc.get(k))
    out["recognition_changed"] = len(changed); out["changed_examples"] = [(k, rb[k], rc.get(k)) for k in changed[:12]]
    out["summary_base"] = json.load(open(sys.argv[3]))["summary"]; out["summary_cand"] = json.load(open(sys.argv[4]))["summary"]
print(json.dumps(out, ensure_ascii=False, indent=1))
