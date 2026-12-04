// Chụp màn hình app Streamlit qua Chrome DevTools Protocol (headless). Usage: node shots.mjs <baseUrl> <outDir> <lang>
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [base, outDir, lang] = process.argv.slice(2);
const CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const PORT = 9333;
const slugs = ["home", "overview", "company", "alerts", "whatif", "verify", "kpi"];
mkdirSync(outDir, { recursive: true });
const prof = mkdtempSync(join(tmpdir(), "frshot-"));
const chrome = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${prof}`,
  "--window-size=1600,1000", "--hide-scrollbars", "--no-first-run", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function json(path, method = "GET") {
  for (let i = 0; i < 50; i++) {
    try { const r = await fetch(`http://127.0.0.1:${PORT}${path}`, { method }); return await r.json(); } catch { await sleep(200); }
  }
  throw new Error("chrome not reachable");
}

async function shot(slug) {
  const t = await json(`/json/new?about:blank`, "PUT");
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((r) => ws.addEventListener("open", r, { once: true }));
  let id = 0; const pend = new Map();
  ws.addEventListener("message", (ev) => { const m = JSON.parse(ev.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } });
  const send = (method, params = {}) => new Promise((r) => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  await send("Emulation.setDeviceMetricsOverride", { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });
  await send("Page.enable");
  await send("Page.navigate", { url: `${base}/?page=${slug}&lang=${lang}&data=synthetic` });
  // chờ Streamlit chạy xong: không còn spinner/«Running», có nội dung chính
  for (let i = 0; i < 120; i++) {
    await sleep(500);
    const r = await send("Runtime.evaluate", { expression:
      `(() => { const run = document.querySelector('[data-testid="stStatusWidget"]');
                const busy = run && /Running|Stop|Đang chạy/i.test(run.innerText);
                const spin = document.querySelector('[data-testid="stSpinner"]');
                const main = document.querySelectorAll('[data-testid="stMarkdownContainer"]').length;
                return !busy && !spin && main > 5; })()`, returnByValue: true });
    if (r.result?.result?.value) break;
  }
  await sleep(6000);   // biểu đồ Plotly và hiệu ứng vào trang
  const png = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(outDir, `${slug}.png`), Buffer.from(png.result.data, "base64"));
  ws.close();
  await fetch(`http://127.0.0.1:${PORT}/json/close/${t.id}`).catch(() => {});
  console.log("ok", slug);
}

try { await json("/json/version"); for (const s of slugs) await shot(s); } finally { chrome.kill(); }
