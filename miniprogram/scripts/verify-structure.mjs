import fs from "node:fs";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "..");

function assert(cond, msg) {
  if (!cond) {
    console.error(`[FAIL] ${msg}`);
    process.exit(1);
  }
}

const appJsonPath = path.join(ROOT, "app.json");
const appJson = JSON.parse(fs.readFileSync(appJsonPath, "utf8"));

const allPages = [...appJson.pages];
for (const sub of appJson.subpackages || []) {
  for (const p of sub.pages || []) {
    allPages.push(`${sub.root}/${p}`);
  }
}

assert(allPages.length === 11, `Expected 11 total pages (7 main + 4 subpackage), got ${allPages.length}`);

// 1. Check every page quartet & usingComponents references
for (const pageRel of allPages) {
  for (const ext of [".ts", ".wxml", ".wxss", ".json"]) {
    const fpath = path.join(ROOT, `${pageRel}${ext}`);
    assert(fs.existsSync(fpath), `Missing page file: ${fpath}`);
  }
  const pageJson = JSON.parse(fs.readFileSync(path.join(ROOT, `${pageRel}.json`), "utf8"));
  const pageDir = path.dirname(path.join(ROOT, `${pageRel}.json`));
  const comps = pageJson.usingComponents || {};
  for (const [compName, compRel] of Object.entries(comps)) {
    const compBase = path.resolve(pageDir, compRel);
    for (const ext of [".ts", ".wxml", ".wxss", ".json"]) {
      assert(
        fs.existsSync(`${compBase}${ext}`),
        `Component '${compName}' referenced in ${pageRel}.json missing ${compBase}${ext}`
      );
    }
  }
}

// 2. Verify AI disclaimer component is present on AI-facing pages
const aiPages = [
  "pages/recommend-result/recommend-result.wxml",
  "pages/cooking-schedule/cooking-schedule.wxml",
  "pages/recipe-detail/recipe-detail.wxml",
  "subpackages/science/pages/article-detail/article-detail.wxml",
];
for (const rel of aiPages) {
  const content = fs.readFileSync(path.join(ROOT, rel), "utf8");
  assert(content.includes("<ai-disclaimer"), `Missing <ai-disclaimer> in ${rel}`);
}

// 3. Verify TabBar icons exist and stay under WeChat's 40 KB per-icon limit
const tabList = appJson.tabBar?.list || [];
assert(tabList.length === 4, `Expected 4 tabBar items, got ${tabList.length}`);
for (const tab of tabList) {
  for (const key of ["iconPath", "selectedIconPath"]) {
    assert(typeof tab[key] === "string" && tab[key].length > 0, `Missing ${key} for tab '${tab.text}'`);
    const iconFile = path.join(ROOT, tab[key]);
    assert(fs.existsSync(iconFile), `Missing tab icon file: ${iconFile}`);
    const iconBytes = fs.statSync(iconFile).size;
    assert(iconBytes <= 40 * 1024, `Tab icon ${tab[key]} exceeds 40 KB limit (${iconBytes} bytes)`);
  }
}

// 4. Verify main-package size < 1.5 MB
const EXCLUDE_DIRS = new Set(["subpackages", "node_modules", "tests", "scripts", ".tmp-test"]);
function getDirSizeBytes(dir, isRoot = false) {
  let total = 0;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (isRoot && EXCLUDE_DIRS.has(entry.name)) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      total += getDirSizeBytes(full, false);
    } else if (entry.isFile()) {
      total += fs.statSync(full).size;
    }
  }
  return total;
}

const mainBytes = getDirSizeBytes(ROOT, true);
const mainKB = (mainBytes / 1024).toFixed(2);
assert(mainBytes < 1.5 * 1024 * 1024, `Main package exceeds 1.5MB limit: ${mainKB} KB`);

console.log(
  `[VERIFY PASS] 11 pages & 4 components verified, AI disclaimers checked, main-package source size = ${mainKB} KB (< 1536 KB).`
);
