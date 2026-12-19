// Optional end-to-end test. Requires playwright-core and a Chromium executable with H.264 support.
// All media, state, comments and approvals stay inside the temporary workspace.
const { chromium } = require("playwright-core");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const root = path.resolve(__dirname, ".."),
  ws = fs.realpathSync(fs.mkdtempSync(path.join(require("node:os").tmpdir(), "studio-e2e-")));
const env = { ...process.env, RAWCUT_WORKSPACE: ws, RAWCUT_USER_CONFIG: path.join(ws, "test.json") };
const run = (...args) => execFileSync(path.join(root, "bin/rawcut"), args, { env, encoding: "utf8" }).trim();
(async () => {
  run("init", "--workspace", ws, "--no-remember");
  run("new-project", "Motion Study");
  let draft = path.join(ws, "04_OUTPUT", "Motion Study", "Drafts", "motion_v001_preview.mp4");
  execFileSync(
    path.join(root, ".venv/bin/python"),
    [
      "-c",
      `from rawcut.fixtures import _ff
from pathlib import Path
import sys,os,time
for v in (1,2):
    p=Path(sys.argv[1].replace("v001",f"v{v:03d}"))
    _ff("-f","lavfi","-i",f"testsrc2=s=640x360:r=24:d={4+v}","-f","lavfi","-i",f"sine=d={4+v}","-c:v","libx264","-c:a","aac",p)
    os.utime(p,(time.time()-10,)*2)`,
      draft,
    ],
    { env: { ...env, PYTHONPATH: path.join(root, "scripts") } },
  );
  let browser;
  try {
    const url = run("dashboard", "--no-open", "--port", "0");
    browser = await chromium.launch({ executablePath: process.env.CHROME, headless: true });
    const page = await browser.newPage({ viewport: { width: 1440, height: 960 } }),
      errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.status() + " " + r.url().split("/").at(-1));
    });
    page.setDefaultTimeout(15000);
    const click = (t) => page.getByRole("button", { name: t, exact: true }).first().click();
    const text = (t) => page.getByText(t, { exact: true }).first();
    await page.goto(url);
    const expectTheme = async (view, name) => {
      await view.locator("main").waitFor();
      await view.locator('html[data-theme="' + name + '"]').waitFor();
      const scheme = await view.evaluate(() => getComputedStyle(document.documentElement).colorScheme);
      assert.equal(scheme, name === "Light" ? "light" : "dark");
    };
    await expectTheme(page, "Light");
    await click("AI Editor");
    const editor = page.locator("dialog");
    await editor.getByText("What should we change?").waitFor();
    assert.equal(await editor.getByTitle("Editing project").inputValue(), "Motion Study");
    await editor.getByTitle("Editor action").selectOption("export");
    assert.ok(await editor.getByRole("button", { name: "Export final" }).isDisabled());
    await editor.getByTitle("Editor action").selectOption("feedback");
    assert.ok(await editor.getByRole("button", { name: "Apply feedback" }).isDisabled());
    await editor.getByTitle("Editor action").selectOption("edit");
    await click("Draft a 15-second reel");
    assert.match(await editor.getByLabel("Message Claude").inputValue(), /15-second/);
    await click("Close");
    await click("Switch to dark mode");
    await expectTheme(page, "Charcoal");
    await page.locator("nav").getByText("Settings", { exact: true }).click();
    await page.getByTitle("Theme", { exact: true }).selectOption("Midnight");
    await page.reload();
    await expectTheme(page, "Midnight");
    const other = await browser.newPage();
    await other.goto(url);
    await expectTheme(other, "Light");
    await other.close();
    await click("Switch to light mode");
    await click("Switch to dark mode");
    await expectTheme(page, "Midnight");
    await click("Switch to light mode");
    await page.goto(url + "#Home");
    await click("Upload footage");
    await page.locator("input[type=file]").first().setInputFiles(draft);
    await click("Import 1 files");
    await page
      .getByText(/01_RAW_CLIPS.*100%/)
      .first()
      .waitFor();
    await click("Close");
    await click("Open review");
    await page.waitForFunction(() => document.querySelector("video")?.readyState >= 2);
    await page.locator(".rail").click({ position: { x: 300, y: 40 } });
    await page.waitForFunction(
      () => document.querySelector("video").currentTime > 1 && !document.querySelector("video").seeking,
    );
    await click("Rectangle");
    let r = await page.locator("canvas").boundingBox();
    await page.mouse.move(r.x + 100, r.y + 70);
    await page.mouse.down();
    await page.mouse.move(r.x + 240, r.y + 160);
    await page.mouse.up();
    await page.getByPlaceholder("Add a comment…").fill("टेक्स्ट थोड़ा बड़ा करो");
    await click("Save comment");
    await page.locator(".comment .annotation").waitFor();
    await click("Edit");
    await page.locator(".comment textarea").first().fill("Increase text size");
    await click("Save");
    await page.locator(".comment p").getByText("Increase text size").waitFor();
    await click("Delete");
    await click("Undo delete");
    await page.locator(".comment p").waitFor();
    await click("Prepare Revision Brief");
    await click("Mark ready for revision");
    await text("pending").waitFor();
    assert.match(run("context", "-p", "Motion Study"), /Increase text size/);
    await click("Compare");
    await page.locator("dialog video").last().waitFor();
    await page.locator("dialog").getByText("Play / pause", { exact: true }).click();
    await page.waitForFunction(() =>
      [...document.querySelectorAll("dialog video")].every((v) => v.currentTime > 0),
    );
    await click("Close");
    await page.locator(".tabs").getByText("Versions", { exact: true }).click();
    await page.locator(".tabs .selected small").getByText("2", { exact: true }).waitFor();
    assert.equal(await page.locator(".content h1").count(), 0);
    for (const key of [
      "Projects",
      "Media Library",
      "References",
      "Assets",
      "Review & Feedback",
      "Exports",
      "Learning",
      "Analytics",
      "Settings",
    ]) {
      await page.locator("nav").getByText(key, { exact: true }).click();
      await page.locator("header h1").filter({ hasText: key }).waitFor();
      assert.equal(await page.locator("main h1").count(), 1);
      assert.equal(await page.locator(".content h2").getByText(key, { exact: true }).count(), 0);
      if (["References", "Assets", "Media Library", "Exports"].includes(key)) {
        const count = page.locator("header h1 small");
        const search = page.getByPlaceholder("Search files or tags");
        await count.waitFor();
        const total = await count.innerText();
        assert.match(total, /^\d+$/);
        if (key === "Media Library") assert.ok(Number(total) > 0);
        await search.fill("no-match-92f80");
        assert.equal(await count.innerText(), "0");
        await search.clear();
        assert.equal(await count.innerText(), total);
      }
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(url + "#Home");
    await click("Open review");
    await page.locator(".stage").waitFor();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(errors, []);
    console.log("Studio browser checks passed");
  } finally {
    if (browser) await browser.close();
    run("dashboard", "--stop");
    fs.rmSync(ws, { recursive: true, force: true });
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
