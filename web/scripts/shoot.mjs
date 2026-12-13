import { mkdir } from "node:fs/promises";
import puppeteer from "puppeteer-core";

const base = process.argv[2] ?? "http://127.0.0.1:8765/";
const outDir = process.argv[3] ?? "/opt/cursor/artifacts";
await mkdir(outDir, { recursive: true });

const shots = [
  { name: "restatement-radar-desktop-dark", width: 1440, height: 810, theme: "dark", hero: true },
  { name: "restatement-radar-desktop-paper", width: 1440, height: 810, theme: "paper", hero: true },
  { name: "restatement-radar-mobile-dark", width: 390, height: 844, theme: "dark", hero: false },
  { name: "restatement-radar-mobile-paper", width: 390, height: 844, theme: "paper", hero: false },
];

const browser = await puppeteer.launch({
  headless: true,
  executablePath: "/usr/bin/google-chrome",
  args: ["--no-sandbox", "--hide-scrollbars", "--font-render-hinting=none"],
});

const problems = [];

async function prepare(page, shot) {
  await page.setViewport({ width: shot.width, height: shot.height, deviceScaleFactor: 2 });
  const url = new URL(base);
  if (shot.hero) url.searchParams.set("hero", "1");
  await page.goto(url.toString(), { waitUntil: "networkidle0" });
  await page.waitForSelector("[data-ready='true']");
  if (shot.theme === "paper") {
    await page.click("[data-theme-toggle]");
    await page.waitForFunction(() => document.documentElement.dataset.theme === "paper");
  }
  await page.evaluate(() => document.fonts.ready);
  await new Promise((resolve) => setTimeout(resolve, 300));
}

function inspect(hero) {
  function insideScrollport(element) {
    let parent = element.parentElement;
    while (parent) {
      const overflow = getComputedStyle(parent).overflowX;
      if (overflow === "auto" || overflow === "scroll") return true;
      parent = parent.parentElement;
    }
    return false;
  }
  function label(element) {
    const name = element.getAttribute("data-slot") || element.className || element.tagName;
    return String(name).slice(0, 48);
  }
  const vw = document.documentElement.clientWidth;
  const vh = document.documentElement.clientHeight;
  const out = [];
  const doc = document.documentElement;
  if (doc.scrollWidth > vw + 1) out.push(`XDOC ${doc.scrollWidth}x${vw}`);
  if (hero && doc.scrollHeight > vh + 1) out.push(`YDOC ${doc.scrollHeight}x${vh}`);
  for (const element of document.querySelectorAll("body *")) {
    if (element.closest("svg") || element.closest(".sr-only")) continue;
    if (element.tagName === "INPUT" || element.tagName === "TEXTAREA") continue;
    const style = getComputedStyle(element);
    if (style.display === "none" || style.visibility === "hidden") continue;
    const rect = element.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    if (rect.right > vw + 1 && !insideScrollport(element)) {
      out.push(`OUT ${label(element)} ${Math.round(rect.right)}`);
    }
    if (hero && rect.bottom > vh + 1 && rect.top < vh) {
      out.push(`CLIP ${label(element)} ${Math.round(rect.bottom)}`);
    }
    const scrolls = style.overflowX === "auto" || style.overflowX === "scroll";
    if (element.scrollWidth > element.clientWidth + 2 && style.overflowX !== "visible" && !scrolls && element.clientWidth > 0) {
      out.push(`XOVF ${element.className} ${(element.textContent || "").trim().slice(0, 40)}`);
    }
  }
  const header = document.querySelector(".ledger th.who.savant");
  const value = document.querySelector(".ledger td[data-col='savant']");
  if (header && value) {
    const headerBox = header.getBoundingClientRect();
    const valueBox = value.getBoundingClientRect();
    if (Math.abs(headerBox.right - valueBox.right) > 2) {
      out.push(`GRID ${Math.round(headerBox.right)} vs ${Math.round(valueBox.right)}`);
    }
  } else {
    out.push("GRID missing");
  }
  const text = document.body.innerText;
  if (!text.toLowerCase().includes("[sample fixture]")) out.push("MISSING SAMPLE TAG");
  if (!text.includes("147")) out.push("MISSING 147");
  if (text.includes("0001838987")) out.push("FORBIDDEN CIK");
  return out.slice(0, 20);
}

try {
  const page = await browser.newPage();
  for (const shot of shots) {
    await prepare(page, shot);
    const issues = await page.evaluate(inspect, shot.hero);
    const line = issues.length ? issues.join(" | ") : "clean";
    console.log(`${shot.name} ${line}`);
    if (issues.length) problems.push(shot.name);
    await page.screenshot({ path: `${outDir}/${shot.name}.png` });
  }

  await prepare(page, shots[0]);
  const flow = await page.evaluate(async () => {
    const notes = [];
    document.querySelector("button[data-para='p1']")?.click();
    await new Promise((resolve) => setTimeout(resolve, 80));
    const para = document.querySelector(".note [data-para='p1']");
    notes.push(para && para.classList.contains("on") ? "ledger-ok" : "ledger-miss");
    const sheets = [...document.querySelectorAll("[data-sheet]")].map((node) => node.getAttribute("data-sheet"));
    notes.push(sheets.includes("amend") ? "postcutoff-changed" : "postcutoff-ignored");
    document.querySelector("[data-case-trigger]")?.click();
    await new Promise((resolve) => setTimeout(resolve, 80));
    document.querySelector("[data-case-id='RR-01']")?.click();
    await new Promise((resolve) => setTimeout(resolve, 80));
    const body = document.body.innerText;
    notes.push(body.includes("0000007084") ? "adm-cik" : "adm-missing");
    notes.push(body.includes("2024-01-21") ? "adm-cutoff" : "cutoff-missing");
    notes.push(body.includes("0001838987") ? "forbidden-shown" : "forbidden-absent");
    notes.push(body.includes("Nutrition intersegment sales") ? "adm-pair" : "pair-missing");
    document.querySelector("[data-case-trigger]")?.click();
    await new Promise((resolve) => setTimeout(resolve, 80));
    document.querySelector("[data-case-id='RR-04']")?.click();
    await new Promise((resolve) => setTimeout(resolve, 80));
    const spwr = document.body.innerText;
    notes.push(spwr.includes("0000867773") ? "legacy-cik" : "legacy-missing");
    notes.push(spwr.includes("0001838987") ? "live-cik-shown" : "live-cik-absent");
    document.querySelector("[data-case-trigger]")?.click();
    await new Promise((resolve) => setTimeout(resolve, 80));
    document.querySelector("[data-case-id='RR-C03']")?.click();
    await new Promise((resolve) => setTimeout(resolve, 80));
    const control = document.body.innerText;
    notes.push(control.includes("0000886128") ? "control-cik" : "control-missing");
    notes.push(control.includes("No-restatement control") ? "control-copy" : "control-copy-missing");
    notes.push(control.includes("NO ITEM 4.02 IN SUBMISSIONS") ? "control-blade" : "control-blade-missing");
    notes.push(control.includes("0001838987") ? "live-cik-shown" : "control-live-absent");
    return notes;
  });
  console.log(`flow ${flow.join(" ")}`);
  if (flow.some((item) => item.endsWith("miss") || item.endsWith("missing") || item.endsWith("changed") || item.endsWith("shown"))) {
    problems.push("flow");
  }
} finally {
  await browser.close();
}

if (problems.length) {
  process.exitCode = 1;
}
