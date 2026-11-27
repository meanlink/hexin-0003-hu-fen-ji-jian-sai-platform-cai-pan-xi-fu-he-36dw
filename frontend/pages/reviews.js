import {can, esc} from "../ui.js";
import {
  assignCase,
  batchAssignCases,
  fetchReviews,
  fetchSeats,
  resolveCase,
} from "../piste-net.js";
import {selectBout} from "../piste-state.js";
import {formData, signed} from "../piste-utils.js";
import {REVIEW, VERDICT} from "../piste-enums.js";
import {sectionTitle, empty} from "../components/section-title.js";
import {perform, notice} from "../components/actions.js";

function correctedLine(item) {
  if (item.status === "queued" && item.calibration_missing) {
    return `<p class="cal-flag">校准缺少原判席偏移，该剑留给人工分派。</p>`;
  }
  if (item.corrected_span_ms === null || item.corrected_span_ms === undefined) return "";
  const readings = item.corrected_readings_ms.map(value => `${signed(value)}`).join(" / ");
  return `<p class="cal-line">校正读数 ${esc(readings)} ms · 极差 <strong>${signed(item.corrected_span_ms)} ms</strong></p>`;
}

function workflowCard(item, seats) {
  let action = "";
  if (item.status === "queued" && can("admin")) {
    action = `<form data-assign>
      <label>复核席<select name="seat">${seats.filter(seat => seat.can_review).map(seat =>
        `<option value="${esc(seat.code)}">${esc(seat.display_name)}</option>`).join("")}</select></label>
      <button type="submit">分派</button>
      <small>所有参与原判的席位都须回避；有未结单的席位结案后才能再派。</small></form>`;
  }
  if (item.status === "assigned" && can("operator", "admin")) {
    action = `<form data-resolve>
      <label>独立复判结论<select name="verdict">${Object.entries(VERDICT).map(([key, value]) =>
        `<option value="${key}">${esc(value)}</option>`).join("")}</select></label>
      <label>复判依据<textarea name="memo" minlength="8" maxlength="400" required></textarea></label>
      <button type="submit">记入复判</button></form>`;
  }
  return `<article class="review-sheet" data-code="${esc(item.bout_code)}" data-touch="${item.touch}">
    <div class="review-ref"><a href="#calls" data-open-calls>${esc(item.bout_code)}</a><b>第 ${item.touch} 剑</b></div>
    <p>${esc(item.piste)} 号台 · ${esc(item.slot)}</p>
    ${correctedLine(item)}
    ${item.display_name ? `<p>复核席 ${esc(item.display_name)}</p>` : ""}
    ${item.resolution ? `<p class="ruling"><strong>${VERDICT[item.resolution]}</strong> ${esc(item.memo)}</p>` : ""}
    ${action}${notice}</article>`;
}

function batchPanel(queued) {
  if (!can("admin") || !queued.length) return "";
  const checkboxes = queued.map(item =>
    `<label class="batch-pick"><input type="checkbox" name="cases" checked
      value="${esc(item.bout_code)}:${item.touch}">
      ${esc(item.bout_code)} · 第 ${item.touch} 剑${
      item.calibration_missing ? '<span class="cal-flag-inline">缺偏移·人工</span>' : ""}
    </label>`).join("");
  return `<section class="batch-desk">
    <h2>批量分派</h2>
    <p class="batch-hint">按最新校准修正原判计时，先最大化分派剑数，再最大化各剑校正极差之和；
      缺席位偏移或无空席的剑留给人工。重试请保留同一请求，系统按原分派返回、不重复占席。</p>
    <form data-batch>
      <div class="batch-picks">${checkboxes}</div>
      <div class="batch-actions">
        <label class="batch-all"><input type="checkbox" data-toggle-all checked> 全选</label>
        <button type="submit">批量分派选中剑</button>
      </div>
      ${notice}
      <div class="batch-result" data-batch-result hidden></div>
    </form>
  </section>`;
}

export async function reviewsPage(root) {
  const [cases, seats] = await Promise.all([fetchReviews(), fetchSeats()]);
  const queued = cases.filter(item => item.status === "queued");
  root.innerHTML = `<div class="piste-page">
    ${sectionTitle("复判交接", "主裁分派独立复核席。值班员依据回放记录复判，主裁最后封存计分簿。")}
    ${batchPanel(queued)}
    <div class="review-lanes">${Object.entries(REVIEW).map(([key, label]) => {
      const lane = cases.filter(item => item.status === key);
      return `<section class="review-lane"><h2>${label}<span>${lane.length}</span></h2>
         ${lane.length ? lane.map(item => workflowCard(item, seats)).join("") : empty(
           key === "queued" ? "分歧原判可从判读页送审。" : key === "assigned" ? "等待主裁分派复核席。" : "判读依据会保留在此。"
         )}</section>`;
    }).join("")}</div></div>`;
  root.querySelectorAll(".review-sheet").forEach(card => {
    const {code, touch} = card.dataset;
    const status = card.querySelector("[data-status]");
    const assignment = card.querySelector("[data-assign]");
    const resolution = card.querySelector("[data-resolve]");
    card.querySelector("[data-open-calls]").addEventListener("click", () => selectBout(code));
    assignment?.addEventListener("submit", async event => {
      event.preventDefault();
      const seat = formData(assignment).seat;
      if (await perform(assignment, status, () => assignCase(code, Number(touch), seat))) await reviewsPage(root);
    });
    resolution?.addEventListener("submit", async event => {
      event.preventDefault();
      if (await perform(resolution, status, () => resolveCase(code, Number(touch), formData(resolution)))) await reviewsPage(root);
    });
  });
  const batch = root.querySelector("[data-batch]");
  batch?.addEventListener("submit", async event => {
    event.preventDefault();
    const resultBox = batch.querySelector("[data-batch-result]");
    const picked = [...batch.querySelectorAll("input[name='cases']:checked")].map(input => {
      const [bout_code, touch] = input.value.split(":");
      return {bout_code, touch: Number(touch)};
    });
    if (!picked.length) {
      resultBox.hidden = false;
      resultBox.textContent = "请至少选择一剑。";
      return;
    }
    // 幂等键挂在表单上：断网后再次提交沿用同一键，后端返回原分派、不新增占席；
    // 成功后页面重渲染生成新表单，自然换发新键。
    if (!batch.dataset.idempotencyKey) {
      batch.dataset.idempotencyKey = crypto.randomUUID().replace(/-/g, "");
    }
    const ok = await perform(
      batch, batch.querySelector("[data-status]"),
      () => batchAssignCases({cases: picked}, batch.dataset.idempotencyKey),
      "批量分派完成",
    );
    // 重渲染后选中剑进入“待复判”泳道，结果详情已由各卡片展示。
    if (ok) await reviewsPage(root);
  });
  root.querySelector("[data-toggle-all]")?.addEventListener("change", event => {
    root.querySelectorAll("input[name='cases']").forEach(box => {
      box.checked = event.target.checked;
    });
  });
}
