export function clock(seconds) {
  const minutes = String(Math.floor(seconds / 60)).padStart(2, "0");
  const remainder = String(seconds % 60).padStart(2, "0");
  return `${minutes}:${remainder}`;
}

export function groupTouches(calls) {
  const touches = new Map();
  for (const call of calls) {
    const group = touches.get(call.touch) ?? [];
    group.push(call);
    touches.set(call.touch, group);
  }
  return [...touches.values()];
}

export function signed(value) {
  return value > 0 ? `+${value}` : String(value);
}

export function formData(form) {
  return Object.fromEntries(new FormData(form));
}
