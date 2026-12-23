#!/usr/bin/env python3
"""歩数を仮想旅行の進捗に反映する（下書き）。

- settings.yaml / progress.yaml（schema_version: 1）と
  data/<course-id>/course.yaml + checkpoints.csv を読む。
- 集計窓の歩数は次のどちらかで渡す。
  1. 窓方式（通常）:
       --previous-day-final-steps N --today-provisional-steps M
     今回の歩数 = (前日の暦日確定歩数 - 前回の速報歩数) + 当日の速報歩数
     前回の速報歩数は progress.yaml の previous_provisional_steps を使う。
     初回（前回の速報歩数がない）は当日の速報歩数をそのまま使う。
  2. 直接指定（訂正・初回など）: --steps N
- 同じ --window-end で再実行しても二重に進まない（already_processed）。
- 書き込み前に progress.yaml.bak へ控えを取り、一時ファイル経由で置き換える。
- 結果は JSON で標準出力へ出す。報告文はこの JSON と progress.yaml から作る。
- 歩数が負になる等、数字がおかしいときは何も書かずに終了コード2で止まる。
  数字を捏造せず、利用者に確認すること。

依存: PyYAML
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML が必要です: pip install pyyaml")


def fail(message: str) -> "SystemExit":
    print(json.dumps({"status": "error", "message": message}, ensure_ascii=False))
    return SystemExit(2)


def load_yaml(path: Path) -> dict:
    if not path.exists():
        raise fail(f"ファイルが見つかりません: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise fail(f"YAMLの形式が不正です: {path}")
    return data


def check_schema(data: dict, label: str) -> None:
    if data.get("schema_version") != 1:
        raise fail(f"{label} の schema_version が 1 ではありません: {data.get('schema_version')!r}")


def validate_settings(settings: dict, course_id: str) -> tuple[float, float, dict]:
    character = settings.get("character") or {}
    device = settings.get("device") or {}
    report = settings.get("report") or {}
    walking = settings.get("walking") or {}
    missing = []
    if not character.get("name"):
        missing.append("character.name")
    if device.get("os") not in ("iphone", "android"):
        missing.append("device.os (iphone|android)")
    if not device.get("step_source"):
        missing.append("device.step_source")
    if not report.get("time"):
        missing.append("report.time")
    if walking.get("usual_steps_per_day") is None:
        missing.append("walking.usual_steps_per_day")
    if missing:
        raise fail("セットアップが未完了です（必ず聞く項目）: " + ", ".join(missing))

    stride = walking.get("stride_m")
    multiplier = walking.get("multiplier")
    if not isinstance(stride, (int, float)) or stride <= 0:
        raise fail("walking.stride_m は正の数にしてください")
    if not isinstance(multiplier, (int, float)) or multiplier <= 0:
        raise fail("walking.multiplier は正の数にしてください")

    courses = settings.get("courses") or []
    entry = next((c for c in courses if isinstance(c, dict) and c.get("id") == course_id), None)
    if entry is None:
        raise fail(f"settings.yaml にコース {course_id} がありません")
    if entry.get("status") != "active":
        raise fail(f"コース {course_id} は有効（active）ではありません: {entry.get('status')!r}")
    return float(stride), float(multiplier), entry


def load_course(course_dir: Path, course_id: str) -> tuple[dict, list[dict]]:
    meta = load_yaml(course_dir / "course.yaml")
    if meta.get("id") != course_id:
        raise fail(f"course.yaml の id が {course_id} と一致しません")
    total = meta.get("total_km")
    if not isinstance(total, (int, float)) or total <= 0:
        raise fail("course.yaml の total_km は正の数にしてください")
    csv_path = course_dir / "checkpoints.csv"
    if not csv_path.exists():
        raise fail(f"ファイルが見つかりません: {csv_path}")
    checkpoints = []
    with csv_path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            try:
                checkpoints.append(
                    {
                        "seq": int(row["seq"]),
                        "name": (row["name"] or "").strip(),
                        "cumulative_km": float(row["cumulative_km"]),
                    }
                )
            except (KeyError, TypeError, ValueError):
                raise fail(f"checkpoints.csv の行が不正です: {row!r}")
    if len(checkpoints) < 2:
        raise fail("checkpoints.csv には2件以上のチェックポイントが必要です")
    checkpoints.sort(key=lambda c: c["seq"])
    return meta, checkpoints


def main() -> int:
    parser = argparse.ArgumentParser(description="歩数を仮想旅行の進捗に反映する")
    parser.add_argument("--settings", default="settings.yaml")
    parser.add_argument("--progress", default="progress.yaml")
    parser.add_argument("--course-dir", required=True, help="data/<course-id> フォルダ")
    parser.add_argument("--course-id", required=True)
    parser.add_argument("--date", required=True, help="報告日 YYYY-MM-DD")
    parser.add_argument("--window-end", required=True, help="集計窓の終端（ISO 8601）")
    parser.add_argument("--steps", type=int, help="今回の歩数を直接指定する")
    parser.add_argument("--previous-day-final-steps", type=int, help="前日の暦日確定歩数")
    parser.add_argument("--today-provisional-steps", type=int, help="当日の速報歩数")
    parser.add_argument("--image", default="", help="その日の画像ファイルの場所（あれば）")
    parser.add_argument("--dry-run", action="store_true", help="計算だけして書き込まない")
    args = parser.parse_args()

    direct = args.steps is not None
    window = args.previous_day_final_steps is not None or args.today_provisional_steps is not None
    if direct == window:
        raise fail("--steps か、窓方式の2項目（--previous-day-final-steps と --today-provisional-steps）のどちらか一方を指定してください")
    if window and (args.previous_day_final_steps is None or args.today_provisional_steps is None):
        raise fail("窓方式では --previous-day-final-steps と --today-provisional-steps の両方が必要です")

    settings_path = Path(args.settings)
    progress_path = Path(args.progress)
    settings = load_yaml(settings_path)
    progress = load_yaml(progress_path)
    check_schema(settings, "settings.yaml")
    check_schema(progress, "progress.yaml")
    stride_m, multiplier, course_entry = validate_settings(settings, args.course_id)
    meta, checkpoints = load_course(Path(args.course_dir), args.course_id)
    total_km = float(meta["total_km"])

    start_name = str(course_entry.get("start_checkpoint") or "").strip()
    start_checkpoint = next((c for c in checkpoints if c["name"] == start_name), checkpoints[0]) if start_name else checkpoints[0]
    if start_name and start_checkpoint["name"] != start_name:
        raise fail(f"start_checkpoint が見つかりません: {start_name}")
    start_km = start_checkpoint["cumulative_km"]
    next_after_start = next((c for c in checkpoints if c["cumulative_km"] > start_km), None)

    courses = progress.setdefault("courses", {})
    state = courses.setdefault(
        args.course_id,
        {
            "day": 0,
            "cumulative_km": start_km,
            "current_checkpoint": start_checkpoint["name"],
            "next_checkpoint": next_after_start["name"] if next_after_start else "",
            "km_to_next_checkpoint": round(next_after_start["cumulative_km"] - start_km, 2) if next_after_start else None,
            "last_window_end": "",
            "previous_provisional_steps": None,
            "finished": False,
            "finished_date": "",
            "history": [],
        },
    )

    last_window_end = state.get("last_window_end") or ""
    if last_window_end and args.window_end <= last_window_end:
        status = "already_processed" if args.window_end == last_window_end else "error"
        message = (
            "この集計窓は処理済みです。二重に進めません。"
            if status == "already_processed"
            else f"集計窓が前回（{last_window_end}）より古いため止めました。"
        )
        print(json.dumps({"status": status, "message": message}, ensure_ascii=False))
        return 0 if status == "already_processed" else 2

    if state.get("finished"):
        print(json.dumps({"status": "already_finished", "message": "このコースはゴール済みです。"}, ensure_ascii=False))
        return 0

    if direct:
        steps = args.steps
        # 速報歩数が渡されなければ前回の値を残す（翌日の窓計算を壊さない）
        provisional = state.get("previous_provisional_steps")
    else:
        provisional = args.today_provisional_steps
        previous_provisional = state.get("previous_provisional_steps")
        if previous_provisional is None:
            steps = provisional
        else:
            steps = (args.previous_day_final_steps - int(previous_provisional)) + provisional
    if steps < 0:
        raise fail(
            f"今回の歩数が負になりました（{steps}歩）。前日の確定歩数・速報歩数の訂正幅が大きい可能性があります。"
            "数字を確認してから、必要なら --steps で訂正値を指定してください。"
        )

    old_km = float(state.get("cumulative_km") or 0.0)
    real_km = round(steps * stride_m / 1000, 2)
    virtual_km_raw = round(steps * stride_m * multiplier / 1000, 2)
    new_km = round(min(old_km + virtual_km_raw, total_km), 2)
    virtual_km = round(new_km - old_km, 2)
    overshoot_km = round(virtual_km_raw - virtual_km, 2)

    passed = [c for c in checkpoints if old_km < c["cumulative_km"] <= new_km]
    reached = [c for c in checkpoints if c["cumulative_km"] <= new_km]
    upcoming = [c for c in checkpoints if c["cumulative_km"] > new_km]
    current = reached[-1]["name"] if reached else ""
    next_cp = upcoming[0] if upcoming else None
    finished = new_km >= total_km

    day = int(state.get("day") or 0) + 1
    note = f"ゴールで{overshoot_km:.2f}km分を切り捨て" if overshoot_km > 0 else ""
    history_entry = {
        "date": args.date,
        "day": day,
        "steps": steps,
        "real_km": real_km,
        "virtual_km": virtual_km,
        "cumulative_km": new_km,
        "checkpoint": passed[-1]["name"] if passed else "",
        "image": args.image,
        "note": note,
    }

    result = {
        "status": "dry_run" if args.dry_run else "advanced",
        "course_id": args.course_id,
        "date": args.date,
        "day": day,
        "steps": steps,
        "real_km": real_km,
        "virtual_km": virtual_km,
        "cumulative_km": new_km,
        "total_km": total_km,
        "progress_percent": round(new_km / total_km * 100, 2) if total_km else None,
        "passed_checkpoints": [c["name"] for c in passed],
        "current_checkpoint": current,
        "next_checkpoint": next_cp["name"] if next_cp else "",
        "km_to_next_checkpoint": round(next_cp["cumulative_km"] - new_km, 2) if next_cp else None,
        "finished": finished,
    }

    if not args.dry_run:
        state.update(
            {
                "day": day,
                "cumulative_km": new_km,
                "current_checkpoint": current,
                "next_checkpoint": result["next_checkpoint"],
                "km_to_next_checkpoint": result["km_to_next_checkpoint"],
                "last_window_end": args.window_end,
                "previous_provisional_steps": provisional,
                "finished": finished,
                "finished_date": args.date if finished else (state.get("finished_date") or ""),
            }
        )
        state.setdefault("history", []).append(history_entry)
        if progress_path.exists():
            shutil.copyfile(progress_path, progress_path.with_suffix(progress_path.suffix + ".bak"))
        tmp_path = progress_path.with_suffix(progress_path.suffix + ".tmp")
        tmp_path.write_text(
            yaml.safe_dump(progress, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        tmp_path.replace(progress_path)

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
