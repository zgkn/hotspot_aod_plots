"""The period selector of the map and the layers it drives, as HTML + JSON data + JavaScript (no libraries besides Leaflet).

A control at the top left chooses what the daytime-hotspot and AOD layers show: a single date (the latest day when the page opens) or a
date range.
* hotspots: every daytime detection of the days in the period (both satellites, repeats within 500 m included; a fire seen on two days is drawn twice), on one canvas;
* AOD: the mean of the daily AOD grids of the days in the period that have one, drawn as a coloured image;
* the night layer shows the newest night, as before, with the same canvas;
* the cloud layer (off until it is ticked in the layer menu) shows the mean cloud fraction of the days, as a white veil.
The days come from small files next to the page (data/fires_YYYYMMDD.json, data/aod_YYYYMMDD.png) that are loaded when needed.
Clicking a hotspot opens its popup (with links to Google Maps) and not the trend chart of the area under it.
"""
import json

MAX_DAYS = 30                                    # a range may cover all the days the control offers (script.AOD_DAYS)

STYLE = """
<style>
.pp-box { background: rgba(20,20,20,.88); color: #fff; font: 11px Arial, sans-serif; border: 1px solid #444; border-radius: 6px;
          padding: 8px 10px; width: 222px; box-sizing: border-box; box-shadow: 0 0 15px rgba(0,0,0,.6); }
.pp-box .pp-t { display: flex; align-items: center; gap: 6px; width: 100%; margin: 0 0 5px; padding: 0; background: none; border: 0;
                color: #fff; font: 700 12px Arial, sans-serif; text-align: left; cursor: pointer; }
.pp-box .pp-t .pp-car { margin-left: auto; color: #aaa; }
.pp-box.pp-min { width: auto; max-width: 222px; padding: 6px 9px; }
.pp-box.pp-min .pp-t { margin: 0; }
.pp-box.pp-min .pp-body { display: none; }
.pp-btns { display: flex; gap: 4px; margin-bottom: 5px; }
.pp-btns button { flex: 1; background: #2a2a2a; color: #ddd; border: 1px solid #555; border-radius: 4px; padding: 5px 2px;
                  font: 11px Arial, sans-serif; cursor: pointer; line-height: 1.15; }
.pp-btns button.on { background: #0e4a52; border-color: #4dd0e1; color: #fff; }
.pp-range, .pp-one { display: none; grid-template-columns: 34px 1fr; gap: 4px 6px; align-items: center; margin-bottom: 5px; }
.pp-range.show, .pp-one.show { display: grid; }
.pp-range input, .pp-one input { background: #222; color: #fff; border: 1px solid #555; border-radius: 4px; padding: 3px 4px; min-width: 0;
                  font: 11px Arial, sans-serif; color-scheme: dark; }
.pp-st { color: #bbb; line-height: 1.35; }
.pp-st b { color: #fff; }
.pp-cl { color: #bbb; line-height: 1.35; }
.aod-img { image-rendering: auto; }
.pp-out { margin: 4px 0 2px; color: #bbb; line-height: 1.3; }
.pp-out .pp-ol { display: flex; flex-wrap: wrap; gap: 2px 9px; margin-top: 2px; }
.pp-out label { display: inline-flex; align-items: center; gap: 3px; color: #fff; cursor: pointer; white-space: nowrap; }
.pp-out input { margin: 0; }
.pp-copy { margin-top: 5px; padding: 4px 9px; background: #f2f2f2; color: #222; border: 1px solid #999; border-radius: 4px;
           font: 12px Arial, sans-serif; cursor: pointer; }
.pp-copy:active { background: #ddd; }
.pp-copy.ok { background: #d8f0d8; border-color: #5a9a5a; }
@media (max-width: 760px) {
    .pp-box { width: 198px; padding: 6px 8px; font-size: 10px; }
    .pp-box.pp-min { max-width: 198px; }
    .pp-btns button { font-size: 10px; padding: 5px 1px; }
}
</style>
"""

# __MAP__, __DAYGROUP__, __NIGHTGROUP__, __AODGROUP__, __CLOUDGROUP__ are replaced by the names of the Leaflet objects
SCRIPT = r"""
window.addEventListener('load', function () {
    var map = __MAP__, dayGroup = __DAYGROUP__, nightGroup = __NIGHTGROUP__, aodGroup = __AODGROUP__, cloudGroup = __CLOUDGROUP__;
    var D = JSON.parse(document.getElementById('period-data').textContent);
    var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    var S = D.domain[0], W = D.domain[1], N = D.domain[2], E = D.domain[3];
    if (window.matchMedia('(max-width: 760px)').matches) D.maxDays = Math.min(D.maxDays, 14);       // the fine AOD grids are heavy for a phone
    var BLANK = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';
    var firesCache = {}, gridCache = {}, seq = 0, lastCloudDays = [], cloudSeq = 0;

    function ymd(iso) { return iso.replace(/-/g, ''); }
    function addDays(iso, n) { var d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); }
    function dayCount(a, b) { return Math.round((Date.parse(b + 'T00:00:00Z') - Date.parse(a + 'T00:00:00Z')) / 864e5) + 1; }
    function label(iso) { var p = iso.split('-'); return (+p[2]) + ' ' + MONTHS[+p[1] - 1] + ' ' + p[0]; }
    function span(a, b) { return a === b ? label(a) : label(a) + ' &ndash; ' + label(b); }
    function between(list, a, b) { return list.filter(function (x) { return x >= a && x <= b; }); }

    // ---- the day files --------------------------------------------------------------------------------------------------
    function loadFires(iso) {
        if (!firesCache[iso]) firesCache[iso] = fetch('data/fires_' + ymd(iso) + '.json').then(function (r) {
            if (!r.ok) throw new Error('HTTP ' + r.status);
            return r.json();
        });
        return firesCache[iso];
    }
    function gridDims(kind) { return kind === 'cloud' ? [D.cnx, D.cny] : [D.nx, D.ny]; }       // the AOD grid is finer than the cloud grid
    function loadGrid(kind, iso) {               // data/aod_YYYYMMDD.png or data/cloud_YYYYMMDD.png: one grey level per cell, 255 = no data
        var cache = gridCache[kind] || (gridCache[kind] = {});
        if (!cache[iso]) cache[iso] = new Promise(function (res, rej) {
            var im = new Image();
            im.onload = function () {
                var c = document.createElement('canvas'), gx = gridDims(kind)[0], gy = gridDims(kind)[1];
                c.width = gx; c.height = gy;
                var x = c.getContext('2d', {willReadFrequently: true});
                x.drawImage(im, 0, 0);
                var px = x.getImageData(0, 0, gx, gy).data, g = new Uint8Array(gx * gy);
                for (var i = 0; i < g.length; i++) g[i] = px[4 * i];
                res(g);
            };
            im.onerror = function () { rej(new Error('image')); };
            im.src = 'data/' + kind + '_' + ymd(iso) + '.png';
        });
        return cache[iso];
    }
    function assemble(parts) {                   // [{iso, doc}] -> one set of arrays; day = index into dates
        var n = 0, o = 0;
        parts.forEach(function (p) { n += p.doc.n; });
        var d = {n: n, lat: new Float64Array(n), lon: new Float64Array(n), frp: new Float32Array(n), sat: new Uint8Array(n),
                 day: new Uint8Array(n), dates: parts.map(function (p) { return p.iso; })};
        parts.forEach(function (p, k) {
            for (var i = 0; i < p.doc.n; i++, o++) {
                d.lat[o] = p.doc.lat[i] / 1e4; d.lon[o] = p.doc.lon[i] / 1e4; d.frp[o] = p.doc.frp[i] / 10; d.sat[o] = p.doc.sat[i]; d.day[o] = k;
            }
        });
        return d;
    }

    // ---- the hotspots: one canvas per layer, drawn from the arrays -----------------------------------------------------
    var HotLayer = L.Layer.extend({
        initialize: function (pane, z, night) { this._pane = pane; this._z = z; this._night = night; this._data = null; this._n = 0; },
        onAdd: function (m) {
            this._map = m;
            if (!m.getPane(this._pane)) { var p = m.createPane(this._pane); p.style.zIndex = this._z; p.style.pointerEvents = 'none'; }
            this._c = L.DomUtil.create('canvas', '', m.getPane(this._pane));
            this._c.style.pointerEvents = 'none';
            m.on('moveend zoomend resize', this._draw, this);
            m.on('zoomstart', this._clear, this);
            this._draw();
        },
        onRemove: function (m) {
            m.off('moveend zoomend resize', this._draw, this);
            m.off('zoomstart', this._clear, this);
            L.DomUtil.remove(this._c);
            this._c = null; this._map = null; this._n = 0;
        },
        setData: function (d) {
            var ord = new Uint32Array(d.n), i;
            for (i = 0; i < d.n; i++) ord[i] = i;
            ord.sort(function (a, b) { return d.frp[a] - d.frp[b]; });      // the strongest fires are drawn last, on top
            this._data = d; this._ord = ord;
            this._draw();
        },
        _clear: function () {
            if (this._c) this._c.getContext('2d').clearRect(0, 0, this._c.width, this._c.height);
            this._n = 0;
        },
        _draw: function () {
            var m = this._map, c = this._c, d = this._data;
            if (!m || !c) return;
            var size = m.getSize(), dpr = window.devicePixelRatio || 1;
            c.width = size.x * dpr; c.height = size.y * dpr; c.style.width = size.x + 'px'; c.style.height = size.y + 'px';
            L.DomUtil.setPosition(c, m.containerPointToLayerPoint([0, 0]));
            this._n = 0;
            if (!d || !d.n) return;
            var g = c.getContext('2d'); g.scale(dpr, dpr);
            var b = m.getBounds().pad(0.05), s = b.getSouth(), n = b.getNorth(), w = b.getWest(), e = b.getEast();
            var fast = d.n > 30000;                  // a long range has hundreds of thousands of pixels: small squares, one path per colour
            var k = d.n > 8000 ? Math.max(fast ? 0.3 : 0.45, Math.sqrt(8000 / d.n)) : 1;      // smaller circles when there are very many
            var sx = this._sx = new Float32Array(d.n), sy = this._sy = new Float32Array(d.n), sr = this._sr = new Float32Array(d.n),
                si = this._si = new Uint32Array(d.n), cnt = 0, col = '';
            g.globalAlpha = 0.85; g.lineWidth = k < 1 ? 1 : 2;
            for (var j = 0; j < d.n; j++) {
                var i = this._ord[j], la = d.lat[i], lo = d.lon[i];
                if (la < s || la > n || lo < w || lo > e) continue;
                var pt = m.latLngToContainerPoint([la, lo]), f = d.frp[i], r = Math.min(14, Math.max(6, f / 6)) * k;
                var cl = f < 10 ? '#FFD700' : (f < 50 ? '#FF8C00' : '#FF4500');
                if (cl !== col) {
                    if (fast && col) g.fill();           // the pixels are sorted by FRP, so each colour is one run
                    col = cl; g.fillStyle = cl; g.strokeStyle = cl;
                    if (fast) g.beginPath();
                }
                if (fast) g.rect(pt.x - r, pt.y - r, 2 * r, 2 * r);
                else { g.beginPath(); g.arc(pt.x, pt.y, r, 0, 6.2832); g.fill(); g.stroke(); }
                sx[cnt] = pt.x; sy[cnt] = pt.y; sr[cnt] = r; si[cnt] = i; cnt++;
            }
            if (fast && col) g.fill();
            this._n = cnt;
        },
        hit: function (pt) {                     // the hotspot under a point of the map (a few pixels of tolerance), or null
            var best = -1, bd = 1e9;
            for (var j = this._n - 1; j >= 0; j--) {          // the one drawn last is on top
                var dx = this._sx[j] - pt.x, dy = this._sy[j] - pt.y, dd = Math.sqrt(dx * dx + dy * dy);
                if (dd <= this._sr[j] + 3) return this._si[j];
                if (dd < bd && dd <= this._sr[j] + 14) { bd = dd; best = j; }
            }
            return best >= 0 ? this._si[best] : null;
        }
    });
    var dayLayer = new HotLayer('hotDay', 420, false), nightLayer = new HotLayer('hotNight', 430, true);
    window.__periodLayers = {day: dayLayer, night: nightLayer};      // for tests and the console
    dayGroup.addLayer(dayLayer);
    nightGroup.addLayer(nightLayer);
    var aodImg = L.imageOverlay(BLANK, [[S, W], [N, E]], {interactive: false, className: 'aod-img'});
    aodGroup.addLayer(aodImg);
    var cloudImg = L.imageOverlay(BLANK, [[S, W], [N, E]], {interactive: false, className: 'aod-img'});
    cloudGroup.addLayer(cloudImg);

    function popupHtml(layer, i) {
        var d = layer._data, la = d.lat[i], lo = d.lon[i], at = la.toFixed(5) + ',' + lo.toFixed(5);
        return '<b>' + (layer._night ? '&#127756; Night pass ' : '&#128752;&#65039; ') + D.sats[d.sat[i]] + '</b><br>' + label(d.dates[d.day[i]]) +
            '<br>Lat: ' + la.toFixed(3) + '<br>Lon: ' + lo.toFixed(3) + '<br>FRP: <b>' + d.frp[i].toFixed(1) + ' MW</b>' +
            '<br><a href="https://www.google.com/maps/search/?api=1&query=' + at + '" target="_blank" rel="noopener">&#128205; Open in Google Maps</a>' +
            '<br><a href="https://www.google.com/maps/@?api=1&map_action=map&center=' + at + '&zoom=16&basemap=satellite" target="_blank" rel="noopener">' +
            '&#128752;&#65039; Google Maps satellite view</a>' +
            '<br><button type="button" class="pp-copy" data-ll="' + la.toFixed(5) + ', ' + lo.toFixed(5) + '">&#128203; Copy lat, lon</button>';
    }
    function copyText(text, done, fail) {        // the clipboard API needs a secure page (the published one is); the fallback covers the rest
        function fallback() {
            var ta = document.createElement('textarea');
            ta.value = text; ta.setAttribute('readonly', ''); ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
            document.body.appendChild(ta); ta.focus(); ta.select();
            var ok = false;
            try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
            document.body.removeChild(ta);
            if (ok) done(); else fail();
        }
        if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(done, fallback);
        else fallback();
    }
    map.on('popupopen', function () { document.body.classList.add('popup-open'); });      // the legend steps aside on a phone (CSS)
    map.on('popupclose', function () { document.body.classList.remove('popup-open'); });
    map.on('popupopen', function (e) {           // the copy button of a hotspot popup
        var el = e.popup.getElement(), btn = el && el.querySelector('.pp-copy');
        if (!btn) return;
        btn.addEventListener('click', function () {
            var text = btn.getAttribute('data-ll'), label0 = btn.innerHTML;
            copyText(text, function () {
                btn.classList.add('ok'); btn.innerHTML = '&#10003; Copied ' + text;
                setTimeout(function () { btn.classList.remove('ok'); btn.innerHTML = label0; }, 2500);
            }, function () {                     // copying is blocked: show the text so it can be selected by hand
                btn.innerHTML = text; btn.style.userSelect = 'text';
            });
        });
    });
    map.on('click', function (e) {               // registered before the area handler: a hotspot wins over the area under it
        var layers = [nightLayer, dayLayer];
        for (var k = 0; k < layers.length; k++) {
            var ly = layers[k], i = ly._map ? ly.hit(e.containerPoint) : null;
            if (i !== null) {
                if (e.originalEvent) e.originalEvent.__hot = true;
                var d = ly._data;
                L.popup({maxWidth: 220}).setLatLng([d.lat[i], d.lon[i]]).setContent(popupHtml(ly, i)).openOn(map);
                return;
            }
        }
    });

    // night: the newest night, from the page itself
    if (D.night && D.night.n) nightLayer.setData(assemble([{iso: D.night.date, doc: D.night}]));

    // ---- click readout: the AOD value of the cell under a click or tap (the mean on screen), while the AOD layer is on -----------
    var aodLabel = '', readTimer = null;
    function aodReadout(ll) {
        var step = (N - S) / D.ny, col = Math.floor((ll.lng - W) / step), row = Math.floor((N - ll.lat) / step), body;
        if (!lastMean || col < 0 || col >= D.nx || row < 0 || row >= D.ny) return;
        var v = lastMean[row * D.nx + col];
        body = (v < 0 ? '<b>No AOD here</b><br><span style="color:#666">cloud, no satellite pass, or outside the data</span>'
                      : '<b>AOD ' + v.toFixed(2) + '</b>' + (v >= 5 - 1e-6 ? ' <span style="color:#666">(top of the retrieval range)</span>' : ''))
             + '<br><span style="color:#666">' + aodLabel + '<br>' + Math.abs(ll.lat).toFixed(3) + (ll.lat < 0 ? '\u00b0S, ' : '\u00b0N, ') + ll.lng.toFixed(3) + '\u00b0E</span>';
        L.popup({maxWidth: 220}).setLatLng(ll).setContent(body).openOn(map);
    }
    map.on('click', function (e) {               // after the hotspot handler: a hotspot's own popup wins
        if (e.originalEvent && e.originalEvent.__hot) return;
        clearTimeout(readTimer);
        if (!map.hasLayer(aodGroup)) return;
        readTimer = setTimeout(function () { aodReadout(e.latlng); }, 260);      // not on the first tap of a double-tap zoom
    });
    map.on('dblclick', function () { clearTimeout(readTimer); });
    window.__aodReadout = aodReadout;            // for tests

    // ---- the AOD of the period: the mean of the daily grids ---------------------------------------------------------------
    // flat colours: one per AOD_BAND of AOD, on a fixed scale of 0 to AOD_TOP (the same on every day), picked evenly from the turbo ramp
    var AOD_BAND = 0.2, AOD_TOP = 5, AOD_NB = Math.round(AOD_TOP / AOD_BAND);
    function bandOf(v) { return Math.max(0, Math.min(AOD_NB - 1, Math.floor(v / AOD_BAND + 1e-6))); }
    function bandColour(b) { return D.cmap[Math.min(255, Math.round((0.08 + 0.89 * (b + 0.5) / AOD_NB) * 255))]; }
    function legendBar() {                       // the legend bar is the bands themselves, evenly spaced, with the numbers under them
        var bar = document.getElementById('aod-bar'), tk = document.getElementById('aod-ticks'), stops = [], b, l;
        if (bar) {
            for (b = 0; b < AOD_NB; b++) {
                l = bandColour(b); var c = 'rgb(' + l[0] + ',' + l[1] + ',' + l[2] + ')';
                stops.push(c + ' ' + (b / AOD_NB * 100) + '%', c + ' ' + ((b + 1) / AOD_NB * 100) + '%');
            }
            bar.style.background = 'linear-gradient(to right,' + stops.join(',') + ')';
        }
        if (tk) {
            tk.innerHTML = '';
            for (var t = 0; t <= AOD_TOP + 1e-9; t += 0.5) {
                var sp = document.createElement('span'); sp.textContent = t;
                sp.style.cssText = 'position:absolute;top:0;transform:translateX(-50%);left:' + Math.max(3, Math.min(97, t / AOD_TOP * 100)) + '%';
                tk.appendChild(sp);
            }
        }
    }
    // Leaflet stretches an image evenly in Web Mercator, but the grids are even in latitude: re-sample the rows so that every row
    // lands at its true latitude (without this the colours sit up to 60 km too far north in the middle of the region).
    function mercY(d) { return Math.log(Math.tan(Math.PI / 4 + d * Math.PI / 360)); }
    function toMercator(c) {
        var w = c.width, h = c.height, src = c.getContext('2d').getImageData(0, 0, w, h).data;
        var o = document.createElement('canvas'); o.width = w; o.height = h;
        var ox = o.getContext('2d'), out = ox.createImageData(w, h), dst = out.data, yS = mercY(S), yN = mercY(N), j;
        for (j = 0; j < h; j++) {
            var lat = (2 * Math.atan(Math.exp(yN - (j + 0.5) / h * (yN - yS))) - Math.PI / 2) * 180 / Math.PI;
            var r = Math.max(0, Math.min(h - 1, Math.floor((N - lat) / (N - S) * h)));
            dst.set(src.subarray(r * w * 4, (r + 1) * w * 4), j * w * 4);
        }
        ox.putImageData(out, 0, 0);
        return o;
    }
    function renderAod(grids) {
        var n = D.nx * D.ny, sum = new Float32Array(n), cnt = new Uint8Array(n), i;
        grids.forEach(function (g) { for (i = 0; i < n; i++) { var v = g[i]; if (v !== 255) { sum[i] += v; cnt[i]++; } } });
        var c = document.createElement('canvas'); c.width = D.nx; c.height = D.ny;
        var x = c.getContext('2d'), img = x.createImageData(D.nx, D.ny), px = img.data;
        for (i = 0; i < n; i++) {
            if (!cnt[i]) continue;
            var lut = bandColour(bandOf(sum[i] / cnt[i] * D.aodStep));
            px[4 * i] = lut[0]; px[4 * i + 1] = lut[1]; px[4 * i + 2] = lut[2]; px[4 * i + 3] = 205;
        }
        x.putImageData(img, 0, 0);
        aodImg.setUrl(grids.length ? toMercator(c).toDataURL('image/png') : BLANK);
        if (grids.length) legendBar();
        lastMean = null;
        if (grids.length) {
            var mean = new Float32Array(n);
            for (i = 0; i < n; i++) mean[i] = cnt[i] ? sum[i] / cnt[i] * D.aodStep : -1;      // -1: no AOD in this cell
            lastMean = mean;
        }
        drawOutlines();
        return grids.length ? AOD_TOP : null;
    }

    // ---- outlines of the areas at or above an AOD level (the mean AOD on screen), on the cell edges of the grid ---------------
    var OUT_LEVELS = [0.5, 1, 2, 3, 4, 5], OUT_MIN_CELLS = Math.max(3, Math.round(12 * Math.pow(0.025 / ((N - S) / D.ny), 2))), lastMean = null;      // about 75 km2 at 0.025 degree
    var OUT_WEIGHT = {0.5: 1.2, 1: 1.5, 2: 1.9, 3: 2.3, 4: 2.7, 5: 3.1};
    var OUT_ON = {0.5: false, 1: true, 2: true, 3: true, 4: false, 5: false};
    if (!map.getPane('aodOut')) { var op = map.createPane('aodOut'); op.style.zIndex = 415; op.style.pointerEvents = 'none'; }
    var outRenderer = L.canvas({pane: 'aodOut'}), outGroup = L.layerGroup();
    aodGroup.addLayer(outGroup);
    // The lines are contours of the AOD smoothed a little (about 3 km, gaps in the data are bridged only where data is close), drawn
    // with marching squares, so they follow the colours instead of the pixel noise; open where there is no data nearby.
    var lastSmooth = null;
    function smoothField(mean) {              // normalised Gaussian smoothing: {v: value, ok: 1 where enough data is near}
        var nx = D.nx, ny = D.ny, n = nx * ny, R = 3, k = [], ks = 0, j, i, r, c;
        for (j = -R; j <= R; j++) { var w = Math.exp(-j * j / 4.5); k.push(w); ks += w; }
        var num = new Float32Array(n), den = new Float32Array(n), tn = new Float32Array(n), td = new Float32Array(n);
        for (r = 0; r < ny; r++) {                // along the columns
            var o = r * nx;
            for (c = 0; c < nx; c++) {
                var sn = 0, sd = 0;
                for (j = -R; j <= R; j++) {
                    var cc = c + j; if (cc < 0 || cc >= nx) continue;
                    var v = mean[o + cc]; if (v < 0) continue;
                    sn += k[j + R] * v; sd += k[j + R];
                }
                tn[o + c] = sn; td[o + c] = sd;
            }
        }
        for (r = 0; r < ny; r++) {                // along the rows
            for (c = 0; c < nx; c++) {
                var sn2 = 0, sd2 = 0;
                for (j = -R; j <= R; j++) {
                    var rr = r + j; if (rr < 0 || rr >= ny) continue;
                    var idx = rr * nx + c; sn2 += k[j + R] * tn[idx]; sd2 += k[j + R] * td[idx];
                }
                i = r * nx + c; num[i] = sn2; den[i] = sd2;
            }
        }
        var full = ks * ks, ok = new Uint8Array(n), v2 = num;
        for (i = 0; i < n; i++) { if (den[i] >= 0.4 * full) { ok[i] = 1; v2[i] = num[i] / den[i]; } }
        return {v: v2, ok: ok};
    }
    function outlineSegments(mean, lv) {      // [[[lat, lon], [lat, lon]], ...]
        if (!lastSmooth || lastSmooth.src !== mean) lastSmooth = Object.assign(smoothField(mean), {src: mean});
        var f = lastSmooth.v, okf = lastSmooth.ok, nx = D.nx, ny = D.ny, n = nx * ny, i, r, c;
        var val = f;
        // areas with fewer than OUT_MIN_CELLS cells at or above the level are speckle: treated as below
        var lab = new Int32Array(n), stack = new Int32Array(n), small = new Uint8Array(n), members = [];
        for (i = 0; i < n; i++) {
            if (lab[i] || !okf[i] || f[i] < lv) continue;
            var sp = 0, cnt2 = 0; stack[sp++] = i; lab[i] = 1; members.length = 0;
            while (sp) {
                var q = stack[--sp]; cnt2++; if (cnt2 <= OUT_MIN_CELLS) members.push(q);
                r = (q / nx) | 0; c = q - r * nx;
                if (c > 0 && !lab[q - 1] && okf[q - 1] && f[q - 1] >= lv) { lab[q - 1] = 1; stack[sp++] = q - 1; }
                if (c < nx - 1 && !lab[q + 1] && okf[q + 1] && f[q + 1] >= lv) { lab[q + 1] = 1; stack[sp++] = q + 1; }
                if (r > 0 && !lab[q - nx] && okf[q - nx] && f[q - nx] >= lv) { lab[q - nx] = 1; stack[sp++] = q - nx; }
                if (r < ny - 1 && !lab[q + nx] && okf[q + nx] && f[q + nx] >= lv) { lab[q + nx] = 1; stack[sp++] = q + nx; }
            }
            if (cnt2 < OUT_MIN_CELLS) for (var m = 0; m < members.length; m++) small[members[m]] = 1;
        }
        var step = (N - S) / ny, segs = [];
        function la(row) { return N - (row + 0.5) * step; }
        function lo(col) { return W + (col + 0.5) * step; }
        function g(ix) { return small[ix] ? lv - 1 : f[ix]; }
        for (r = 0; r < ny - 1; r++) {
            for (c = 0; c < nx - 1; c++) {
                var ia = r * nx + c, ib = ia + 1, id = ia + nx, ic = id + 1;
                if (!(okf[ia] && okf[ib] && okf[ic] && okf[id])) continue;
                var va = g(ia), vb = g(ib), vc = g(ic), vd = g(id);
                var code = (va >= lv ? 1 : 0) | (vb >= lv ? 2 : 0) | (vc >= lv ? 4 : 0) | (vd >= lv ? 8 : 0);
                if (code === 0 || code === 15) continue;
                var T = [la(r), lo(c) + (lv - va) / (vb - va) * step],                      // top edge (a-b)
                    Rt = [la(r) - (lv - vb) / (vc - vb) * step, lo(c + 1)],                  // right edge (b-c)
                    B = [la(r + 1), lo(c) + (lv - vd) / (vc - vd) * step],                   // bottom edge (d-c)
                    Lf = [la(r) - (lv - va) / (vd - va) * step, lo(c)];                      // left edge (a-d)
                switch (code) {
                    case 1: case 14: segs.push([Lf, T]); break;
                    case 2: case 13: segs.push([T, Rt]); break;
                    case 3: case 12: segs.push([Lf, Rt]); break;
                    case 4: case 11: segs.push([Rt, B]); break;
                    case 6: case 9: segs.push([T, B]); break;
                    case 7: case 8: segs.push([Lf, B]); break;
                    case 5: if ((va + vb + vc + vd) / 4 >= lv) { segs.push([T, Rt]); segs.push([Lf, B]); } else { segs.push([Lf, T]); segs.push([Rt, B]); } break;
                    case 10: if ((va + vb + vc + vd) / 4 >= lv) { segs.push([Lf, T]); segs.push([Rt, B]); } else { segs.push([T, Rt]); segs.push([Lf, B]); } break;
                }
            }
        }
        return segs;
    }
    function drawOutlines() {
        outGroup.clearLayers();
        if (!lastMean) return;
        OUT_LEVELS.forEach(function (lv) {
            if (!OUT_ON[lv]) return;
            var segs = outlineSegments(lastMean, lv);
            if (!segs.length) return;
            var base = {renderer: outRenderer, interactive: false, noClip: true, lineCap: 'butt'};
            outGroup.addLayer(L.polyline(segs, Object.assign({color: '#2b0a3d', weight: OUT_WEIGHT[lv] + 1.8, opacity: 0.8}, base)));
            outGroup.addLayer(L.polyline(segs, Object.assign({color: '#ff1fd0', weight: OUT_WEIGHT[lv], opacity: 1, dashArray: lv === 0.5 ? '5 4' : null}, base)));
        });
    }
    window.__aodOutlines = {field: function () { return {mean: lastMean, smooth: lastSmooth}; }, segments: function (lv) { return lastMean ? outlineSegments(lastMean, lv) : []; }, redraw: drawOutlines};   // for tests

    // ---- the cloud layer: the mean cloud fraction of the days, a white veil (loaded only while the layer is on) -----------------
    function renderCloud(grids) {
        var n = D.cnx * D.cny, sum = new Float32Array(n), cnt = new Uint8Array(n), i;
        grids.forEach(function (g) { for (i = 0; i < n; i++) { var v = g[i]; if (v !== 255) { sum[i] += v; cnt[i]++; } } });
        var c = document.createElement('canvas'); c.width = D.cnx; c.height = D.cny;
        var x = c.getContext('2d'), img = x.createImageData(D.cnx, D.cny), px = img.data;
        for (i = 0; i < n; i++) {
            if (!cnt[i]) continue;
            var f = Math.min(1, sum[i] / cnt[i] / D.cloudLevels);
            px[4 * i] = 238; px[4 * i + 1] = 243; px[4 * i + 2] = 250; px[4 * i + 3] = Math.round(215 * f);
        }
        x.putImageData(img, 0, 0);
        cloudImg.setUrl(grids.length ? toMercator(c).toDataURL('image/png') : BLANK);
    }
    function showCloud() {
        var lg = document.getElementById('lg-cloud'), info = document.querySelector('.pp-cl'), on = map.hasLayer(cloudGroup);
        if (lg) lg.style.display = on ? 'block' : 'none';
        if (!on) { if (info) info.innerHTML = ''; return; }
        var my = ++cloudSeq, days = lastCloudDays.slice(), single = state.mode === 'single';
        Promise.all(days.map(function (d) { return loadGrid('cloud', d).then(function (v) { return v; }, function () { return null; }); })).then(function (res) {
            if (my !== cloudSeq) return;
            var grids = res.filter(function (g) { return g; });
            renderCloud(grids);
            var title = document.getElementById('cloud-title');
            if (title) title.textContent = single ? (grids.length ? label(days[0]) : 'none') : 'mean of ' + grids.length + ' day' + (grids.length === 1 ? '' : 's');
            if (info) info.innerHTML = single ? 'Cloud: ' + (grids.length ? 'this date' : 'none for this date')
                : (grids.length ? 'Cloud: mean of ' + grids.length + ' of ' + lastCloudAsked + ' days' : 'Cloud: no data for these days');
        });
    }
    var lastCloudAsked = 1;
    cloudGroup.on('add', showCloud);
    cloudGroup.on('remove', showCloud);

    // ---- the control ---------------------------------------------------------------------------------------------------
    var latestAny = D.latestAod && D.latestAod > D.latestFire ? D.latestAod : D.latestFire;
    var firstDay = D.fires.length ? D.fires[0] : latestAny;
    var state = {mode: 'single'}, box, st, oneEl, dateEl, rangeEl, fromEl, toEl, btns;
    var Ctl = L.Control.extend({
        options: {position: 'topleft'},
        onAdd: function () {
            box = L.DomUtil.create('div', 'pp-box');
            box.innerHTML = '<button type="button" class="pp-t" aria-label="Show or hide the date choices">&#128197; <span class="pp-tt">Date</span><span class="pp-car">&#9662;</span></button>' +
                '<div class="pp-body"><div class="pp-btns"><button type="button" data-m="single">Single date</button>' +
                '<button type="button" data-m="range">Date range</button></div>' +
                '<div class="pp-one"><label for="pp-date">Date</label><input type="date" id="pp-date"></div>' +
                '<div class="pp-range"><label for="pp-from">From</label><input type="date" id="pp-from"><label for="pp-to">To</label><input type="date" id="pp-to"></div>' +
                '<div class="pp-st"></div><div class="pp-cl"></div>' +
                '<div class="pp-out"><span>AOD outlines: areas at or above</span><div class="pp-ol">' +
                OUT_LEVELS.map(function (lv) { return '<label><input type="checkbox" data-lv="' + lv + '"' + (OUT_ON[lv] ? ' checked' : '') + '> &ge;' + lv + '</label>'; }).join('') +
                '</div></div></div>';
            L.DomEvent.disableClickPropagation(box);
            L.DomEvent.disableScrollPropagation(box);
            return box;
        }
    });
    map.addControl(new Ctl());
    var phone = window.matchMedia('(max-width: 760px)').matches, head = box.querySelector('.pp-t');
    function fold(min) {                         // on a phone the control is a small pill until it is tapped
        box.classList.toggle('pp-min', min);
        head.querySelector('.pp-car').innerHTML = min ? '&#9662;' : '&#9652;';
    }
    head.addEventListener('click', function () { fold(!box.classList.contains('pp-min')); });
    fold(phone);
    var outEl = box.querySelector('.pp-out');
    Array.prototype.forEach.call(outEl.querySelectorAll('input'), function (b) {
        b.addEventListener('change', function () { OUT_ON[+b.getAttribute('data-lv')] = b.checked; drawOutlines(); });
    });
    function showOutRow() { outEl.style.display = map.hasLayer(aodGroup) ? '' : 'none'; }      // the row is only for the AOD layer
    aodGroup.on('add remove', showOutRow); showOutRow();
    st = box.querySelector('.pp-st'); oneEl = box.querySelector('.pp-one'); rangeEl = box.querySelector('.pp-range');
    dateEl = box.querySelector('#pp-date'); fromEl = box.querySelector('#pp-from'); toEl = box.querySelector('#pp-to');
    btns = box.querySelectorAll('.pp-btns button');
    dateEl.min = fromEl.min = toEl.min = firstDay; dateEl.max = fromEl.max = toEl.max = latestAny;
    dateEl.value = D.latestFire;                 // the page opens on the latest day

    function shortSpan(a, b) { return a === b ? label(a) : label(a).slice(0, -5) + ' &ndash; ' + label(b).slice(0, -5); }
    function setMode(mode) {
        state.mode = mode;
        Array.prototype.forEach.call(btns, function (b) { b.classList.toggle('on', b.getAttribute('data-m') === mode); });
        oneEl.classList.toggle('show', mode === 'single');
        rangeEl.classList.toggle('show', mode === 'range');
        if (mode === 'range' && !fromEl.value) { toEl.value = dateEl.value || latestAny; fromEl.value = addDays(toEl.value, -6); }
        apply();
    }
    Array.prototype.forEach.call(btns, function (b) { b.addEventListener('click', function () { setMode(b.getAttribute('data-m')); }); });
    dateEl.addEventListener('change', function () { if (state.mode === 'single') { apply(); if (phone && dateEl.value) fold(true); } });
    // the date that was not touched follows, so picking From after To (or To before From) does not swap the two
    var pendingNote = '';
    function fixRange(which) {
        var f = fromEl.value, t = toEl.value, cap = ' (a range is limited to ' + D.maxDays + ' days)';
        pendingNote = '';
        if (!f || !t) return;
        if (which === 'from') {
            if (f > t) toEl.value = f;
            else if (dayCount(f, t) > D.maxDays) { toEl.value = addDays(f, D.maxDays - 1); pendingNote = cap; }
            if (toEl.value > latestAny) toEl.value = latestAny;
        } else {
            if (t < f) fromEl.value = t;
            else if (dayCount(f, t) > D.maxDays) { fromEl.value = addDays(t, -(D.maxDays - 1)); pendingNote = cap; }
            if (fromEl.value < firstDay) fromEl.value = firstDay;
        }
    }
    fromEl.addEventListener('change', function () { if (state.mode === 'range') { fixRange('from'); apply(); } });
    toEl.addEventListener('change', function () { if (state.mode === 'range') { fixRange('to'); apply(); } });

    function apply() {
        var my = ++seq, from, to, fireDays, aodDays, note = pendingNote, one = state.mode === 'single', aodShown = '';
        pendingNote = '';
        if (one) {
            from = to = dateEl.value;
            if (!from) { st.innerHTML = 'Choose a date.'; return; }
            fireDays = D.fires.indexOf(from) >= 0 ? [from] : []; aodDays = D.aod.indexOf(from) >= 0 ? [from] : [];
            if (!aodDays.length && D.latestAod && from > D.latestAod) { aodDays = [D.latestAod]; aodShown = D.latestAod; }   // not posted yet: the newest day
            lastCloudDays = D.cloud.indexOf(from) >= 0 ? [from] : [];
        } else {
            from = fromEl.value; to = toEl.value;
            if (!from || !to) { st.innerHTML = 'Choose the first and the last day.'; return; }
            if (from > to) { var t = from; from = to; to = t; fromEl.value = from; toEl.value = to; }
            if (dayCount(from, to) > D.maxDays) { from = addDays(to, -(D.maxDays - 1)); fromEl.value = from; note = ' (a period is limited to ' + D.maxDays + ' days)'; }
            fireDays = between(D.fires, from, to); aodDays = between(D.aod, from, to);
            lastCloudDays = between(D.cloud, from, to);
        }
        lastCloudAsked = dayCount(from, to);
        map.closePopup();                        // it would point at a hotspot of the old choice
        head.querySelector('.pp-tt').innerHTML = shortSpan(from, to);
        st.innerHTML = 'Loading&hellip;';
        var settle = function (p) { return p.then(function (v) { return {ok: true, v: v}; }, function () { return {ok: false}; }); };
        Promise.all([Promise.all(fireDays.map(function (d) { return settle(loadFires(d)); })),
                     Promise.all(aodDays.map(function (d) { return settle(loadGrid('aod', d)); }))]).then(function (res) {
            if (my !== seq) return;              // a newer choice has been made meanwhile
            var fparts = [], grids = [], k;
            for (k = 0; k < fireDays.length; k++) if (res[0][k].ok) fparts.push({iso: fireDays[k], doc: res[0][k].v});
            for (k = 0; k < aodDays.length; k++) if (res[1][k].ok) grids.push(res[1][k].v);
            var fire = assemble(fparts);
            dayLayer.setData(fire);
            var top = renderAod(grids);
            var aodTitle = document.getElementById('aod-title'), aodMax = document.getElementById('aod-max');
            aodLabel = grids.length ? (one ? label(aodShown || from) : 'mean of ' + grids.length + ' day' + (grids.length === 1 ? '' : 's')) : '';
            if (aodTitle) aodTitle.textContent = one ? (grids.length ? 'AOD ' + label(aodShown || from) : 'AOD') : 'mean AOD of ' + grids.length + ' day' + (grids.length === 1 ? '' : 's');
            if (aodMax) aodMax.innerHTML = AOD_TOP.toFixed(1) + '+ (Dense Plume)';
            var failed = (fireDays.length - fparts.length) + (aodDays.length - grids.length);
            var txt;
            if (one) {
                txt = '<b>' + label(from) + '</b>: ' + (fparts.length ? fire.n.toLocaleString() + ' daytime detections' +
                      (D.partial.indexOf(from) >= 0 ? ' (partial: passes still being posted)' : '') : 'no hotspot data for this date') +
                      '<br>AOD: ' + (grids.length ? (aodShown ? 'not posted yet for this date: showing ' + label(aodShown) : 'available') : 'none for this date');
            } else {
                var asked = dayCount(from, to);
                txt = '<b>' + span(from, to) + '</b><br>' + fire.n.toLocaleString() + ' daytime detections (' + fparts.length + ' of ' + asked + ' days)<br>' +
                      (grids.length ? 'AOD: mean of ' + grids.length + ' of ' + asked + ' days' : 'AOD: no data for these days');
            }
            if (failed) txt += '<br><span style="color:#ffb74d">Could not load ' + failed + ' day file' + (failed === 1 ? '' : 's') +
                               ' (open the page from its web address).</span>';
            st.innerHTML = txt + note;
            showCloud();
        });
    }
    setMode('single');
});
"""


def period_panel(info):
    """HTML for the page: the style and the data. info: see script.py."""
    data = json.dumps({**info, "maxDays": MAX_DAYS}, separators=(",", ":"))
    return STYLE + f'<script type="application/json" id="period-data">{data}</script>'


def period_script(map_name, day_group, night_group, aod_group, cloud_group):
    return (SCRIPT.replace("__MAP__", map_name).replace("__DAYGROUP__", day_group)
            .replace("__NIGHTGROUP__", night_group).replace("__AODGROUP__", aod_group).replace("__CLOUDGROUP__", cloud_group))
