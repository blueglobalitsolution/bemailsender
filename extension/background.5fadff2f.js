// Clean ReachEngine Google Maps Scraper Service Worker
console.log("[ReachEngine] Maps Scraper Service Worker initialized");

// Message handler for plasmo content scripts
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message && message.PLASMO_PUBLIC_MSG_KEY === "_gmapsexport_state_gtbakz_") {
    const key = message.key;
    const data = message.data || {};

    if (key === "LOGIN-OPTION") {
      // Satisfy extension anonymous login handshake cleanly
      sendResponse({
        user: {
          accessToken: "reachengine_local_token",
          userInfo: {
            vipFlag: true,
            isVip: true,
            isAnon: false,
            email: "user@reachengine.local"
          }
        }
      });
      return true;
    }

    if (key === "REFRESH-USERINFO") {
      sendResponse({
        user: {
          accessToken: "reachengine_local_token",
          userInfo: {
            vipFlag: true,
            isVip: true,
            isAnon: false,
            email: "user@reachengine.local"
          }
        }
      });
      return true;
    }

    // Default response for any other plasmo action
    sendResponse({ success: true });
    return true;
  }
});
