let currentBout;
export function selectBout(code) {
  currentBout = code;
}
export function activeBout(available) {
  return available.find(bout => bout.code === currentBout) ?? available[0];
}
