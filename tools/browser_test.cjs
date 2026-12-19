// Exercise only the isolated demo. No real camera frames are read by this test.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
(async () => {
  const browser = await chromium.launch({
    channel: process.env.BROWSER_CHANNEL || "msedge",
    headless: true,
  });
  const errors = [];
  try {
    const p = await browser.newPage({ ignoreHTTPSErrors: true });
    p.setDefaultTimeout(9000);
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("console", (e) => {
      if (e.type() === "error") errors.push(e.text());
    });
    await p.goto("https://127.0.0.1:9444/");
    const demo = await p.evaluate(
      async () => (await (await fetch("/api/session")).json()).demo,
    );
    assert.ok(demo);
    await p.fill(
      "#password",
      fs
        .readFileSync(path.resolve(__dirname, "../.demo/admin.txt"), "utf8")
        .trim(),
    );
    await p.click("#login button[type=submit]");
    await p.waitForFunction(
      () => document.getElementById("frame").naturalWidth > 0,
    );
    const settings = await p.evaluate(
      async () => (await (await fetch("/api/status")).json()).settings,
    );
    try {
      for (const width of [320, 360, 390, 430, 680, 768, 1024, 1440]) {
        await p.setViewportSize({ width, height: 960 });
        for (const name of ["live", "history", "settings"]) {
          await p.click("nav [data-tab=" + name + "]");
          assert.ok(
            await p.evaluate(
              () => document.documentElement.scrollWidth <= innerWidth,
            ),
            "overflow " + width + name,
          );
          if (name === "live")
            assert.ok(
              await p
                .locator("#talk")
                .evaluate((e) => e.scrollWidth <= e.clientWidth + 1),
              "talk " + width,
            );
        }
      }
      assert.equal(
        await p.textContent("#thresholdValue"),
        Math.round(settings.threshold * 100) + "%",
      );
      await p.click('[data-draw="mask"]');
      const r = await p.locator("#editor").boundingBox();
      await p.mouse.move(r.x + 12, r.y + 15);
      await p.mouse.down();
      await p.mouse.move(r.x + 160, r.y + 90, { steps: 6 });
      await p.mouse.up();
      await p.click("#config button[type=submit]");
      await p.waitForFunction(
        () => document.getElementById("frame").naturalWidth > 0,
      );
      await p.waitForFunction(
        async () => !!(await (await fetch("/api/status")).json()).settings.mask,
      );
      await p.click("#privacy");
      await p.waitForSelector("#resume");
      assert.equal(
        await p.evaluate(async () => (await fetch("/api/live")).status),
        204,
      );
      await p.click("#resume");
      await p.waitForFunction(
        () => document.getElementById("frame").naturalWidth > 0,
      );
      await p.click("#detect");
      await p.click("#zoom");
      await p.click("#more");
      await p.click(".card");
      await p.waitForFunction(
        () => document.getElementById("movie").currentTime > 0.1,
      );
      assert.equal(
        await p.locator("#movie").evaluate((e) => e.videoWidth),
        640,
      );
      await p.click("#star");
      await p.click("#star");
      await p.click("#close");
      await p.selectOption("#filter", "pet");
      await p.waitForFunction(
        () =>
          document.querySelectorAll(".card").length > 0 &&
          [...document.querySelectorAll(".card")].every((c) =>
            c.textContent.includes("宠物"),
          ),
      );
    } finally {
      await p.evaluate(
        async (s) =>
          fetch("/api/settings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(s),
          }).then((r) => r.ok),
        settings,
      );
    }
    await p.click("#exit");
    await p.waitForSelector("#login");
    assert.deepEqual(errors, []);
    console.log(
      "Demo passed: 8 widths, 3 tabs, mask, privacy, video, star, filter, logout",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
