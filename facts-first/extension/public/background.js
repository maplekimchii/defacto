// Clicking the toolbar icon opens the side panel; right-click "Analyze selection"
// hands the selected text to the panel through session storage.
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({ id: "ff-selection", title: "Analyze selection with Facts First", contexts: ["selection"] });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId !== "ff-selection" || !info.selectionText) return;
  await chrome.sidePanel.open({ tabId: tab.id });
  await chrome.storage.session.set({ selection: { text: info.selectionText, tabId: tab.id, at: Date.now() } });
});
