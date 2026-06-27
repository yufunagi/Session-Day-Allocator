"""割当アルゴリズムのフローチャート HTML を生成する。"""

from __future__ import annotations

import html

from config import Config


def render_algorithm_flowchart(cfg: Config) -> str:
    """CSS フローチャート（ILP 1ステップ）。"""
    e = html.escape
    forbidden = f"{cfg.small_max + 1}〜{cfg.large_min - 1}名"

    return f"""
    <div class="flowchart" role="img" aria-label="割当アルゴリズムフローチャート">
      <div class="flow-step start">
        <strong>CSV 読込・前処理</strong>
        <ul>
          <li>無効回答を除外</li>
          <li>同一メールは<strong>最新回答</strong>のみ採用</li>
        </ul>
      </div>
      <div class="flow-arrow" aria-hidden="true">↓</div>

      <div class="flow-step phase">
        <span class="phase-label">ILP</span>
        <strong>整数計画で一括求解</strong>
        <div class="score-box">
          <p class="score-title">ハード制約（全日程一律）</p>
          <ol class="score-list">
            <li><span class="rank">1</span> 各参加者: 割当1日 <strong>または</strong> 除外</li>
            <li><span class="rank">2</span> 参加可能日のみ割当可</li>
            <li><span class="rank">3</span> 各日: <strong>{cfg.small_min}〜{cfg.small_max}名</strong>（小枠）
                または <strong>{cfg.large_min}〜{cfg.large_max}名</strong>（大枠）</li>
            <li><span class="rank">4</span> 禁止ゾーン: {forbidden} 等</li>
          </ol>
        </div>
        <div class="score-box" style="margin-top:.6rem">
          <p class="score-title">目的関数（2項）</p>
          <ol class="score-list">
            <li><span class="rank">1</span> <strong>除外人数を最小化</strong></li>
            <li><span class="rank">2</span> 各日の<strong>空き枠を最大化</strong>（指導密度）</li>
          </ol>
          <p style="font-size:.8rem;margin-top:.4rem">除外 tie-break: タイムスタンプが遅い回答者を優先</p>
        </div>
      </div>
      <div class="flow-arrow" aria-hidden="true">↓</div>

      <div class="flow-step">
        <strong>検証</strong>
        <p>各日が {e(cfg.capacity_range_label())} に収まるか確認</p>
      </div>
      <div class="flow-arrow" aria-hidden="true">↓</div>

      <div class="flow-step end">
        <strong>結果出力</strong>
        <p>CSV · テキストサマリ · HTMLレポート</p>
      </div>
    </div>
    """


FLOWCHART_CSS = """
    .flowchart { display: flex; flex-direction: column; align-items: center; gap: 0; }
    .flow-step {
      width: 100%; max-width: 560px; background: #fff;
      border: 1px solid var(--line); border-radius: 10px;
      padding: 1rem 1.2rem; text-align: left; position: relative;
    }
    .flow-step.start { border-color: var(--accent); background: #f0f4fa; }
    .flow-step.end { border-color: var(--good); background: #f0fdf4; }
    .flow-step.phase { border-left: 4px solid var(--accent); }
    .flow-step strong { display: block; font-size: .95rem; margin-bottom: .3rem; color: var(--ink); }
    .flow-step p, .flow-step li { font-size: .85rem; color: var(--muted); margin: .2rem 0; }
    .flow-step ul { margin: .4rem 0 0 1.2rem; }
    .phase-label {
      position: absolute; top: -.55rem; left: 1rem;
      background: var(--accent); color: #fff;
      font-size: .7rem; font-weight: 700; padding: .1rem .5rem; border-radius: 4px;
    }
    .flow-arrow { color: var(--accent); font-size: 1.2rem; line-height: 1; padding: .2rem 0; font-weight: 700; }
    .score-box {
      margin-top: .7rem; background: #f8fafc;
      border: 1px solid var(--line); border-radius: 8px; padding: .7rem .9rem;
    }
    .score-title { font-size: .8rem; font-weight: 600; color: var(--accent); margin-bottom: .5rem; }
    .score-list { list-style: none; margin: 0; padding: 0; }
    .score-list li {
      display: flex; gap: .6rem; align-items: flex-start;
      font-size: .82rem; color: var(--muted); padding: .35rem 0;
      border-bottom: 1px solid var(--line);
    }
    .score-list li:last-child { border-bottom: none; }
    .rank {
      flex-shrink: 0; width: 1.4rem; height: 1.4rem;
      background: var(--accent); color: #fff; border-radius: 50%;
      font-size: .75rem; font-weight: 700;
      display: flex; align-items: center; justify-content: center;
    }
"""
