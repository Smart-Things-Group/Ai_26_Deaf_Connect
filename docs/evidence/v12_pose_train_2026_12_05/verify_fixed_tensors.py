"""Kiểm tra tensor sau khi sửa lỗi vai (06-12-2026), so với bản lưu trữ trước khi sửa.

- A0 và phần A1 (tay theo vai + cờ tay) phải giống hệt bản cũ: lỗi chỉ làm hỏng toạ độ/cờ vai, không đụng gốc toạ độ,
  nên checkpoint A1 cũ vẫn dùng được.
- Cờ vai và toạ độ vai phải có ở gần như mọi mốc (vai thấy 100% frame ký).
"""
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OLD = HERE / "archive_bug_shoulder_clock_2026_12_06" / "tensors"
report = {}
for fold in ("S01", "S02", "S03", "S04", "S05", "FINAL"):
    with np.load(HERE / "tensors" / (fold + ".npz")) as new, np.load(OLD / (fold + ".npz")) as old:
        a0_same = bool(np.array_equal(new["A0"], old["A0"]))
        a1 = lambda x: np.concatenate([x[:, :, :126], x[:, :, 148:150]], axis=2)  # noqa: E731
        a1_same = bool(np.array_equal(a1(new["A3"]), a1(old["A3"])))
        valid = new["valid"].astype(bool)
        x, y = new["A3"][valid], new["y"][valid]
        flag_new = float((x[:, :, 150] == 1).mean())
        flag_old = float((old["A3"][old["valid"].astype(bool)][:, :, 150] == 1).mean())
        shoulders_zero = float((np.abs(x[:, :, 136:140]).sum(-1) == 0).mean())
        report[fold] = dict(A0_same=a0_same, A1_same=a1_same, shoulder_flag_before=round(flag_old, 4),
                            shoulder_flag_after=round(flag_new, 4), shoulder_coords_zero_after=round(shoulders_zero, 4),
                            finite=bool(np.isfinite(x).all()))
        print(fold, report[fold], flush=True)
        assert a0_same and a1_same and report[fold]["finite"]
        assert flag_new > .99 and shoulders_zero < .01
(HERE / "verify_fixed_tensors.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
print("PASS")
