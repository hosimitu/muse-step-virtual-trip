# scripts（下書き）

2026/12/13に、進捗ファイル形式（schema_version: 1）を実際に読み書きできるか
確かめるために作ったスクリプト群。いずれも PyYAML が必要。

## advance.py — 歩数を進捗に反映する

```bash
# 通常（窓方式）: 今回の歩数 = (前日の暦日確定歩数 - 前回の速報歩数) + 当日の速報歩数
python3 scripts/advance.py \
  --settings settings.yaml --progress progress.yaml \
  --course-dir data/shinkansen --course-id shinkansen \
  --date 2026-12-27 --window-end 2026-12-27T20:30:00+09:00 \
  --previous-day-final-steps 8500 --today-provisional-steps 6000

# 訂正・初回など、今回の歩数を直接指定する場合
python3 scripts/advance.py ... --steps 6500
```

- 結果は JSON で出る。報告文はこの JSON と progress.yaml（正本）から作る。
- 同じ `--window-end` で再実行しても二重に進まない。
- 書き込み前に `progress.yaml.bak` へ控えを取る。
- 今回の歩数が負になるなど数字がおかしいときは、何も書かずに止まる。
  数字を捏造せず利用者に確認する（失敗時回復の原則どおり）。
- ゴールを超えた分は切り捨て、日次履歴の note に残す。
- `--dry-run` で計算だけ確認できる。
- セットアップの「必ず聞く」項目が空のままでは開始しない。

## validate_course.py — コースデータを検証する

```bash
python3 scripts/validate_course.py data/shinkansen data/yamanote
```

seq の連番・cumulative_km の単調増加・total_km との一致・出典（source）の
有無などを確かめる。座標（lat/lon）がある場合は座標の出典・ライセンス、
`route_points.csv` がある場合は経路の出典・ライセンスも確かめる。
環状コースは最後に出発点へ戻る同名だけ許す。

## 確認済みの動作（2026/12/13、サンプルコース100kmで実施）

- 窓方式の計算（初回は速報歩数そのまま、2日目以降は確定−前回速報＋当日速報）
- 同じ窓の再実行で二重に進まないこと
- 負の歩数で止まり、ファイルが変わらないこと
- ゴール到達で累積が total_km に止まり、超過分が note に残ること
- 日次履歴（history）への追記と、控え（.bak）の作成

## export_dashboard_data.py — 発展版ダッシュボード用JSONを書き出す

```bash
python3 scripts/export_dashboard_data.py \
  --settings settings.yaml --progress progress.yaml \
  --data-dir data --output dashboard-data.json
```

- 設定・進捗・コースデータを読むだけで、元のファイルは変更しない。
- 出力は表示専用。歩数・累積距離の正本は progress.yaml のまま。
- チェックポイントに座標（lat/lon）がある場合だけ現在位置を補間する。
- 仕様は `docs/advanced-dashboard.md`。
