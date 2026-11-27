import {esc} from "../ui.js";

export function sectionTitle(title, description) {
  return `<div class="piste-title"><h1>${esc(title)}</h1><p>${esc(description)}</p></div>`;
}

export function empty(message) {
  return `<p class="piste-empty">${esc(message)}</p>`;
}
