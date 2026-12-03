"""Replay whole clips through the REAL server code with person-held-out V11 fold models. Read-only.

Variant: lead-in without hands; also real MediaPipe output from padded 640x480 JPEGs (pad_landmarks).
Modes: decoder7/decoder10 = our RollingDecoder on the published thinned streams (must give 279/280).
srv10/20/30 = full RollingRecognizer, camera rate 10/20/30, simulated 4:3 input (converted back by the server).
raw43_30 = same as srv30 with the 4:3 conversion switched off.
Clips are development clips the decoder was tuned on. No parameter is chosen here.
"""
import collections
import json
import sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor

sys.dont_write_bytecode = True
MAIN = "D:/Projects/deaf_connnect_viet_nam/main/"
sys.path[:0] = [MAIN + "DeafConnect/AI_edge/vsl", MAIN + "DeafConnect", MAIN + "DeafConnect/jetson"]
import numpy as np

LM = sys.argv[1]
SHAPE = (640, 480) if len(sys.argv) > 3 and sys.argv[3] == "portrait" else (480, 640)  # (cao, rộng)
K = .421875


def job(fold):
    import torch
    torch.set_num_threads(1)
    import k12_demo_replay as r
    import server.recognition.rolling_recognizer as rr
    import server.recognition.rolling_decoder as rd
    if not getattr(rd.RollingDecoder, "_recording", False):
        orig_ws, orig_reset = rd.RollingDecoder._window_scores, rd.RollingDecoder.reset
        def ws(self, now):
            sc = orig_ws(self, now)
            self.__dict__.setdefault("events", []).append(("t", now, [(l, np.asarray(p, np.float32), h) for l, p, h in sc]))
            return sc
        def reset(self):
            orig_reset(self)
            self.__dict__.setdefault("events", []).append(("r",))
        rd.RollingDecoder._window_scores, rd.RollingDecoder.reset, rd.RollingDecoder._recording = ws, reset, True
    from server.recognition.hand_policy import canonical, mirror, two_handed
    from server.recognition.rolling_decoder import RollingDecoder

    ck = torch.load(r.OUT / f"checkpoints/loose__41__{fold}.pt", map_location="cpu", weights_only=True)
    model = r.v.k.new_model()
    model.load_state_dict(ck["state_dict"])
    model.eval()

    def run(x):
        with torch.no_grad():
            return torch.softmax(model(torch.from_numpy(np.ascontiguousarray(x[None], np.float32))), 1).numpy()[0]

    class Model:
        labels, rolling, composes = tuple(r.C), True, True

        @staticmethod
        def probabilities(x):
            x = canonical(x)
            p = run(x)
            if two_handed(x):
                q = run(mirror(x))
                if q[:12].max() > p[:12].max():
                    return q
            return p

    class Landmarks:
        def __init__(self, table):
            self.track = lambda jpeg, at: table[at]
            self.shape = SHAPE

    convert = rr.to_training_view
    meta, _ = r.v.dataset(fold)
    val = r.v.fold_groups(fold)[1]
    rows = [m for m in meta if m["kind"] in ("sign", "whole") and m["group"] in val]
    out = []
    for k, m in enumerate(rows):
        t0, p0, s0 = r.v.dense(m["id"])
        flat = (p0 * s0[:, :, None, None]).reshape(len(t0), 126).astype(np.float32)
        wide = flat.reshape(-1, 2, 21, 3).copy()
        for h in (0, 1):
            seen = s0[:, h].astype(bool)
            wide[seen, h, :, 0] = (wide[seen, h, :, 0] - .5) * K + .5
            wide[seen, h, :, 2] *= K
        wide = wide.reshape(-1, 126)
        for mode, hz in (("mp15", 15), ("mp30", 30)):
            if "mp" in mode:
                z = np.load(Path(LM) / (m["id"] + ".npz"))
                tt, src = z["t"] / 1000, z["x"]
            else:
                tt, src = t0, wide
            start = tt[0] + np.random.default_rng([7, k]).random() / hz
            ix = np.unique(np.abs(tt[None] - np.arange(start, tt[-1], 1 / hz)[:, None]).argmin(1))
            flagged = False
            if mode.startswith("decoder"):
                d = RollingDecoder(Model.probabilities, Model.labels)
                labels = [s.label for i in ix for s in d.add(float(t0[i]), flat[i])] + [s.label for s in d.finish()]
            else:
                rr.to_training_view = (lambda x, w, h: x) if mode.startswith("raw") else convert
                table = {int(round(tt[i] * 1000)) + 1000: src[i] for i in ix}
                first = min(table)
                for n in range(1, hz // 2 + 1):  # half a second with nobody in view
                    table[first - round(n * 1000 / hz)] = np.zeros(126, np.float32)
                # The robot stream keeps running: one second of frames without hands follows each clip.
                last = max(table)
                for n in range(1, 2 * hz + 1):
                    table[last + round(n * 1000 / hz)] = np.zeros(126, np.float32)
                rec = rr.RollingRecognizer(Landmarks(table), Model)
                labels = []
                for at in sorted(table):
                    o = rec.process(b"", at)
                    labels += [o.label] if o else []
                    flagged |= any(g.signing for g in rec.take_rejections())
            out.append((mode, m["label"], labels, bool(flagged), m["id"], fold, rec._decoder.__dict__.get("events", [])))
    return out


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool:
        rows = [x for part in pool.map(job, ["S01", "S02", "S03", "S04", "S05"]) for x in part]
    res = {}
    import pickle
    pickle.dump(rows, open(sys.argv[2].replace(".json", ".pkl"), "wb"))
    for mode, label, labels, flagged, *_ in rows:
        c = res.setdefault(mode, collections.Counter())
        if label == "UNKNOWN":
            c["unk"] += 1
            c["unk_out"] += bool(labels)
        else:
            exact = labels == [label]
            c["n"] += 1
            c["exact"] += exact
            c["none"] += not labels
            c["wrong"] += sum(x != label for x in labels)
            c["repeat"] += max(0, labels.count(label) - 1)
            c["exact_flagged"] += exact and flagged
            c["inexact_flagged"] += (not exact) and flagged
            c["exact_" + label] += exact
    for mode, c in res.items():
        print(mode, {k: v for k, v in c.items() if not k.startswith("exact_K")})
        print("   ", {k[6:]: v for k, v in sorted(c.items()) if k.startswith("exact_K")})
    json.dump({"summary": {k: dict(v) for k, v in res.items()}, "per_video": {f"{x[0]}|{x[4]}": x[2] for x in rows}}, open(sys.argv[2], "w"), indent=1)
