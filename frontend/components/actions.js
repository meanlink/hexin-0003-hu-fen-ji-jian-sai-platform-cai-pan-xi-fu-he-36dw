export async function perform(control, status, action, success) {
  const button = control instanceof HTMLFormElement
    ? control.querySelector('button[type="submit"]') : control;
  button.disabled = true;
  status.textContent = "正在提交…";
  status.dataset.kind = "pending";
  try {
    const result = await action();
    status.textContent = success ?? "已完成";
    status.dataset.kind = "success";
    return result ?? true;
  } catch (error) {
    status.textContent = error.message ?? "提交失败，请重试。";
    status.dataset.kind = "error";
    return false;
  } finally {
    button.disabled = false;
  }
}

export const notice = '<p class="piste-status" data-status role="status"></p>';
