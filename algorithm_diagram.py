"""割当アルゴリズムのフローチャート HTML を生成する。"""

from __future__ import annotations

import html

from config import Config


def render_algorithm_flowchart(cfg: Config) -> str:
    """CSS フローチャート（設定値を反映）。"""
    e = html.escape

    overflow_phase = ""
    if cfg.overflow_check_day:
        overflow_phase = f"""
        <div class="flow-step phase">
          <span class="phase-label">Phase 0</span>
          <strong>単日超過チェック</strong>
          <p>{e(cfg.overflow_check_day)} のみ参加可が <strong>{cfg.small_max}名超</strong>？</p>
          <div class="flow-branch">
            <div class="branch-yes">
              <span class="tag tag-warn">Yes</span>
              最遅タイムスタンプの回答者を<strong>除外</strong>
            </div>
            <div class="branch-no">
              <span class="tag tag-ok">No</span>
              そのまま次へ
            </div>
          </div>
        </div>
        <div class="flow-arrow" aria-hidden="true">↓</div>
        """

    forbidden = f"{cfg.small_max + 1}〜{cfg.large_min - 1}名"

    return f"""
    <div class="flowchart" role="img" aria-label="割当アルゴリズムフローチャート">
      <div class="flow-step start">
        <strong>CSV 読込</strong>
        <p>フォーム回答を読み取り</p>
      </div>
      <div class="flow-arrow" aria-hidden="true">↓</div>

      <div class="flow-step">
        <strong>前処理</strong>
        <ul>
          <li>無効回答（解答無効化）を除外</li>
          <li>同一メールは<strong>最新回答</strong>のみ採用</li>
        </ul>
      </div>
      <div class="flow-arrow" aria-hidden="true">↓</div>

      <div class="flow-step">
        <strong>参加者を分類</strong>
        <div class="flow-split">
          <div class="split-box split-a">
            <span class="split-icon">1日</span>
            <strong>単日参加者</strong>
            <p>参加可能日が1つのみ</p>
          </div>
          <div class="split-box split-b">
            <span class="split-icon">2日+</span>
            <strong>複数日参加者</strong>
            <p>参加可能日が2つ以上</p>
          </div>
        </div>
      </div>
      <div class="flow-arrow" aria-hidden="true">↓</div>

      {overflow_phase}

      <div class="flow-step phase">
        <span class="phase-label">Phase 1</span>
        <strong>単日参加者を先に確定</strong>
        <p>ソート: <strong>タイムスタンプ昇順</strong>（早い回答ほど優先）</p>
        <p>→ その唯一の参加可能日に<strong>確定割当</strong></p>
      </div>
      <div class="flow-arrow" aria-hidden="true">↓</div>

      <div class="flow-step phase">
        <span class="phase-label">Phase 2</span>
        <strong>複数日参加者を配分</strong>
        <p>処理順: <strong>選択肢の少ない順</strong> → 同順位なら<strong>タイムスタンプ昇順</strong></p>
        <div class="score-box">
          <p class="score-title">参加可能日の中から1日を選ぶ基準（上ほど優先）</p>
          <ol class="score-list">
            <li><span class="rank">1</span> 割当後も有効枠内（{e(cfg.capacity_range_label())}）<br>
                <small>禁止ゾーン（{forbidden}）を作らない</small></li>
            <li><span class="rank">2</span> 現在 <strong>{cfg.small_min}名未満</strong> の日を最優先</li>
            <li><span class="rank">3</span> 上限（{cfg.small_max}/{cfg.large_max}名）から<strong>空き枠が多い日</strong></li>
            <li><span class="rank">4</span> 理想人数 <strong>{cfg.target_small}名</strong> に近い日</li>
            <li><span class="rank">5</span> 同点なら現在人数が少ない日</li>
          </ol>
        </div>
      </div>
      <div class="flow-arrow" aria-hidden="true">↓</div>

      <div class="flow-step">
        <strong>検証</strong>
        <p>各日が {cfg.small_min}〜{cfg.small_max}名 または {cfg.large_min}〜{cfg.large_max}名 に収まるか確認</p>
        <p>{cfg.near_cap_small}名以上 / {cfg.near_cap_large}名以上 → 指導密度「上限近接」警告</p>
      </div>
      <div class="flow-arrow" aria-hidden="true">↓</div>

      <div class="flow-step end">
        <strong>結果出力</strong>
        <p>CSV · テキストサマリ · HTMLレポート</p>
      </div>

      <aside class="priority-legend">
        <h4>優先度の考え方</h4>
        <div class="legend-grid">
          <div class="legend-item">
            <span class="legend-num">1</span>
            <div>
              <strong>拘束度</strong>
              <p>1日のみ &gt; 2日可 &gt; … &gt; 全日可</p>
            </div>
          </div>
          <div class="legend-item">
            <span class="legend-num">2</span>
            <div>
              <strong>先着順</strong>
              <p>同じ拘束度なら早く回答した人を優先</p>
            </div>
          </div>
          <div class="legend-item">
            <span class="legend-num">3</span>
            <div>
              <strong>指導密度</strong>
              <p>複数日の方の「日」は空き枠の多い日へ（上限15/30を避ける）</p>
            </div>
          </div>
        </div>
      </aside>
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
    .flow-split { display: grid; grid-template-columns: 1fr 1fr; gap: .8rem; margin-top: .6rem; }
    .split-box {
      border: 1px dashed var(--line); border-radius: 8px;
      padding: .7rem; text-align: center;
    }
    .split-a { border-color: #93c5fd; background: #eff6ff; }
    .split-b { border-color: #86efac; background: #f0fdf4; }
    .split-icon {
      display: inline-block; font-size: .7rem; font-weight: 700;
      background: var(--accent); color: #fff; padding: .1rem .4rem; border-radius: 4px; margin-bottom: .3rem;
    }
    .split-b .split-icon { background: var(--good); }
    .flow-branch { display: grid; grid-template-columns: 1fr 1fr; gap: .6rem; margin-top: .6rem; }
    .branch-yes, .branch-no {
      border-radius: 8px; padding: .6rem; font-size: .82rem;
    }
    .branch-yes { background: #fff7ed; border: 1px solid #fed7aa; }
    .branch-no { background: #f0fdf4; border: 1px solid #bbf7d0; }
    .tag {
      display: inline-block; font-size: .7rem; font-weight: 700;
      padding: .05rem .35rem; border-radius: 3px; margin-right: .3rem;
    }
    .tag-warn { background: var(--warn); color: #fff; }
    .tag-ok { background: var(--good); color: #fff; }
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
    .priority-legend {
      width: 100%; max-width: 560px; margin-top: 1.5rem;
      background: #fafbfd; border: 1px solid var(--line); border-radius: 10px; padding: 1rem 1.2rem;
    }
    .priority-legend h4 { font-size: .9rem; color: var(--accent); margin-bottom: .8rem; }
    .legend-grid { display: flex; flex-direction: column; gap: .7rem; }
    .legend-item { display: flex; gap: .7rem; align-items: flex-start; }
    .legend-num {
      flex-shrink: 0; width: 1.6rem; height: 1.6rem;
      background: #e0e7ff; color: var(--accent); border-radius: 50%;
      font-size: .8rem; font-weight: 700;
      display: flex; align-items: center; justify-content: center;
    }
    .legend-item strong { font-size: .85rem; display: block; }
    .legend-item p { font-size: .78rem; color: var(--muted); margin: 0; }
    @media (max-width: 520px) {
      .flow-split, .flow-branch { grid-template-columns: 1fr; }
    }
"""
