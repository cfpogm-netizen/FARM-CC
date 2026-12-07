/* Transport JS -> Python.
 * Dans l'application : QWebChannel (objet « bridge »).
 *   - invoke() route vers la liste blanche métier de FarmApi ;
 *   - host() appelle les slots de fenêtre (barre de titre HTML) ;
 *   - on() écoute les signaux Python (état agrandi/restauré).
 * En développement (dev_server.py) : POST /api/<méthode>.
 * Aucune logique métier ici : uniquement l'appel et la gestion d'erreur. */
(function () {
  'use strict';
  var qtBridge = null;

  function ApiError(message, code) { this.name = 'ApiError'; this.message = message; this.code = code || 'error'; }
  ApiError.prototype = Object.create(Error.prototype);

  function init() {
    return new Promise(function (resolve, reject) {
      if (window.qt && window.qt.webChannelTransport && window.QWebChannel) {
        new QWebChannel(window.qt.webChannelTransport, function (channel) {
          qtBridge = channel.objects.bridge;
          qtBridge ? resolve('qt') : reject(new Error('Objet bridge introuvable'));
        });
      } else if (location.protocol.indexOf('http') === 0) {
        resolve('http');
      } else {
        reject(new Error('Aucun pont Python disponible'));
      }
    });
  }

  function unwrap(raw, resolve, reject) {
    var r;
    try { r = typeof raw === 'string' ? JSON.parse(raw) : raw; } catch (e) { return reject(new ApiError('Réponse illisible', 'parse')); }
    if (r && r.ok) resolve(r.data); else reject(new ApiError((r && r.error) || 'Erreur', r && r.code));
  }

  var lastTrace = '';

  function requestTimeoutMs(name) {
    if (name === 'ai_chat_send') return 240000;
    if (name === 'ai_provider_test' || name === 'ai_provider_models') return 45000;
    if (name === 'backup_restore') return 60000;
    if (name === 'addon_call' || name === 'addon_verify' || name === 'addon_test' || name === 'hardware_probe' || name === 'ai_harness_approve') return 25000;
    if (name === 'ai_harness_build_status') return 3000;
    return 8000;
  }

  function maxRetries(name) {
    if (name === 'ai_chat_send' || name === 'ai_provider_test' || name === 'backup_restore' || name === 'ai_harness_build_status') return 0;
    return 2;
  }

  function postApi(name, body, attempt, resolve, reject) {
    lastTrace = name + ' #' + (attempt + 1) + ' sending';
    var retries = maxRetries(name);
    var timeoutMs = requestTimeoutMs(name);
    var timedOut = false;
    var ctrl = typeof AbortController === 'function' ? new AbortController() : null;
    var timer = ctrl ? setTimeout(function () {
      timedOut = true;
      lastTrace = name + ' #' + (attempt + 1) + ' timeout';
      try { ctrl.abort(); } catch (e) {}
    }, timeoutMs) : null;
    fetch('/api/' + name, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body,
      credentials: 'same-origin',
      cache: 'no-store',
      signal: ctrl ? ctrl.signal : undefined,
    })
      .then(function (res) {
        lastTrace = name + ' #' + (attempt + 1) + ' HTTP ' + res.status;
        if ((res.status === 502 || res.status === 503 || res.status === 504) && attempt < retries) {
          if (timer) clearTimeout(timer);
          try { if (res.body && res.body.cancel) res.body.cancel(); } catch (e) {}
          setTimeout(function () { postApi(name, body, attempt + 1, resolve, reject); }, 350);
          return null;
        }
        return res.text().then(function (txt) {
          if (timer) clearTimeout(timer);
          if (!res.ok) {
            throw new ApiError('HTTP ' + res.status + (txt ? ': ' + txt.slice(0, 80) : ''), 'http');
          }
          return txt;
        });
      })
      .then(function (txt) {
        if (txt !== null) unwrap(txt, resolve, reject);
      }, function (err) {
        if (timer) clearTimeout(timer);
        if (err && err.name === 'ApiError') {
          lastTrace = name + ' #' + (attempt + 1) + ' ' + err.message;
          return reject(err);
        }
        lastTrace = name + ' #' + (attempt + 1) + ' ' + ((err && (err.name || err.message)) || 'network');
        if (attempt < retries && !timedOut) {
          setTimeout(function () { postApi(name, body, attempt + 1, resolve, reject); }, 350);
        } else if (timedOut) {
          reject(new ApiError('Délai d’attente dépassé (' + lastTrace + ')', 'timeout'));
        } else {
          reject(new ApiError('Connexion perdue (' + lastTrace + ')', 'network'));
        }
      });
  }

  function call(name) {
    var args = Array.prototype.slice.call(arguments, 1);
    return new Promise(function (resolve, reject) {
      if (qtBridge) {
        qtBridge.invoke(name, JSON.stringify(args), function (raw) { unwrap(raw, resolve, reject); });
      } else {
        postApi(name, JSON.stringify(args), 0, resolve, reject);
      }
    });
  }

  /* Appel direct d'un slot de fenêtre. Rejette hors application Qt. */
  function host(name) {
    var args = Array.prototype.slice.call(arguments, 1);
    return new Promise(function (resolve, reject) {
      if (!qtBridge || typeof qtBridge[name] !== 'function') {
        return reject(new ApiError('Indisponible dans ce contexte', 'no-host'));
      }
      qtBridge[name].apply(qtBridge, args.concat([function (raw) {
        var value;
        try { value = typeof raw === 'string' ? JSON.parse(raw) : raw; } catch (e) { value = raw; }
        resolve(value || {});
      }]));
    });
  }

  function on(name, callback) {
    if (qtBridge && qtBridge[name] && qtBridge[name].connect) qtBridge[name].connect(callback);
  }

  function hasHost() { return !!qtBridge; }

  window.Bridge = {
    init: init,
    call: call,
    host: host,
    on: on,
    hasHost: hasHost,
    ApiError: ApiError,
    getLastTrace: function () { return lastTrace; },
  };
})();
