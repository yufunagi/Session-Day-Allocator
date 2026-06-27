# Session Day Allocator

Googleフォーム等のCSV回答から、イベント参加日を公平に自動割り当てするPythonツールです。

## 特徴

- **単日参加者優先** — 参加可能日が1日のみの方を先に確定割当
- **柔軟性順** — 複数日可の方は選択肢が少ない人から処理
- **指導密度考慮** — 上限（15名/30名）に近い日を避け、空き枠の多い日へ配分
- `**.env` で汎用化** — 人数枠・CSV列名・イベント名などを環境変数で設定
- **多形式出力** — CSV / テキストサマリ / HTMLレポート

## 必要環境

- Python 3.10+

## セットアップ

```bash
git clone <your-repo-url>
cd session-day-allocator
pip install -r requirements.txt
cp .env.example .env
# .env を編集してイベント名・人数枠・CSV列名などを設定
```

## 使い方

```bash
python allocate_sessions.py path/to/responses.csv
```

オプション:

```bash
python allocate_sessions.py responses.csv --output-dir ./output
python allocate_sessions.py responses.csv --env /path/to/custom.env
```

### サンプル実行

```bash
python allocate_sessions.py examples/sample_responses.csv --output-dir ./output
```

## 出力ファイル


| ファイル                         | 内容            |
| ---------------------------- | ------------- |
| `assignment_result.csv`      | 個人別の割当結果      |
| `assignment_day_summary.csv` | 日別人数・空き枠      |
| `assignment_summary.txt`     | テキストサマリ       |
| `assignment_report.html`     | レジュメ風HTMLレポート |


出力ファイル名は `.env` の `OUTPUT_*` で変更できます。

## 設定（.env）

`.env.example` を参照してください。主な設定項目:


| 変数                        | 説明            | デフォルト        |
| ------------------------- | ------------- | ------------ |
| `EVENT_NAME`              | イベント名（レポート表示） | `イベント`       |
| `SMALL_MIN` / `SMALL_MAX` | 小枠の人数範囲       | `10` / `15`  |
| `LARGE_MIN` / `LARGE_MAX` | 大枠の人数範囲       | `20` / `30`  |
| `TARGET_SMALL`            | 小枠の理想人数       | `11`         |
| `OVERFLOW_CHECK_DAY`      | 単日超過チェック対象日   | 空（無効）        |
| `CSV_COL_*`               | CSV列名         | Googleフォーム標準 |


`OVERFLOW_CHECK_DAY` に日付文字列（CSV内と完全一致）を指定すると、その日のみ参加可能な人数が `SMALL_MAX` を超えた場合、最遅回答者を除外します。

## 割当ルール

### アルゴリズム概要

```mermaid
flowchart TD
    start[CSV読込] --> prep[前処理]
    prep --> prepDetail["無効回答除外 / メール重複は最新採用"]
    prepDetail --> classify[単日 / 複数日に分類]

    classify --> phase0{Phase0: 指定日の単日超過?}
    phase0 -->|超過あり| exclude[最遅回答者を除外]
    phase0 -->|OK| phase1
    exclude --> phase1

    phase1["Phase1: 単日参加者を確定"] --> p1["タイムスタンプ昇順 → 唯一の日へ割当"]
    p1 --> phase2

    phase2["Phase2: 複数日参加者を配分"] --> p2sort["選択肢の少ない順 → タイムスタンプ昇順"]
    p2sort --> p2pick["参加可能日から1日を選択"]
    p2pick --> s1["① 有効枠内（10〜15 or 20〜30）"]
    s1 --> s2["② 10名未満の日を最優先"]
    s2 --> s3["③ 空き枠が多い日（上限から離す）"]
    s3 --> s4["④ 理想人数に近い日"]
    s4 --> out[検証 → CSV / HTML 出力]
```



### 優先度（3段階）


| 順位  | 基準       | 説明                           |
| --- | -------- | ---------------------------- |
| 1   | **拘束度**  | 参加可能日が1日のみの人を最優先             |
| 2   | **先着順**  | 同じ拘束度ならタイムスタンプが早い人を優先        |
| 3   | **指導密度** | 複数日の方は空き枠の多い日へ（上限15/30名を避ける） |


### 処理フェーズ

1. **Phase 0** — `OVERFLOW_CHECK_DAY` 設定時、指定日の単日参加者が上限超過なら最遅回答者を除外
2. **Phase 1** — 単日参加者をタイムスタンプ順で確定割当
3. **Phase 2** — 複数日参加者を「選択肢の少なさ → 先着順」で処理し、空き枠の多い日へ配分

HTMLレポート（`assignment_report.html`）には、設定値を反映した**インタラクティブなフローチャート**も含まれます。

## CSV形式

Googleフォームの回答CSV（UTF-8 BOM）を想定しています。列名は `.env` で変更可能です。

必須列:

- タイムスタンプ
- メールアドレス（重複時は最新回答を採用）
- 参加可能日（カンマ区切り）
- 解答無効化（`TRUE` の行は除外）

## 個人データについて

**回答CSV（メールアドレス等）はリポジトリに含めないでください。**

`.gitignore` で `examples/` 以外の CSV を除外しています。

## ライセンス

MIT License — 自由に利用・改変・公開できます。詳細は [LICENSE](LICENSE) を参照してください。