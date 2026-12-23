#!/usr/bin/env python3
"""発展版ダッシュボード用の表示データを JSON で書き出す。

設定・進捗・コースデータを読むだけで、元のファイルは変更しない。
ダッシュボードはこの JSON を表示に使い、歩数や累積距離の正本にはしない。
正本は progress.yaml であり、表示側で数字を作り直さない。

使い方:
    python3 scripts/export_dashboard_data.py \
        --settings settings.yaml \
        --progress progress.yaml \
        --data-dir data \
        --output dashboard-data.json

依存: PyYAML
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from statistics import mean
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML が必要です: pip install pyyaml")


def fail(message: str) -> "SystemExit":
    print(json.dumps({"status": "error", "message": message}, ensure_ascii=False))
    return SystemExit(2)


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise fail(f"ファイルが見つかりません: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise fail(f"YAMLの形式が不正です: {path}")
    return data


def check_schema(data: dict[str, Any], label: str) -> None:
    if data.get("schema_version") != 1:
        raise fail(f"{label} の schema_version が 1 ではありません: {data.get('schema_version')!r}")


def as_float(value: Any, default: float = 0.0) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else default


def optional_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def load_course(data_dir: Path, course_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    course_dir = data_dir / course_id
    meta = load_yaml(course_dir / "course.yaml")
    if meta.get("id") != course_id:
        raise fail(f"course.yaml の id が {course_id} と一致しません")
    total_km = as_float(meta.get("total_km"))
    if total_km <= 0:
        raise fail(f"{course_id}: course.yaml の total_km は正の数にしてください")

    csv_path = course_dir / "checkpoints.csv"
    if not csv_path.exists():
        raise fail(f"ファイルが見つかりません: {csv_path}")
    checkpoints: list[dict[str, Any]] = []
    with csv_path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            try:
                checkpoint = {
                    "seq": int(row["seq"]),
                    "name": (row["name"] or "").strip(),
                    "reading": (row.get("reading") or "").strip(),
                    "cumulativeKm": float(row["cumulative_km"]),
                    "lat": optional_float(row.get("lat")),
                    "lon": optional_float(row.get("lon")),
                }
            except (KeyError, TypeError, ValueError):
                raise fail(f"{course_id}: checkpoints.csv の行が不正です: {row!r}")
            if not checkpoint["name"]:
                raise fail(f"{course_id}: チェックポイント名が空です: {row!r}")
            checkpoints.append(checkpoint)
    if len(checkpoints) < 2:
        raise fail(f"{course_id}: チェックポイントは2件以上必要です")
    checkpoints.sort(key=lambda c: c["seq"])
    return meta, checkpoints


def interpolate_position(
    checkpoints: list[dict[str, Any]], cumulative_km: float
) -> dict[str, float] | None:
    """座標を持つ前後のチェックポイント間を距離比で補間する。"""
    located = [c for c in checkpoints if c["lat"] is not None and c["lon"] is not None]
    if not located:
        return None
    if cumulative_km <= located[0]["cumulativeKm"]:
        return {"lat": located[0]["lat"], "lon": located[0]["lon"]}
    if cumulative_km >= located[-1]["cumulativeKm"]:
        return {"lat": located[-1]["lat"], "lon": located[-1]["lon"]}
    for before, after in zip(located, located[1:]):
        if before["cumulativeKm"] <= cumulative_km <= after["cumulativeKm"]:
            span = after["cumulativeKm"] - before["cumulativeKm"]
            ratio = 0.0 if span == 0 else (cumulative_km - before["cumulativeKm"]) / span
            return {
                "lat": round(before["lat"] + (after["lat"] - before["lat"]) * ratio, 6),
                "lon": round(before["lon"] + (after["lon"] - before["lon"]) * ratio, 6),
            }
    return None


def load_route_points(data_dir: Path, course_id: str) -> list[dict[str, Any]]:
    """任意の route_points.csv（seq,cumulative_km,lat,lon）を読む。"""
    path = data_dir / course_id / "route_points.csv"
    if not path.exists():
        return []
    points = []
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            lat = optional_float(row.get("lat"))
            lon = optional_float(row.get("lon"))
            cumulative = optional_float(row.get("cumulative_km"))
            if lat is None or lon is None or cumulative is None:
                continue
            points.append({"cumulativeKm": cumulative, "lat": lat, "lon": lon})
    return sorted(points, key=lambda point: point["cumulativeKm"])


def normalize_spots(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    spots = []
    for item in value:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        spots.append(
            {
                "category": str(item.get("category") or ""),
                "name": str(item["name"]),
                "area": str(item.get("area") or ""),
                "description": str(item.get("description") or ""),
                "imageUrl": str(item.get("image_url") or item.get("imageUrl") or ""),
                "infoUrl": str(item.get("info_url") or item.get("infoUrl") or ""),
                "source": str(item.get("source") or ""),
                "license": str(item.get("license") or ""),
            }
        )
    return spots[:3]


def normalize_history(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    history = []
    for item in value:
        if not isinstance(item, dict):
            continue
        images = item.get("images") if isinstance(item.get("images"), list) else []
        image = str(item.get("image") or "")
        if image and image not in images:
            images = [image, *images]
        history.append(
            {
                "date": str(item.get("date") or ""),
                "day": int(item["day"]) if isinstance(item.get("day"), int) else None,
                "steps": int(item["steps"]) if isinstance(item.get("steps"), int) else None,
                "realKm": optional_float(item.get("real_km")),
                "virtualKm": optional_float(item.get("virtual_km")),
                "cumulativeKm": optional_float(item.get("cumulative_km")),
                "checkpoint": str(item.get("checkpoint") or ""),
                "journal": str(item.get("journal") or ""),
                "images": [str(path) for path in images if path],
                "spots": normalize_spots(item.get("spots")),
                "note": str(item.get("note") or ""),
            }
        )
    return history


def estimate(history: list[dict[str, Any]], remaining_km: float) -> dict[str, Any]:
    distances = [h["virtualKm"] for h in history if h["virtualKm"] is not None and h["virtualKm"] > 0]
    result: dict[str, Any] = {
        "recent7AverageVirtualKm": round(mean(distances[-7:]), 2) if distances else None,
        "recent28AverageVirtualKm": round(mean(distances[-28:]), 2) if distances else None,
        "estimatedDaysAtRecent7Average": None,
    }
    average = result["recent7AverageVirtualKm"]
    if average and remaining_km > 0:
        result["estimatedDaysAtRecent7Average"] = math.ceil(remaining_km / average)
    elif remaining_km <= 0:
        result["estimatedDaysAtRecent7Average"] = 0
    return result


def build_dashboard(settings: dict[str, Any], progress: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    check_schema(settings, "settings.yaml")
    check_schema(progress, "progress.yaml")
    progress_courses = progress.get("courses") or {}
    if not isinstance(progress_courses, dict):
        raise fail("progress.yaml の courses が不正です")

    configured = settings.get("courses") or []
    if not isinstance(configured, list) or not configured:
        raise fail("settings.yaml にコースがありません")

    courses = []
    for entry in configured:
        if not isinstance(entry, dict) or not entry.get("id"):
            raise fail(f"settings.yaml のコース項目が不正です: {entry!r}")
        course_id = str(entry["id"])
        meta, checkpoints = load_course(data_dir, course_id)
        state = progress_courses.get(course_id) or {}
        if not isinstance(state, dict):
            raise fail(f"progress.yaml の {course_id} が不正です")
        total_km = as_float(meta.get("total_km"))
        cumulative_km = min(max(as_float(state.get("cumulative_km")), 0.0), total_km)
        history = normalize_history(state.get("history"))
        reached = [c for c in checkpoints if c["cumulativeKm"] <= cumulative_km]
        upcoming = [c for c in checkpoints if c["cumulativeKm"] > cumulative_km]
        current = reached[-1] if reached else None
        next_checkpoint = upcoming[0] if upcoming else None
        for checkpoint in checkpoints:
            if next_checkpoint and checkpoint["seq"] == next_checkpoint["seq"]:
                checkpoint["status"] = "next"
            elif checkpoint["cumulativeKm"] <= cumulative_km:
                checkpoint["status"] = "reached"
            else:
                checkpoint["status"] = "upcoming"
        remaining_km = round(total_km - cumulative_km, 2)
        courses.append(
            {
                "id": course_id,
                "name": str(meta.get("name") or course_id),
                "type": str(meta.get("type") or "linear"),
                "status": str(entry.get("status") or "active"),
                "checkpointLabel": str(meta.get("checkpoint_label") or "チェックポイント"),
                "source": str(meta.get("source") or ""),
                "license": str(meta.get("license") or ""),
                "credit": str(meta.get("credit") or ""),
                "day": int(state["day"]) if isinstance(state.get("day"), int) else len(history),
                "cumulativeKm": round(cumulative_km, 2),
                "totalKm": total_km,
                "remainingKm": remaining_km,
                "progressPercent": round(cumulative_km / total_km * 100, 2),
                "currentCheckpoint": current["name"] if current else "",
                "nextCheckpoint": next_checkpoint["name"] if next_checkpoint else "",
                "kmToNextCheckpoint": (
                    round(next_checkpoint["cumulativeKm"] - cumulative_km, 2)
                    if next_checkpoint
                    else None
                ),
                "finished": bool(state.get("finished")) or cumulative_km >= total_km,
                "finishedDate": str(state.get("finished_date") or ""),
                "recordDays": len(history),
                "totalSteps": sum(h["steps"] or 0 for h in history),
                "routePoints": load_route_points(data_dir, course_id),
                "position": interpolate_position(checkpoints, cumulative_km),
                "checkpoints": checkpoints,
                "history": history,
                "estimate": estimate(history, remaining_km),
            }
        )

    character = settings.get("character") or {}
    dashboard = settings.get("dashboard") or {}
    active = next((c for c in courses if c["status"] == "active"), courses[0])
    return {
        "schemaVersion": 1,
        "kind": "step-linked-virtual-trip-dashboard",
        "character": {"name": str(character.get("name") or "")},
        "dashboardStyle": str(dashboard.get("style") or "simple"),
        "activeCourseId": active["id"],
        "courses": courses,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="発展版ダッシュボード用JSONを書き出す")
    parser.add_argument("--settings", default="settings.yaml")
    parser.add_argument("--progress", default="progress.yaml")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--output", help="出力先。省略時は標準出力")
    args = parser.parse_args()

    dashboard = build_dashboard(
        load_yaml(Path(args.settings)),
        load_yaml(Path(args.progress)),
        Path(args.data_dir),
    )
    text = json.dumps(dashboard, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
        print(json.dumps({"status": "written", "output": str(output)}, ensure_ascii=False))
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
