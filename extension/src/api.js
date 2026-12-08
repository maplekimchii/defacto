// Side panel <-> content script and <-> local server. The panel is an extension page,
// so its fetch to localhost uses the extension's host permission, not the news page's CSP.

export const SERVER = "http://localhost:8000";
export const START_COMMAND = "uv run --env-file .env uvicorn factsfirst.server:app --port 8000";
const CONTENT_FILES = ["vendor/Readability.js", "article.js", "textmap.js", "summary.js", "content.js", "onpage.js"];

export async function activeTab() {
  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  return tab;
}

// Pages opened before the extension was installed have no content script yet: inject it once.
export async function toContent(tabId, message) {
  try {
    return await chrome.tabs.sendMessage(tabId, message);
  } catch {
    await chrome.scripting.executeScript({ target: { tabId }, files: CONTENT_FILES });
    return chrome.tabs.sendMessage(tabId, message);
  }
}

export class AnalyzeError extends Error {
  constructor(kind, detail) {
    super(detail || kind);
    this.kind = kind; // offline | empty | jev | server
  }
}

export async function analyze({ title, text, engine }) {
  let res;
  try {
    res = await fetch(`${SERVER}/analyze`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ title, text, engine }),
    });
  } catch {
    throw new AnalyzeError("offline");
  }
  if (res.ok) return res.json();
  const detail = (await res.json().catch(() => ({}))).detail;
  if (res.status === 400) throw new AnalyzeError("empty", detail);
  if (res.status === 503 || res.status === 502) throw new AnalyzeError("jev", detail);
  throw new AnalyzeError("server", detail || `HTTP ${res.status}`);
}

export async function health() {
  try {
    return await (await fetch(`${SERVER}/health`)).json();
  } catch {
    return null;
  }
}
