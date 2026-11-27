import {can, esc, pollJob} from "../ui.js";
import {fetchCalibration, fetchSeats, startCalibration} from "../piste-net.js";
import {signed} from "../piste-utils.js";
import {sectionTitle, empty} from "../components/section-title.js";
import {perform, notice} from "../components/actions.js";

function effects(name, items, key, label, scale) {
  return `<section class="effect-section"><h2>${name}</h2><div class="effect-scale" aria-hidden="true">
    <span>−${scale} ms</span><span>0</span><span>+${scale} ms</span></div>
    ${items.map(item => {
      const value = item.effect_ms;
      const from = value >= 0 ? 50 : 50 + value / scale * 50;
      const width = Math.abs(value) / scale * 50;
      return `<div class="effect-row"><span>${esc(label(item[key]))}</span>
        <div class="effect-track"><i class="${value < 0 ? "early" : "late"}"
          style="left:${from}%;width:${width}%"></i></div><b>${signed(value)} ms</b></div>`;
    }).join("")}
  </section>`;
}

export async function calibrationPage(root) {
  const [snapshot, seats] = await Promise.all([fetchCalibration(), fetchSeats()]);
  const names = new Map(seats.map(seat => [seat.code, seat.display_name]));
  const scale = snapshot ? Math.max(10, Math.ceil(Math.max(...[...snapshot.seats, ...snapshot.bouts].map(
    item => Math.abs(item.effect_ms))) / 5) * 5) : 10;
  root.innerHTML = `<div class="piste-page">
    ${sectionTitle("席位校准", "以成对的基准观测估计席位和场次的计时偏移。复判席仍按照现场证据独立裁决。")}
    <div class="schedule-board"><aside class="desk-column">
      <div class="piste-docket">
        <p>样本配对</p><strong>${snapshot?.sample_count ?? 0} <small>条</small></strong>
        <dl class="cal-metrics"><div><dt>对阵</dt><dd>${snapshot?.bout_count ?? 0}</dd></div>
          <div><dt>拟合 RMSE</dt><dd>${snapshot?.rmse ?? "—"} ms</dd></div>
          <div><dt>全局偏移</dt><dd>${snapshot ? signed(snapshot.intercept_ms) : "—"} ms</dd></div></dl>
        ${can("operator", "admin") ? '<button type="button" data-calibrate>重新拟合</button>' : ""}
        ${notice}
      </div>
    </aside><div class="effect-panel">${snapshot
      ? effects("席位偏移", snapshot.seats, "seat_code", key => names.get(key) ?? key, scale)
        + effects("场次偏移", snapshot.bouts, "bout_code", key => key, scale)
        + `<p class="checksum">数据指纹 <code>${esc(snapshot.signature.slice(0, 20))}</code></p>`
      : empty("先录入两场含双席基准的判读，再拟合计时偏移。")}</div></div></div>`;
  const button = root.querySelector("[data-calibrate]");
  button?.addEventListener("click", async () => {
    const result = await perform(button, root.querySelector("[data-status]"), async () => {
      const {job_id: id} = await startCalibration();
      return pollJob(id);
    });
    if (result) await calibrationPage(root);
  });
}
