// Optional integration test. Use the local Playwright installation and its bundled Chromium.
const {test} = require("node:test");
const assert = require("node:assert/strict");
const {resolve} = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");

for (const theme of ["night", "dawn"]) {
    test(theme + " samples and enlarged portraits follow the selected passage", async () => {
        const browser = await chromium.launch({headless:true, args:["--mute-audio"]});
        try {
            const page = await browser.newPage({offline:true});
            page.setDefaultTimeout(10000);
            const file = resolve(__dirname, "..", "demo", theme, "index.html");
            await page.goto(pathToFileURL(file).href);
            const cues = page.locator("#guideRows button");
            // The demo uses exactly one matching excerpt for each cue, in play order.
            assert.equal(await cues.count(), 3);
            for (let i = 0; i < 3; i++) {
                await page.locator("#guideOpen").click();
                await cues.nth(i).click();
                await page.waitForFunction(n => document.querySelector("#state").textContent
                    .startsWith("Now calling · " + n + " of "), i + 1);
                const sample = page.locator("#sample");
                assert.equal(await sample.getAttribute("data-index"), String(i));
                await sample.click();
                await page.waitForFunction(() => document.querySelector("#clip").currentTime > 0);
                assert.equal(await page.evaluate(index => {
                    const data = JSON.parse(document.querySelector("#book").textContent);
                    return document.querySelector("#clip").getAttribute("src") === data.clips[index].audio;
                }, i), true);
                await page.locator("#stop").click();
                await page.locator("#zoom").click();
                assert.equal(await page.locator("#playPhoto").getAttribute("data-index"), String(i));
                await page.keyboard.press("Escape");
            }
        } finally {
            await browser.close();
        }
    });
}
