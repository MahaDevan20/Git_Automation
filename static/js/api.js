// Fetch wrapper with CSRF protection and command logging

const csrfMeta = document.querySelector('meta[name="csrf-token"]');
const CSRF_TOKEN = csrfMeta ? csrfMeta.getAttribute("content") : "";

const commandLogListeners = [];

export function onCommandsLogged(fn) {
  commandLogListeners.push(fn);
}

function emitCommands(commands) {
  if (!Array.isArray(commands) || commands.length === 0) return;
  for (const fn of commandLogListeners) {
    fn(commands);
  }
}

export async function apiGet(url) {
  const res = await fetch(url, {
    method: "GET",
    headers: { Accept: "application/json" },
  });
  const data = await res.json();
  emitCommands(data.commands);
  return { ok: res.ok, status: res.status, data };
}

export async function apiPost(url, body = {}) {
  const res = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      "X-CSRF-Token": CSRF_TOKEN,
    },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  emitCommands(data.commands);
  return { ok: res.ok, status: res.status, data };
}
