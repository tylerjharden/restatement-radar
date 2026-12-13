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
  await page.goto(base, { waitUntil: "networkidle0" });
  await page.waitForSelector("[data-ready='true']");
  if (shot.theme === "paper") {
    await page.click("header button.pill");
    await page.waitForFunction(() => document.documentElement.dataset.theme === "paper");
  }
  await page.evaluate(() => document.fonts.ready);
  await new Promise((resolve) => setTimeout(resolve, 300));
}

function insideScrollport(element) {
  let parent = element.parentElement;
  while (parent) {
    const overflow = getComputedStyle(parent).overflowX;
    if (overflow === "auto" || overflow === "scroll") return true;
    parent = parent.parentElement;
  }
  return false;
}

function inspect(hero) {
  const vw = document.documentElement.clientWidth;
  const vh = document.documentElement.clientHeight;
  const out = [];
  const doc = document.documentElement;
  if (doc.scrollWidth > vw + 1) out.push(`XDOC ${doc.scrollWidth}x${vw}`);
  if (hero && doc.scrollHeight > vh + 1) out.push(`YDOC ${doc.scrollHeight}x${vh}`);
  for (const element of document.querySelectorAll("body *")) {
    if (element.closest("svg")) continue;
    const style = getComputedStyle(element);
    if (style.display === "none" || style.visibility === "hidden") continue;
    const rect = element.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    if (rect.right > vw + 1 && !insideScrollport(element)) {
      out.push(`OUT ${element.className} ${Math.round(rect.right)}`);
    }
    if (hero && rect.bottom > vh + 1 && rect.top < vh) {
      out.push(`CLIP ${element.className} ${Math.round(rect.bottom)}`);
    }
    const scrolls = style.overflowX === "auto" || style.overflowX === "scroll";
    if (element.scrollWidth > element.clientWidth + 2 && style.overflowX !== "visible" && !scrolls && element.clientWidth > 0) {
      out.push(`XOVF ${element.className} ${(element.textContent || "").trim().slice(0, 40)}`);
    }
  }
  const cells = [...document.querySelectorAll(hero ? ".strip .sgrid > div" : ".scard .sgrid > div")];
  if (cells.length >= 8 && hero) {
    const header = cells[1].getBoundingClientRect();
    const value = cells[7].getBoundingClientRect();
    if (Math.abs(header.left - value.left) > 2) {
      out.push(`GRID ${header.left} vs ${value.left}`);
    }
  }
  const text = document.body.innerText;
  if (!text.includes("[SAMPLE FIXTURE]")) out.push("MISSING SAMPLE TAG");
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
    document.querySelectorAll(".ledger button.item")[1].click();
    await new Promise((resolve) => setTimeout(resolve, 80));
    const selected = document.querySelector("#p1");
    notes.push(selected && selected.classList.contains("on") ? "ledger-ok" : "ledger-miss");
    document.querySelector(".diffwrap .ph button").click();
    await new Promise((resolve) => setTimeout(resolve, 80));
    notes.push(document.querySelector(".panes.unified") ? "unified-ok" : "unified-miss");
    const before = document.querySelector(".ledger .ph .lbl").textContent;
    const post = [...document.querySelectorAll("svg text")].find((node) => node.textContent.includes("10-K/A"));
    post?.parentElement?.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    const after = document.querySelector(".ledger .ph .lbl").textContent;
    notes.push(before === after ? "postcutoff-ignored" : "postcutoff-changed");
    const select = document.querySelector("select");
    select.value = "RR-01";
    select.dispatchEvent(new Event("change", { bubbles: true }));
    await new Promise((resolve) => setTimeout(resolve, 50));
    const body = document.body.innerText;
    notes.push(body.includes("0000007084") ? "adm-cik" : "adm-missing");
    notes.push(body.includes("2024-01-21") ? "adm-cutoff" : "cutoff-missing");
    notes.push(body.includes("0001838987") ? "forbidden-shown" : "forbidden-absent");
    notes.push(body.includes("Nutrition intersegment sales") ? "adm-pair" : "pair-missing");
    select.value = "RR-04";
    select.dispatchEvent(new Event("change", { bubbles: true }));
    await new Promise((resolve) => setTimeout(resolve, 50));
    const spwr = document.body.innerText;
    notes.push(spwr.includes("0000867773") ? "legacy-cik" : "legacy-missing");
    notes.push(spwr.includes("0001838987") ? "live-cik-shown" : "live-cik-absent");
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
