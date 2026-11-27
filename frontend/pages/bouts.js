import {can, esc} from "../ui.js";
import {fetchBouts, saveBout, sealBout} from "../piste-net.js";
import {formData} from "../piste-utils.js";
import {selectBout} from "../piste-state.js";
import {scorecard} from "../components/scorecard.js";
import {sectionTitle, empty} from "../components/section-title.js";
import {perform, notice} from "../components/actions.js";

const registration = `<details class="desk-panel"><summary>登记对阵</summary>
  <form class="labeled-grid" data-create>
    <label>对阵号<input name="code" placeholder="U17-A15" pattern="[A-Z0-9\\-]{3,20}" required></label>
    <label>组别<input name="division" maxlength="20" placeholder="U17 重剑" required></label>
    <label>剑道号<input name="piste" maxlength="12" placeholder="03" required></label>
    <label>开赛时间<input name="slot" type="time" required></label>
    <label>左方姓名<input name="left_name" maxlength="50" required></label>
    <label>右方姓名<input name="right_name" maxlength="50" required></label>
    <label>左方场边分<input name="left_score" type="number" min="0" max="15" value="0" required></label>
    <label>右方场边分<input name="right_score" type="number" min="0" max="15" value="0" required></label>
    <button type="submit">保存对阵</button>
  </form></details>`;

export async function boutsPage(root) {
  const bouts = await fetchBouts();
  const open = bouts.filter(bout => bout.ledger_state === "open").length;
  root.innerHTML = `<div class="piste-page">
    ${sectionTitle("今日对阵", "经纬市青少年重剑场次 / 场边比分与复判账簿")}
    <div class="schedule-board">
      <aside class="desk-column">
        <div class="piste-docket"><p>待封存</p><strong>${open} <small>场</small></strong><p>双席判读齐备，分歧全部结案后由主裁封存。</p></div>
        ${can("operator", "admin") ? registration : ""}
        ${notice}
      </aside>
      <div class="desk-list">${bouts.length ? bouts.map(bout => `<article>
        ${scorecard(bout)}
        <div class="slip-actions">
          <span>${esc(bout.division)}</span>
          <a href="#calls" data-bout="${esc(bout.code)}">查看原判 →</a>
          ${can("admin") && bout.ledger_state === "open"
            ? `<button class="secondary" data-seal="${esc(bout.code)}">封存计分簿</button>` : ""}
        </div></article>`).join("") : empty("登记一场对阵，随后可记录同一剑的多个席位判读。")}</div>
    </div></div>`;
  const status = root.querySelector("[data-status]");
  root.querySelectorAll("[data-bout]").forEach(link => link.addEventListener("click", () => selectBout(link.dataset.bout)));
  root.querySelectorAll("[data-seal]").forEach(button => button.addEventListener("click", async () => {
    if (await perform(button, status, () => sealBout(button.dataset.seal))) await boutsPage(root);
  }));
  const form = root.querySelector("[data-create]");
  form?.addEventListener("submit", async event => {
    event.preventDefault();
    const values = formData(form);
    values.left_score = Number(values.left_score);
    values.right_score = Number(values.right_score);
    if (await perform(form, status, () => saveBout(values))) await boutsPage(root);
  });
}
