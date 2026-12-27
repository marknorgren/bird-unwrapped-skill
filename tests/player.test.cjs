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

test("sunrise rankings use the reviewed take and label gaps at phone width", async () => {
    const browser = await chromium.launch({headless:true, args:["--mute-audio"]});
    try {
        const page = await browser.newPage({offline:true, viewport:{width:320, height:740}});
        page.setDefaultTimeout(8000);
        await page.goto(pathToFileURL(resolve(__dirname, "..", "demo", "dawn", "index.html")).href);
        assert.equal(await page.locator("#sunrise").isVisible(), false);
        // Synthetic rankings are test input only. The published sampler has no sunrise calendar.
        await page.evaluate(()=>showSunrise({mornings:5, rows:[
            {bird:"Song Sparrow", first:3, days:3, events:4, clip:0},
            {bird:"Barn Swallow", first:2, days:5, events:6},
            {bird:"American Goldfinch", first:0, days:3, events:10, clip:2}
        ]}));
        const top = page.locator("#morningLeaders li").first();
        assert.equal(await top.locator("strong").textContent(), "Song Sparrow");
        const choices = page.locator("#dawnTabs button");
        await choices.nth(1).press("Space");
        assert.equal(await top.locator(".hint").textContent(), "No dawn clip");
        assert.equal(await top.locator("button").count(), 0);
        await choices.nth(2).press("Enter");
        assert.equal(await top.locator("strong").textContent(), "American Goldfinch");
        await top.locator("button").press("Enter");
        await page.waitForFunction(()=>document.querySelector("#clip").currentTime>0);
        assert.equal(await page.evaluate(()=>{
            const book=JSON.parse(document.querySelector("#book").textContent);
            return document.querySelector("#clip").getAttribute("src")===book.clips[2].audio;
        }),true);
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    } finally {
        await browser.close();
    }
});
