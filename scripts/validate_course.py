#!/usr/bin/env python3
"""コースデータ（course.yaml + checkpoints.csv）を検証する（下書き）。

使い方: python3 scripts/validate_course.py data/<course-id> [data/<course-id> ...]
問題があれば1行ずつ表示して終了コード1、なければ OK と表示して0。
依存: PyYAML
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML が必要です: pip install pyyaml")


def validate(course_dir: Path) -> list[str]:
    errors: list[str] = []
    meta_path = course_dir / "course.yaml"
    csv_path = course_dir / "checkpoints.csv"
    if not meta_path.exists():
        return [f"{course_dir}: course.yaml がありません"]
    if not csv_path.exists():
        return [f"{course_dir}: checkpoints.csv がありません"]

    meta = yaml.safe_load(meta_path.read_text(encoding="utf-8")) or {}
    if meta.get("id") != course_dir.name:
        errors.append(f"id がフォルダ名と一致しません: {meta.get('id')!r} != {course_dir.name!r}")
    if not meta.get("name"):
        errors.append("name が空です")
    if meta.get("type") not in ("linear", "loop"):
        errors.append(f"type は linear か loop にしてください: {meta.get('type')!r}")
    total = meta.get("total_km")
    if not isinstance(total, (int, float)) or total <= 0:
        errors.append("total_km は正の数にしてください")
        total = None
    if not (meta.get("source") or "").strip():
        errors.append("source（距離データの出典）が空です")

    rows: list[tuple[int, str, float]] = []
    coordinate_rows = 0
    route_coordinate_rows = 0
    with csv_path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for field in ("seq", "name", "cumulative_km"):
            if field not in (reader.fieldnames or []):
                errors.append(f"checkpoints.csv に {field} 列がありません")
        if errors:
            return errors
        for line_no, row in enumerate(reader, start=2):
            try:
                rows.append((int(row["seq"]), (row["name"] or "").strip(), float(row["cumulative_km"])))
                lat_text = (row.get("lat") or "").strip()
                lon_text = (row.get("lon") or "").strip()
                if bool(lat_text) != bool(lon_text):
                    errors.append(f"checkpoints.csv {line_no}行目: lat と lon は両方入れるか両方空にしてください")
                elif lat_text:
                    lat, lon = float(lat_text), float(lon_text)
                    coordinate_rows += 1
                    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                        errors.append(f"checkpoints.csv {line_no}行目: 座標が範囲外です")
            except (TypeError, ValueError):
                errors.append(f"checkpoints.csv {line_no}行目が不正です: {row!r}")
    if len(rows) < 2:
        errors.append("チェックポイントが2件未満です")
        return errors

    if [r[0] for r in rows] != list(range(1, len(rows) + 1)):
        errors.append("seq が1から連番になっていません")
    if rows[0][2] != 0.0:
        errors.append(f"出発点の cumulative_km は 0.0 にしてください: {rows[0][2]}")
    for (seq, name, km), (_, prev_name, prev_km) in zip(rows[1:], rows):
        if not name:
            errors.append(f"seq {seq}: name が空です")
        if km <= prev_km:
            errors.append(f"seq {seq} ({name}): cumulative_km が単調に増加していません（{prev_km} -> {km}）")
    names = [r[1] for r in rows]
    # 環状コースは最後に出発点へ戻るため、先頭と末尾の同名だけ許す
    body = names[:-1] if meta.get("type") == "loop" and names[0] == names[-1] else names
    duplicates = sorted({n for n in body if body.count(n) > 1})
    if duplicates:
        errors.append(f"チェックポイント名が重複しています: {', '.join(duplicates)}")
    if total is not None and abs(rows[-1][2] - float(total)) > 0.05:
        errors.append(f"最後の cumulative_km（{rows[-1][2]}）が total_km（{total}）と一致しません")
    if coordinate_rows:
        for field in ("coordinate_source", "coordinate_license"):
            if not (meta.get(field) or "").strip():
                errors.append(f"座標がある場合は {field} が必要です")
    route_path = course_dir / "route_points.csv"
    if route_path.exists():
        with route_path.open(encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for field in ("seq", "cumulative_km", "lat", "lon"):
                if field not in (reader.fieldnames or []):
                    errors.append(f"route_points.csv に {field} 列がありません")
            if not errors:
                previous_km = None
                for line_no, row in enumerate(reader, start=2):
                    try:
                        km, lat, lon = float(row["cumulative_km"]), float(row["lat"]), float(row["lon"])
                        route_coordinate_rows += 1
                        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                            errors.append(f"route_points.csv {line_no}行目: 座標が範囲外です")
                        if previous_km is not None and km <= previous_km:
                            errors.append(f"route_points.csv {line_no}行目: cumulative_km が単調に増加していません")
                        previous_km = km
                    except (TypeError, ValueError):
                        errors.append(f"route_points.csv {line_no}行目が不正です: {row!r}")
        if route_coordinate_rows:
            for field in ("route_source", "route_license"):
                if not (meta.get(field) or "").strip():
                    errors.append(f"route_points.csv がある場合は {field} が必要です")
    return [f"{course_dir}: {e}" for e in errors]


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__.strip())
        return 2
    all_errors: list[str] = []
    for arg in argv:
        all_errors.extend(validate(Path(arg)))
    if all_errors:
        print("\n".join(all_errors))
        return 1
    print("OK: " + ", ".join(argv))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
