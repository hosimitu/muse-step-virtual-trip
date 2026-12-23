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

## 地図表示

地図表示は、Museの組み込み地図機能を使う。使えない場合は路線図風表示に落とす。コースデータ側に地図の実装や地図タイルを持たせる必要はない。

- チェックポイント座標（`lat`/`lon`）があり、組み込み地図機能が使える場合は、地図上に経路・到達済み区間・現在位置・次のチェックポイントを表示する。現在位置は、現在区間の両端に座標がある場合だけ距離比で補間する。
- 座標がないコース、座標が欠けた区間、組み込み地図機能が使えない場合、または地図を読み込めない場合は、チェックポイントを順に並べた路線図風表示にする。座標なしでもコース自体は有効で、距離とチェックポイントの進行には影響しない。座標を推測で作らない。
- 帰属表示は二層にする。地図そのものの帰属は組み込み地図機能側の表示に任せ、それに加えて座標・経路データの出典とライセンス（`coordinate_source` / `coordinate_license` / `coordinate_credit`、`route_source` / `route_license` / `route_credit`）をアプリ側で表示する。出典・ライセンスが空欄の座標・経路データは使わず、路線図風表示にする。
- 経路形状点（`route_points.csv`）がある場合はチェックポイント間より実際の経路に近い線を表示できる。ない場合はチェックポイントを順に結び、経路が概略であることを表示する。
- 詳細は `docs/advanced-dashboard.md` の「地図または路線図」を参照する。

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
CC BY 4.0での公開への同意を条件とする。チェックポイント座標や経路形状点を
含める場合は、座標・経路の出典、ライセンス、必要な帰属文も記入欄で求める。
座標は任意で、座標なしのコースは発展版ダッシュボードで路線図風表示になる。
住所が特定できる個人の散歩コースは投稿しないよう注意書きを入れる。
検証スクリプトを通ったものだけを取り込み、投稿者は `credit` に残す。
