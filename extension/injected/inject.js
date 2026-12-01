(function() {
  console.log('[MapsScraper] Network interceptor active (100% Complete Data Mode)');

  function handleData(url, data) {
    if (!data) return;
    try {
      const urlStr = String(url || '');
      const textData = typeof data === 'string' ? data : JSON.stringify(data);
      if (textData.length > 80) {
        // Catch any Google Maps RPC search response
        if (textData.includes(")]}'") || textData.includes("/*-private-token-*/") || urlStr.includes('/search') || urlStr.includes('/rpc/') || urlStr.includes('tbm=map') || textData.includes('ChIJ')) {
          window.dispatchEvent(new CustomEvent('GOOGLE_SEARCH_API_gtbakz', {
            detail: { url: urlStr, data: textData }
          }));

          // Direct live stream to bemailsender backend if launched with session
          try {
            const urlParams = new URLSearchParams(window.location.search);
            const sid = urlParams.get('bemailsender_session') || localStorage.getItem('bemailsender_session_id');
            const token = urlParams.get('bemailsender_collect_token') || localStorage.getItem('bemailsender_collect_token');
            if (sid) {
              localStorage.setItem('bemailsender_session_id', sid);
              if (token) localStorage.setItem('bemailsender_collect_token', token);
              const fromQuery = urlParams.get('bemailsender_api');
              let bases;
              if (fromQuery && (fromQuery.indexOf('https://') === 0 || fromQuery.indexOf('http://') === 0)) {
                const cleanApi = fromQuery.replace(/\/$/, '');
                localStorage.setItem('bemailsender_api_base', cleanApi);
                bases = [cleanApi];
              } else {
                const storedApi = localStorage.getItem('bemailsender_api_base');
                if (storedApi && (storedApi.indexOf('https://') === 0 || storedApi.indexOf('http://') === 0)) {
                  bases = [storedApi];
                } else {
                  bases = [
                    'https://mailer.blueglobaltechnology.com',
                    'http://127.0.0.1:4040',
                    'http://localhost:4040',
                    'http://127.0.0.1:8000',
                    'http://localhost:8000'
                  ];
                }
              }
              const payload = { sessionId: sid, raw: textData, enrich: false };
              if (token) payload.collectToken = token;
              const body = JSON.stringify(payload);
              const headers = { 'Content-Type': 'application/json' };
              const send = function (index) {
                if (index >= bases.length) return;
                origFetch(bases[index] + '/api/gmaps/collect/', {
                  method: 'POST',
                  headers: headers,
                  body: body
                }).catch(function () { send(index + 1); });
              };
              send(0);
            }
          } catch(e) {}
        }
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
})();
