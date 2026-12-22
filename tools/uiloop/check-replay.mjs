// Offline dashboard regression. Run from the project root.
import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import path from 'node:path';
import { readFile } from 'node:fs/promises';

const browser = await chromium.launch();
try {
  for (const width of [320, 390, 1440]) {
    const page = await browser.newPage({viewport:{width,height:900}, colorScheme:width===390?'dark':'light'});
    const errors = [];
    page.on('pageerror', err => errors.push(err.message));
    await page.route('**/*', async route => {
      const url = new URL(route.request().url());
      if (url.hostname !== 'spine.test') return route.abort();
      const file = path.resolve('.' + url.pathname);
      if (!file.startsWith(process.cwd() + '/')) return route.abort();
      try { await readFile(file); await route.fulfill({path:file}); }
      catch { await route.fulfill({status:404}); }
    });
    await page.goto('http://spine.test/site/index.html?market=cbBTC');
    const summary = page.locator('#replay-check summary');
    await summary.waitFor({state:"visible",timeout:10000});
    await summary.focus({timeout:10000});
    await page.keyboard.press('Enter');
    const details = page.locator('#replay-breakdown');
    await details.waitFor({state:'visible',timeout:5000});
    const text = await details.innerText();
    for (const expected of ['0.419×','1.018×','26.3%','70.5%','$9,921,550','$6,694,333','Total modeled loss']) assert.ok(text.includes(expected),text);
    assert.equal(await details.evaluate(el=>el.scrollWidth <= el.clientWidth+1),true);
    assert.equal(await details.locator('a').count(),3);
    await summary.evaluate(el=>el.scrollIntoView({block:'start'}));
    assert.ok((await summary.boundingBox()).y >= (await page.locator('.workspace-toolbar').boundingBox()).y + (await page.locator('.workspace-toolbar').boundingBox()).height - 1);
    if (process.env.UILOOP_ARTIFACTS) await page.screenshot({path:path.join(process.env.UILOOP_ARTIFACTS,width+'-audit.png')});
    await page.selectOption('#selected-market','WETH');
    await page.waitForFunction(()=>document.querySelector('#replay-breakdown').textContent.includes('not been run for WETH'));
    assert.doesNotMatch(await details.innerText(), /June 2026b/);
    assert.deepEqual(errors,[]);
    console.log(width, 'keyboard, repayment split, width, market change passed');
    await page.close();
  }
} finally { await browser.close(); }
