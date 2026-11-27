import {can, esc} from "../ui.js";
import {fetchBouts, fetchCalls, fetchReviews, fetchSeats, queueCase, saveCall} from "../piste-net.js";
import {activeBout, selectBout} from "../piste-state.js";
import {formData, clock, groupTouches, signed} from "../piste-utils.js";
import {VERDICT, REVIEW} from "../piste-enums.js";
import {scorecard} from "../components/scorecard.js";
import {sectionTitle, empty} from "../components/section-title.js";
import {perform, notice} from "../components/actions.js";

function options(records) {
  return records.map(([key, value]) => `<option value="${esc(key)}">${esc(value)}</option>`).join("");
}

function inputForm(seats) {
  return `<details class="desk-panel"><summary>补录原判</summary>
    <form class="labeled-grid" data-call>
      <label>剑号<input name="touch" type="number" min="1" max="30" required></label>
      <label>席位<select name="seat_code">${options(seats.map(seat => [seat.code, seat.display_name]))}</select></label>
      <label>场内秒<input name="bout_second" type="number" min="0" max="540" required></label>
      <label>原判<select name="verdict">${options(Object.entries(VERDICT))}</select></label>
      <label>观测时差 ms<input name="measured_ms" type="number" min="-250" max="250" required></label>
      <label>基准时差 ms<input name="reference_ms" type="number" min="-250" max="250" placeholder="无基准可留空"></label>
      <button type="submit">写入判读</button>
    </form></details>`;
}

export async function callsPage(root) {
  const bouts = await fetchBouts();
  const current = activeBout(bouts);
  if (!current) {
    root.innerHTML = sectionTitle("原判并排", "先登记对阵再补录。");
    return;
  }
  const [calls, seats, cases] = await Promise.all([fetchCalls(current.code), fetchSeats(), fetchReviews()]);
  const write = can("operator", "admin") && current.ledger_state === "open";
  root.innerHTML = `<div class="piste-page">
    ${sectionTitle("原判并排", "同一剑的多个席位沿时间顺序展开。判读出现分歧后可送独立复核。")}
    <div class="schedule-board calls-board"><aside class="desk-column">
      <label class="wide-label">当前对阵<select data-select>${bouts.map(bout =>
        `<option value="${esc(bout.code)}" ${current.code === bout.code ? "selected" : ""}>${esc(bout.code)} · ${esc(bout.piste)} 号台</option>`
      ).join("")}</select></label>
      ${scorecard(current, true)}
      ${write ? inputForm(seats) : ""}
      ${notice}
    </aside><div class="touch-grid">${calls.length ? groupTouches(calls).map(group => {
      const touch = group[0].touch;
      const conflict = new Set(group.map(call => call.verdict)).size > 1;
      const incident = cases.find(item => item.bout_code === current.code && item.touch === touch);
      return `<section class="touch-row${conflict ? " is-disputed" : ""}">
        <div class="touch-time"><strong>第 ${touch} 剑</strong><span>${clock(group[0].bout_second)}</span></div>
        <div class="touch-readings">${group.map(call => `<div>
          <span>${esc(call.display_name)}</span><b>${VERDICT[call.verdict]}</b>
          <small>观测 ${signed(call.measured_ms)} ms</small></div>`).join("")}</div>
        <div class="touch-action">${incident ? `<a href="#reviews">${REVIEW[incident.status]} →</a>`
          : conflict && write ? `<button class="secondary" data-review="${touch}">送独立复核</button>`
          : conflict ? '<span>判读分歧</span>' : '<span>判读一致</span>'}</div>
      </section>`;
    }).join("") : empty("这一场暂未登记原判。补录两席后可以对照。")}</div></div></div>`;
  const status = root.querySelector("[data-status]");
  root.querySelector("[data-select]").addEventListener("change", event => {
    selectBout(event.target.value);
    callsPage(root);
  });
  root.querySelectorAll("[data-review]").forEach(button => button.addEventListener("click", async () => {
    if (await perform(button, status, () => queueCase(current.code, Number(button.dataset.review)))) await callsPage(root);
  }));
  const form = root.querySelector("[data-call]");
  form?.addEventListener("submit", async event => {
    event.preventDefault();
    const data = formData(form);
    for (const field of ["touch", "bout_second", "measured_ms"]) data[field] = Number(data[field]);
    data.reference_ms = data.reference_ms === "" ? null : Number(data.reference_ms);
    if (await perform(form, status, () => saveCall(current.code, data))) await callsPage(root);
  });
}
