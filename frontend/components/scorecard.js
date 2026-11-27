import {esc} from "../ui.js";
import {LEDGER} from "../piste-enums.js";

export function scorecard(bout, focused = false) {
  return `<section class="score-slip ${focused ? "is-focused" : ""}" aria-label="${esc(bout.code)} 赛台比分">
    <div class="slip-meta">
      <strong>${esc(bout.code)}</strong><span>${esc(bout.piste)} 号台 / ${esc(bout.slot)}</span>
      <span class="tab-state ${esc(bout.ledger_state)}">${LEDGER[bout.ledger_state]}</span>
    </div>
    <div class="pair-score">
      <div><span>${esc(bout.left_name)}</span><strong>${bout.left_score}</strong></div>
      <i aria-label="对阵">VS</i>
      <div><span>${esc(bout.right_name)}</span><strong>${bout.right_score}</strong></div>
    </div>
    <div class="strip-mark" aria-hidden="true"><b></b><b></b><b></b><b></b><b></b></div>
  </section>`;
}
