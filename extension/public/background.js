// defacto background worker. The page script cannot reach http://localhost from an https
// page, so it asks this worker to call the server. Also: the toolbar icon toggles the
// on-page chip, and right-click "Analyze selection" hands text to the side panel.
const SERVER = "http://localhost:8000";
const CONTENT_FILES = ["vendor/Readability.js", "article.js", "textmap.js", "summary.js", "content.js", "onpage.js"];

chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: false });

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({ id: "ff-selection", title: "Analyze selection with defacto", contexts: ["selection"] });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId !== "ff-selection" || !info.selectionText) return;
  await chrome.sidePanel.open({ tabId: tab.id });
  await chrome.storage.session.set({ selection: { text: info.selectionText, tabId: tab.id, at: Date.now() } });
});

// Pages opened before the extension was installed have no content script yet: inject it once.
chrome.action.onClicked.addListener(async (tab) => {
  try {
    await chrome.tabs.sendMessage(tab.id, { type: "toggle-chip" });
  } catch {
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: CONTENT_FILES });
    await chrome.tabs.sendMessage(tab.id, { type: "toggle-chip" }).catch(() => {});
  }
});

async function api(path, body) {
  try {
    const res = await fetch(SERVER + path, body === undefined ? {} : {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    return { ok: res.ok, status: res.status, data: await res.json().catch(() => null) };
  } catch {
    return { ok: false, status: 0, data: null }; // server not running
  }
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  const tabId = sender.tab?.id;
  if (msg.type === "api") {
    api(msg.path, msg.body).then(reply);
    return true; // async reply
  }
  if (msg.type === "open-panel" && tabId) chrome.sidePanel.open({ tabId }).catch(() => {});
  if (msg.type === "save-tab" && tabId) chrome.storage.session.set({ [`tab:${tabId}`]: { ...msg.value, url: sender.tab.url } });
});
