import {api} from "./ui.js";

export const fetchBouts = () => api("/bouts");
export const fetchSeats = () => api("/seats");
export const fetchCalls = code => api(`/bouts/${encodeURIComponent(code)}/calls`);
export const fetchReviews = () => api("/reviews");
export const fetchCalibration = () => api("/calibration");
export const saveBout = values => api("/bouts", {method: "POST", body: values});
export const saveCall = (code, values) => api(`/bouts/${encodeURIComponent(code)}/calls`, {method: "POST", body: values});
export const sealBout = code => api(`/bouts/${encodeURIComponent(code)}/seal`, {method: "POST"});
export const queueCase = (bout, touch) => api(`/bouts/${encodeURIComponent(bout)}/reviews/${touch}`, {method: "POST"});
export const assignCase = (bout, touch, seat) => api(`/bouts/${encodeURIComponent(bout)}/reviews/${touch}/seat`, {
  method: "PUT", body: {seat},
});
export const batchAssignCases = (body, idempotencyKey) => api("/reviews/batch", {
  method: "POST",
  headers: idempotencyKey ? {"Idempotency-Key": idempotencyKey} : undefined,
  body,
});
export const resolveCase = (bout, touch, values) => api(`/bouts/${encodeURIComponent(bout)}/reviews/${touch}/ruling`, {
  method: "PUT", body: values,
});
export const startCalibration = () => api("/calibration", {method: "POST"});
