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
coordinate_source: ""   # 座標の出典（lat/lon がある場合は必須）
coordinate_license: ""  # 座標のライセンス（lat/lon がある場合は必須。例: CC0-1.0 / CC-BY-4.0 / ODbL-1.0）
coordinate_credit: ""   # 画面に表示する帰属文（必要な場合）
route_source: ""        # route_points.csv の出典（ある場合は必須）
route_license: ""       # route_points.csv のライセンス（ある場合は必須）
route_credit: ""        # 画面に表示する帰属文（必要な場合）
```

## チェックポイント一覧（checkpoints.csv）

必須列は `seq`（連番）・`name`（名称）・`cumulative_km`（出発点からの累積km）。
`reading`（読み仮名）・`lat`・`lon` は任意。`lat` と `lon` は両方入れるか両方空にし、WGS84の十進度で書く。発展版ダッシュボードでは、現在区間の両端に座標がある場合だけ現在位置を補間する。経路の形を細かく表したい場合は、任意で `route_points.csv`（`seq,cumulative_km,lat,lon`）も置ける。座標は出典とライセンスを確認できるものだけを使い、推測で作らない。座標や経路形状点を入れる場合は、`course.yaml` の `coordinate_source` / `coordinate_license`、または `route_source` / `route_license` が必須で、帰属表示が必要なライセンスでは `coordinate_credit` / `route_credit` に画面表示文を入れる。

座標データのライセンスは、距離データの `license` と分けて扱う。たとえばCC0の座標、CC BY 4.0の座標、ODbLの座標を同じコースに入れる場合は、出典ごとに条件を確認し、最も厳しい帰属・継承条件を画面とリポジトリの両方で守る。ODbLの座標を再配布する場合は、派生データベースとしての継承条件が及ぶ範囲を確認し、CC BY 4.0と一括りにしない。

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
- `lat`・`lon` は両方あるか両方空で、範囲内である
- 座標がある場合は `coordinate_source` と `coordinate_license` が空でない
- `route_points.csv` がある場合は列・座標範囲・累積距離の単調増加と、`route_source` / `route_license` が空でない

## 投稿の受け付け

利用者が作った新コースはGitHubのIssueテンプレート
（`.github/ISSUE_TEMPLATE/course-submission.yml`）で受け付ける。
記入欄はコース名・チェックポイント一覧・総距離・直線か環状か・距離の出典で、
CC BY 4.0での公開への同意を条件とする。
住所が特定できる個人の散歩コースは投稿しないよう注意書きを入れる。
検証スクリプトを通ったものだけを取り込み、投稿者は `credit` に残す。
