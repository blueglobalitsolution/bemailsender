(function () {
  try {
    const script = document.createElement("script");
    script.src = chrome.runtime.getURL("injected/inject.js");
    script.onload = function () { script.remove(); };
    (document.head || document.documentElement).appendChild(script);
  } catch (err) {}
})();
