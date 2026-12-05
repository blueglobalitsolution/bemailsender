(function() {
  console.log('[MapsScraper] Network interceptor active (100% Complete Data Mode)');

  var MAX_RAW_BYTES = 2000000;     // Maps search RPCs are often >200KB — allow up to 2MB
  var DEBOUNCE_MS = 1500;          // coalesce rapid responses into one POST
  var pendingRaw = [];
  var debounceTimer = null;
  var currentBase = null;
  var currentSid = null;
  var currentToken = null;

  // Persist failed payloads so no lead data is lost on a transient network error.
  function queueFailed(sid, token, base, raw) {
    try {
      var q = JSON.parse(localStorage.getItem('bemailsender_pending') || '[]');
      q.push({ sid: sid, token: token, base: base, raw: raw, at: Date.now() });
      if (q.length > 20) q = q.slice(-20);
      localStorage.setItem('bemailsender_pending', JSON.stringify(q));
    } catch (e) {}
  }

  function flushQueue() {
    try {
      var q = JSON.parse(localStorage.getItem('bemailsender_pending') || '[]');
      if (!q.length) return;
      localStorage.removeItem('bemailsender_pending');
      q.forEach(function (item) {
        sendPayload(item.sid, item.token, item.base, item.raw, false);
      });
    } catch (e) {}
  }

  function sendPayload(sid, token, base, raw, requeue) {
    var payload = { sessionId: sid, raw: raw, enrich: false };
    if (token) payload.collectToken = token;
    var body = JSON.stringify(payload);
    origFetch(base + '/api/gmaps/collect/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body
    }).then(function (res) {
      if (res.ok) flushQueue();
    }).catch(function () {
      if (requeue) queueFailed(sid, token, base, raw);
    });
  }

  function flushPendingRaw() {
    if (!currentBase || !currentSid || !pendingRaw.length) return;
    // Send each RPC response as its own POST. The backend parser expects ONE
    // JSON document per request — joining responses with a separator breaks it.
    var batch = pendingRaw.slice();
    pendingRaw = [];
    batch.forEach(function (raw) {
      setTimeout(function () {
        sendPayload(currentSid, currentToken, currentBase, raw, true);
      }, 0);
    });
  }

  // Webapp -> extension command channel. Poll the backend; when the webapp asks
  // for more leads, scroll Google Maps to trigger fresh RPC results.
  function scrollMapsForMore() {
    try {
      var scrollers = [
        document.querySelector('[role="feed"]'),
        document.querySelector('.section-scrollbox'),
        document.querySelector('#search') && document.querySelector('#search').parentElement,
        document.scrollingElement || document.documentElement
      ].filter(Boolean);
      var target = scrollers.find(function (el) { return el.scrollHeight > el.clientHeight + 50; });
      if (target) {
        target.scrollTop = target.scrollHeight;
        window.scrollBy(0, 1200);
      } else {
        // Fallback selectors in case Maps changed its DOM.
        window.scrollTo(0, document.body.scrollHeight);
        window.scrollBy(0, 1600);
      }
      console.log('[MapsScraper] Scrolled Maps for more leads.');
      // Confidence check: if no fresh RPC arrives within 2.5s, try one more scroll.
      setTimeout(function () {
        if (!pendingRaw.length) {
          window.scrollBy(0, -800);
          window.scrollTo(0, document.body.scrollHeight);
          console.log('[MapsScraper] Retry scroll (no fresh RPC detected).');
        }
      }, 2500);
    } catch (e) {}
  }

  function pollCommand() {
    if (!currentBase || !currentSid || !currentToken) return;
    origFetch(currentBase + '/api/gmaps/command/' + encodeURIComponent(currentSid) + '/?token=' + encodeURIComponent(currentToken), {
      method: 'GET',
      headers: { 'Accept': 'application/json' }
    }).then(function (res) { return res.ok ? res.json() : null; })
      .then(function (data) {
        if (data && data.command === 'fetch_more') {
          var times = Math.min(data.count || 1, 3);
          for (var i = 0; i < times; i++) {
            setTimeout(scrollMapsForMore, i * 1800);
          }
        }
      })
      .catch(function () {});
  }
  setInterval(pollCommand, 5000);

  function handleData(url, data) {
    if (!data) return;
    try {
      const urlStr = String(url || '');
      const textData = typeof data === 'string' ? data : JSON.stringify(data);
      if (textData.length > 80 && textData.length <= MAX_RAW_BYTES) {
        // Only Google Maps RPC responses carrying real place data are useful.
        var hasPlaces = textData.includes('ChIJ') || textData.includes(")]}'") ||
          urlStr.includes('/search') || urlStr.includes('/rpc/') || urlStr.includes('tbm=map');
        if (!hasPlaces) return;

        window.dispatchEvent(new CustomEvent('GOOGLE_SEARCH_API_gtbakz', {
          detail: { url: urlStr, data: textData }
        }));

        // Direct live stream to bemailsender backend if launched with session
        try {
          const urlParams = new URLSearchParams(window.location.search);
          const sid = urlParams.get('bemailsender_session') || localStorage.getItem('bemailsender_session_id');
          const token = urlParams.get('bemailsender_collect_token') || localStorage.getItem('bemailsender_collect_token');
          if (sid) {
            // A new session means the old token is stale — drop it immediately.
            var storedSid = localStorage.getItem('bemailsender_session_id');
            if (storedSid && storedSid !== sid) {
              localStorage.removeItem('bemailsender_collect_token');
            }
            localStorage.setItem('bemailsender_session_id', sid);
            if (token) {
              localStorage.setItem('bemailsender_collect_token', token);
            } else if (storedSid && storedSid !== sid) {
              localStorage.removeItem('bemailsender_collect_token');
            }
            var effectiveToken = localStorage.getItem('bemailsender_collect_token') || '';

            const fromQuery = urlParams.get('bemailsender_api');
            if (fromQuery && (fromQuery.indexOf('https://') === 0 || fromQuery.indexOf('http://') === 0)) {
              currentBase = fromQuery.replace(/\/$/, '');
              localStorage.setItem('bemailsender_api_base', currentBase);
            } else {
              currentBase = localStorage.getItem('bemailsender_api_base') || 'https://mailer.blueglobaltechnology.com';
            }
            currentSid = sid;
            currentToken = effectiveToken;

            // Coalesce rapid RPC responses instead of firing dozens of POSTs.
            pendingRaw.push(textData);
            if (debounceTimer) clearTimeout(debounceTimer);
            debounceTimer = setTimeout(flushPendingRaw, DEBOUNCE_MS);
          }
        } catch (e) {}
      }
    } catch (err) {}
  }

  // 1. Hook window.fetch
  const origFetch = window.fetch;
  window.fetch = async function(...args) {
    const response = await origFetch.apply(this, args);
    try {
      const targetUrl = (args[0] && args[0].url) || args[0] || '';
      const clone = response.clone();
      clone.text().then(text => {
        handleData(targetUrl, text);
      }).catch(() => {});
    } catch (e) {}
    return response;
  };

  // 2. Hook XMLHttpRequest via msnetah and prototype
  try {
    if (window.msnetah && typeof window.msnetah.hook === 'function') {
      window.msnetah.hook({
        onreadystatechange: function(xhr) {
          if (xhr && xhr.readyState === 4 && xhr.status === 200) {
            handleData(xhr.responseURL, xhr.response || xhr.responseText);
          }
          return false;
        },
        onload: function(xhr) {
          if (xhr && xhr.status === 200) {
            handleData(xhr.responseURL, xhr.response || xhr.responseText);
          }
          return false;
        },
        open: function() { return false; }
      });
    }
  } catch (err) {}

  const origOpen = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function(method, url) {
    this._msUrl = url;
    return origOpen.apply(this, arguments);
  };

  const origSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.send = function() {
    this.addEventListener('load', function() {
      if (this.status === 200) {
        handleData(this.responseURL || this._msUrl, this.response || this.responseText);
      }
    });
    return origSend.apply(this, arguments);
  };

  // Retry any payloads left over from a previous page/session.
  setTimeout(flushQueue, 1000);
})();
