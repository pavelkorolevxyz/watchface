// Draws the real band images for a chosen state. The widget rules mirror face/simulate.py:
// an image list shows the frame for the exact value, else the nearest lower one; a number
// widget lays out digit images with the band's alignment and leading-zero rules.
(() => {
  const FACE = window.FACE;
  const $ = id => document.getElementById(id);
  const canvas = $("screen");
  const ctx = canvas.getContext("2d");
  // Layers are stacked at their own size, like on the band, then the finished frame is scaled
  // once. Scaling each layer separately left seams where a stencil meets the block under it.
  const frame = document.createElement("canvas");
  const fctx = frame.getContext("2d");
  const images = new Map();

  const MAX_HR = 190;  // only for picking a zone on this page; the band uses the wearer's own
  // Heart rate zone (data source 1022) as Mi Create documents it. 0 is rest.
  const ZONES = [[0.9, 1, "limit"], [0.8, 2, "anaerobic"], [0.7, 3, "aerobic"], [0.6, 4, "fat burning"], [0.5, 5, "warm-up"]];

  function load(src) {
    if (!images.has(src)) {
      images.set(src, new Promise((resolve, reject) => {
        const im = new Image();
        im.onload = () => resolve(im);
        im.onerror = () => reject(new Error(`missing ${src}`));
        im.src = "face/" + src;
      }));
    }
    return images.get(src);
  }

  function pick(frames, v) {
    let best = null;
    for (const f of frames) if (f[0] <= v && (!best || f[0] > best[0])) best = f;
    return (best || frames[0])[1];
  }

  // Returns [[src, x, y], ...] for one screen at the given data source values.
  function layout(widgets, values) {
    const out = [];
    for (const w of widgets) {
      if (w.shape === 30) out.push([w.bitmap, w.x, w.y]);
      else if (w.shape === 31) out.push([pick(w.frames, values[w.src] ?? 0), w.x, w.y]);
      else if (w.shape === 32) {
        const v = values[w.src] ?? 0;
        let text = String(Math.abs(v));
        if (w.blanking) text = text.padStart(w.digits, "0");
        if (v < 0) text = "-" + text;
        out.push({ number: w, text });
      }
    }
    return out;
  }

  let drawn = 0;
  async function draw(values, mode) {
    const id = ++drawn;
    const items = layout(mode === "aod" ? FACE.aod : FACE.main, values);
    const srcs = items.flatMap(it => Array.isArray(it) ? [it[0]] : [...it.text].map(c => it.number.glyphs[c === "-" ? 10 : +c]));
    const loaded = new Map(await Promise.all([...new Set(srcs)].map(async s => [s, await load(s)])));
    if (id !== drawn) return;  // a newer state is already on its way
    frame.width = 192 * FACE.scale;
    frame.height = 490 * FACE.scale;
    fctx.fillStyle = "#000";
    fctx.fillRect(0, 0, frame.width, frame.height);
    for (const it of items) {
      if (Array.isArray(it)) { fctx.drawImage(loaded.get(it[0]), it[1], it[2]); continue; }
      const w = it.number;
      const glyphs = [...it.text].map(c => loaded.get(w.glyphs[c === "-" ? 10 : +c]));
      const gw = glyphs[0].width, extent = gw * w.digits, width = gw * glyphs.length;
      const x0 = w.align === 0 ? w.x : w.align === 1 ? w.x + Math.floor((extent - width) / 2) : w.x + extent - width;
      glyphs.forEach((g, i) => fctx.drawImage(g, x0 + i * gw, w.y));
    }
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(frame, 0, 0, canvas.width, canvas.height);
  }

  // State from the controls.
  const pad = n => String(n).padStart(2, "0");
  function setClock(d) {
    $("time").value = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
    $("date").value = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  }
  function zoneOf(hr) {
    if (!$("workout").checked) return [0, "rest"];
    const z = ZONES.find(z => hr >= z[0] * MAX_HR);
    return z ? [z[1], z[2]] : [0, "below warm-up"];
  }

  function values() {
    const [h, m] = ($("time").value || "10:09").split(":").map(Number);
    const [y, mo, d] = ($("date").value || "2026-12-06").split("-").map(Number);
    const hr = +$("hr").value;
    return {
      "0811": h, "1011": m,
      "2012": new Date(y, mo - 1, d).getDay(), "1012": mo, "1812": d,
      "2031": +$("temp").value, "3031": +document.querySelector("input[name=weather]:checked").value,
      "0841": +$("battery").value, "0822": hr, "1022": zoneOf(hr)[0],
      "0821": +$("steps").value, "2041": $("phone").checked ? 1 : 0,
    };
  }

  function render() {
    const v = values();
    $("temp-out").textContent = `${v["2031"]}°`;
    $("battery-out").textContent = `${v["0841"]}%`;
    $("steps-out").textContent = v["0821"].toLocaleString("en-US");
    $("hr-out").textContent = v["0822"] ? `${v["0822"]} bpm, ${zoneOf(v["0822"])[1]}` : "no reading";
    const mode = document.querySelector("input[name=mode]:checked").value;
    const words = { 0: "clear", 1: "cloudy", 8: "rain", 14: "snow", 4: "storm", 18: "fog" };
    canvas.setAttribute("aria-label", mode === "aod"
      ? `Always-on screen, ${$("time").value}`
      : `Watchface: ${$("time").value}, ${v["2031"]}°, ${words[v["3031"]] ?? ""}, ${v["0821"]} steps, ` +
        `battery ${v["0841"]}%, heart rate ${$("hr-out").textContent}${v["2041"] ? "" : ", no phone"}`);
    draw(v, mode).catch(err => console.error(err));
  }

  // Size the device so the capsule fits the stage; the straps run off its edges.
  const stage = document.querySelector(".stage");
  const device = $("device");
  function fit() {
    document.documentElement.style.setProperty("--head-h", document.querySelector(".workspace-head").offsetHeight + "px");
    const s = Math.max(0.5, Math.min(1.3, (stage.clientHeight - 64) / 548, (stage.clientWidth - 40) / 250));
    device.style.setProperty("--s", s.toFixed(3));
    const px = Math.round(192 * s * (window.devicePixelRatio || 1));
    if (canvas.width !== px) { canvas.width = px; canvas.height = Math.round(px * 490 / 192); render(); }
  }

  function init() {
    if ($("live").checked) setClock(new Date());  // otherwise keep the time the browser restored
    document.querySelectorAll(".controls input, .controls select").forEach(el => el.addEventListener("input", render));
    for (const id of ["time", "date"]) $(id).addEventListener("input", () => { $("live").checked = false; });
    // Below warm-up the band keeps the rest color, so start a workout at a pace that shows a zone.
    $("workout").addEventListener("change", () => {
      if ($("workout").checked && +$("hr").value < ZONES.at(-1)[0] * MAX_HR) { $("hr").value = 140; render(); }
    });
    $("live").addEventListener("change", () => { if ($("live").checked) { setClock(new Date()); render(); } });
    document.querySelectorAll("input[name=color]").forEach(el => el.addEventListener("change", () => { device.dataset.color = el.value; }));
    // The browser restores the checked radios on reload, so take the color from them.
    device.dataset.color = document.querySelector("input[name=color]:checked").value;
    setInterval(() => {
      if (!$("live").checked) return;
      const before = $("time").value + $("date").value;
      setClock(new Date());
      if ($("time").value + $("date").value !== before) render();
    }, 1000);
    new ResizeObserver(fit).observe(stage);
    fit();
    render();
    // Warm the cache so sliders do not wait for the network.
    const all = [...FACE.main, ...FACE.aod].flatMap(w => w.bitmap ? [w.bitmap] : w.frames ? w.frames.map(f => f[1]) : w.glyphs);
    const idle = window.requestIdleCallback || (f => setTimeout(f, 300));
    idle(() => all.forEach(s => load(s).catch(() => {})));
  }

  if (!FACE) {
    document.querySelector(".stage").insertAdjacentHTML("beforeend", "<p>Face data is missing. Run <code>make site</code> first.</p>");
  } else init();
})();
