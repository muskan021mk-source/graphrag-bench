export async function api(path, { method = "GET", body, form, signal } = {}) {
  const headers = {};
  const token = sessionStorage.getItem("token");
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body) headers["Content-Type"] = "application/json";

  let res;
  try {
    res = await fetch(`/api${path}`, { method, headers, signal, body: form || (body && JSON.stringify(body)) });
  } catch {
    throw new Error("Cannot reach the server. Is the backend running?");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && token) {          // session expired or backend restarted
      sessionStorage.clear();
      location.reload();
    }
    throw new Error(typeof data?.detail === "string" ? data.detail : "Request failed. Is the backend running?");
  }
  return data;
}
