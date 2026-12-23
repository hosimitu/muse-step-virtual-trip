# コース追加用フォーマット（下書き）

コースごとに `data/<course-id>/` フォルダを作り、メタ情報YAMLと
チェックポイントCSVの2ファイルを置く。

## メタ情報（course.yaml）

```yaml
id: shinkansen          # フォルダ名と一致させる
name: 新幹線コース
type: linear            # linear（直線）| loop（環状。一周でゴール）
total_km: 2149.6
checkpoint_label: 駅     # 駅 | 宿場 | 札所 など、コースごとの呼び方
source: ""              # 距離データの出典（必須）
license: CC-BY-4.0      # 投稿コースはCC BY 4.0での公開に同意が条件
credit: ""              # 投稿者クレジット（任意）
```

## チェックポイント一覧（checkpoints.csv）

必須列は `seq`（連番）・`name`（名称）・`cumulative_km`（出発点からの累積km）。
`reading`（読み仮名）・`lat`・`lon` は任意。発展版ダッシュボードで地図表示する場合は `lat`・`lon` を入れると現在位置を補間できる。経路の形を細かく表したい場合は、任意で `route_points.csv`（`seq,cumulative_km,lat,lon`）も置ける。座標は出典とライセンスを確認できるものだけを使い、推測で作らない。

```csv
seq,name,cumulative_km
1,<出発点の名称>,0.0
2,<次のチェックポイント>,<累積km>
```

## 検証（scripts/validate_course.py）

- `seq` が1から連番で、重複がない
- `cumulative_km` が単調に増加している
- 最後の `cumulative_km` がメタ情報の `total_km` と一致する
- `source` が空でない

## 投稿の受け付け

利用者が作った新コースはGitHubのIssueテンプレート
（`.github/ISSUE_TEMPLATE/course-submission.yml`）で受け付ける。
記入欄はコース名・チェックポイント一覧・総距離・直線か環状か・距離の出典で、
CC BY 4.0での公開への同意を条件とする。
住所が特定できる個人の散歩コースは投稿しないよう注意書きを入れる。
検証スクリプトを通ったものだけを取り込み、投稿者は `credit` に残す。
