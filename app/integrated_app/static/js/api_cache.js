/* ===== API Cache Module ===== */
(function() {
    var cache = new Map();
    var defaultTTL = 30000;
    var maxCacheSize = 50;

    function cloneData(data) {
        try { return JSON.parse(JSON.stringify(data)); } catch (e) { return data; }
    }

    function getCacheKey(url, options) {
        var method = (options && options.method ? options.method : 'GET').toUpperCase();
        // 仅缓存 GET：POST/PUT/DELETE 的副作用不应被缓存命中跳过
        var key = method + ' ' + url;
        if (options && options.headers) {
            try { key += '|' + JSON.stringify(options.headers); } catch (e) {}
        }
        if (options && options.body) {
            key += '|' + options.body;
        }
        return key;
    }

    function get(url, options, ttl) {
        var opts = options || {};
        var method = (opts.method || 'GET').toUpperCase();
        if (method !== 'GET') {
            return fetchJson(url, opts);
        }
        var cacheKey = getCacheKey(url, opts);
        var now = Date.now();
        var cached = cache.get(cacheKey);

        if (cached && now - cached.timestamp < (ttl || defaultTTL)) {
            return Promise.resolve(cloneData(cached.data));
        }

        return fetchJson(url, opts)
            .then(function(data) {
                if (cache.size >= maxCacheSize) {
                    var oldestKey = cache.keys().next().value;
                    cache.delete(oldestKey);
                }
                cache.set(cacheKey, {
                    data: cloneData(data),
                    timestamp: now
                });
                return data;
            });
    }

    function invalidate(pattern) {
        if (!pattern) {
            cache.clear();
            return;
        }
        var regex;
        try { regex = new RegExp(pattern); } catch (e) { return; }
        var keysToDelete = [];
        cache.forEach(function(_, key) {
            if (regex.test(key)) {
                keysToDelete.push(key);
            }
        });
        keysToDelete.forEach(function(key) {
            cache.delete(key);
        });
    }

    function getStats() {
        return {
            size: cache.size,
            maxSize: maxCacheSize
        };
    }

    // 统一的 JSON API 请求包装（P2-4）：校验 response.ok，
    // 避免 403 CSRF / 5xx HTML 响应被 .json() 转成笼统的「发送失败」。
    function fetchJson(url, options) {
        return fetch(url, options).then(function (response) {
            return response.text().then(function (text) {
                var data = null;
                try { data = text ? JSON.parse(text) : null; } catch (e) {}
                if (!response.ok) {
                    var msg = (data && (data.message || data.detail)) || ('HTTP ' + response.status);
                    throw new Error(msg);
                }
                return data;
            });
        });
    }

    window.apiFetchJson = fetchJson;

    window.ApiCache = {
        get: get,
        invalidate: invalidate,
        getStats: getStats,
        setDefaultTTL: function(ttl) { defaultTTL = ttl; },
        setMaxSize: function(size) { maxCacheSize = size; }
    };
})();
