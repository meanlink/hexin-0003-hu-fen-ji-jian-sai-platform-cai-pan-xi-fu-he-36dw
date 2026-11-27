import {can, esc} from "../ui.js";
import {fetchReviews, fetchSeats, assignCase, resolveCase} from "../piste-net.js";
import {selectBout} from "../piste-state.js";
import {formData} from "../piste-utils.js";
import {REVIEW, VERDICT} from "../piste-enums.js";
import {sectionTitle, empty} from "../components/section-title.js";
import {perform, notice} from "../components/actions.js";

function workflowCard(item, seats) {
  let action = "";
  if (item.status === "queued" && can("admin")) {
    action = `<form data-assign>
      <label>复核席<select name="seat">${seats.filter(seat => seat.can_review).map(seat =>
        `<option value="${esc(seat.code)}">${esc(seat.display_name)}</option>`).join("")}</select></label>
      <button type="submit">分派</button>
      <small>所有参与原判的席位都须回避。</small></form>`;
  }
  if (item.status === "assigned" && can("operator", "admin")) {
    action = `<form data-resolve>
      <label>独立复判结论<select name="verdict">${Object.entries(VERDICT).map(([key, value]) =>
        `<option value="${key}">${value}</option>`).join("")}</select></label>
      <label>复判依据<textarea name="memo" minlength="8" maxlength="400" required></textarea></label>
      <button type="submit">记入复判</button></form>`;
  }
  return `<article class="review-sheet" data-code="${esc(item.bout_code)}" data-touch="${item.touch}">
    <div class="review-ref"><a href="#calls" data-open-calls>${esc(item.bout_code)}</a><b>第 ${item.touch} 剑</b></div>
    <p>${esc(item.piste)} 号台 · ${esc(item.slot)}</p>
    ${item.display_name ? `<p>复核席 ${esc(item.display_name)}</p>` : ""}
    ${item.resolution ? `<p class="ruling"><strong>${VERDICT[item.resolution]}</strong> ${esc(item.memo)}</p>` : ""}
    ${action}${notice}</article>`;
}

export async function reviewsPage(root) {
  const [cases, seats] = await Promise.all([fetchReviews(), fetchSeats()]);
  root.innerHTML = `<div class="piste-page">
    ${sectionTitle("复判交接", "主裁分派独立复核席。值班员依据回放记录复判，主裁最后封存计分簿。")}
    <div class="review-lanes">${Object.entries(REVIEW).map(([key, label]) => {
      const lane = cases.filter(item => item.status === key);
      return `<section class="review-lane"><h2>${label}<span>${lane.length}</span></h2>
         ${lane.length ? lane.map(item => workflowCard(item, seats)).join("") : empty(
           key === "queued" ? "分歧原判可从判读页送审。" : key === "assigned" ? "等待主裁分派复核席。" : "判读依据会保留在此。"
         )}</section>`;
    }).join("")}</div></div>`;
  root.querySelectorAll(".review-sheet").forEach(card => {
    const {code, touch} = card.dataset;
    card.querySelector("[data-open-calls]").addEventListener("click", () => selectBout(code));
    const status = card.querySelector("[data-status]");
    const assignment = card.querySelector("[data-assign]");
    const resolution = card.querySelector("[data-resolve]");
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
}
