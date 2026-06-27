# Session Day Allocator

Googleフォーム等のCSV回答から、イベント参加日を **整数計画（ILP）** で公平に自動割り当てする Python ツールです。

## 特徴

- **ILP 一括求解** — Phase 0/1/2 の greedy 処理を廃止し、PuLP で全体最適
- **除外最小化** — 人数枠制約下で参加できない人数を最小化
- **指導密度** — 各日の空き枠を最大化（上限 15/30 名に近い日を避ける）
- **`.env` で汎用化** — 人数枠・CSV列名・イベント名などを環境変数で設定
- **多形式出力** — CSV / テキストサマリ / HTMLレポート

## 必要環境

- Python 3.10+
- [uv](https://docs.astral.sh/uv/)（推奨）

## セットアップ

```bash
git clone <your-repo-url>
cd session-day-allocator
uv sync
cp .env.example .env
# .env を編集してイベント名・人数枠・CSV列名などを設定
```

## 使い方

```bash
uv run allocate-sessions path/to/responses.csv
```

または:

```bash
uv run python allocate_sessions.py path/to/responses.csv
```

オプション:

```bash
uv run allocate-sessions responses.csv --output-dir ./output
uv run allocate-sessions responses.csv --env /path/to/custom.env
```

### サンプル実行

```bash
uv run allocate-sessions examples/sample_responses.csv --output-dir ./output
```

## テスト

```bash
uv run pytest tests/
```

## 出力ファイル

| ファイル | 内容 |
| -------- | ---- |
| `assignment_result.csv` | 個人別の割当結果 |
| `assignment_day_summary.csv` | 日別人数・空き枠 |
| `assignment_summary.txt` | テキストサマリ |
| `assignment_report.html` | レジュメ風 HTML レポート |

出力ファイル名は `.env` の `OUTPUT_*` で変更できます。

## 設定（.env）

`.env.example` を参照してください。主な設定項目:

| 変数 | 説明 | デフォルト |
| ---- | ---- | ---------- |
| `EVENT_NAME` | イベント名（レポート表示） | `イベント` |
| `SMALL_MIN` / `SMALL_MAX` | 小枠の人数範囲 | `10` / `15` |
| `LARGE_MIN` / `LARGE_MAX` | 大枠の人数範囲 | `20` / `30` |
| `TARGET_SMALL` | 小枠の理想人数（レポート表示） | `11` |
| `CSV_COL_*` | CSV 列名 | Google フォーム標準 |

## 割当ルール

### アルゴリズム概要

```mermaid
flowchart TD
    start[CSV読込] --> prep[前処理]
    prep --> prepDetail["無効回答除外 / メール重複は最新採用"]
    prepDetail --> ilp["ILP 一括求解"]

    ilp --> constraints["ハード制約"]
    constraints --> c1["各参加者: 割当1日 または 除外"]
    constraints --> c2["参加可能日のみ割当可"]
    constraints --> c3["各日: 10〜15名（小枠）または 20〜30名（大枠）"]

    ilp --> objective["目的関数（2項）"]
    objective --> o1["① 除外人数を最小化"]
    objective --> o2["② 各日の空き枠を最大化（指導密度）"]

    ilp --> tiebreak["除外 tie-break: タイムスタンプが遅い回答者を優先"]
    tiebreak --> out[検証 → CSV / HTML 出力]
```

### ハード制約（全日程一律）

- 各参加者: **割当 1 日** または **除外**
- 参加可能日以外への割当禁止
- 各日の人数: **10〜15 名**（小枠）または **20〜30 名**（大枠）
- 16〜19 名などの禁止ゾーンは不可

単日 16 名・1 日のみ参加可の場合、小枠上限 15 により **除外 1 名** となるのは特例ではなく、上記ルールの帰結です。

### 目的関数

```
minimize  1000 × (除外人数)  +  Σ (上限 − count[d])
```

除外の tie-break（先着順の逆: 遅い回答者を除外）は、同コスト解が複数ある場合の求解後処理です。

HTML レポート（`assignment_report.html`）には、設定値を反映した**フローチャート**も含まれます。

## CSV 形式

Google フォームの回答 CSV（UTF-8 BOM）を想定しています。列名は `.env` で変更可能です。

必須列:

- タイムスタンプ
- メールアドレス（重複時は最新回答を採用）
- 参加可能日（カンマ区切り）
- 解答無効化（`TRUE` の行は除外）

## 個人データについて

**回答 CSV（メールアドレス等）はリポジトリに含めないでください。**

`.gitignore` で `examples/` 以外の CSV を除外しています。

## ライセンス

MIT License — 自由に利用・改変・公開できます。詳細は [LICENSE](LICENSE) を参照してください。
