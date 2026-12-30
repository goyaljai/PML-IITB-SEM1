/* Debug-only, one ordinary browser form search. No cron, CSV or API keys.
 * Capture is optional and created exclusively with mode 0600.
 * Usage: node probe_browser_flights.cjs BOM DEL 2027-01-07 /tmp/new-capture.json
 * PLAYWRIGHT_MODULE and CHROMIUM_EXECUTABLE must point to existing installs.
 */
const fs = require('node:fs');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const [origin, destination, date, capture] = process.argv.slice(2);
if (!/^[A-Z]{3}$/.test(origin || '') || !/^[A-Z]{3}$/.test(destination || '') ||
    !/^\d{4}-\d{2}-\d{2}$/.test(date || '')) {
  throw new Error('Expected ORIGIN DESTINATION YYYY-MM-DD [new capture path]');
}
const departure = new Date(date + 'T12:00:00Z');
if (!Number.isFinite(departure.getTime()) || departure.toISOString().slice(0,10) !== date) {
  throw new Error('Invalid departure date');
}

async function main() {
  const browser = await chromium.launch({
    headless: process.env.PML_BROWSER_HEADLESS !== '0', executablePath: process.env.CHROMIUM_EXECUTABLE,
    args: ['--no-sandbox'], timeout: 15000,
  });
  const deadline = setTimeout(() => { browser.close().catch(() => {}); }, 45000);
  const responses = [];
  const pending = [];
  const started = Date.now();
  let page;
  let stage = 'launch';
  try {
    page = await browser.newPage({locale:'en-US'});
    page.setDefaultTimeout(8000);
    page.on('response', response => {
      if (new URL(response.url()).pathname.endsWith('/GetShoppingResults')) {
        pending.push(response.text().then(text => {
          responses.push({status:response.status(), text});
        }).catch(() => {}));
      }
    });
    stage = 'navigate';
    await page.goto('https://www.google.com/travel/flights?hl=en&curr=INR', {
      waitUntil:'domcontentloaded', timeout:20000,
    });
    for (const [name, code] of [['Where from?', origin], ['Where to?', destination]]) {
      stage = 'select ' + code;
      await page.getByRole('combobox', {name, exact:false}).first().fill(code);
      await page.getByRole('option', {name:new RegExp('\\('+code+'\\)')}).first().click();
    }
    stage = 'trip type';
    await page.getByRole('combobox').filter({hasText:'Round trip'}).click();
    await page.getByRole('option',{name:'One way',exact:true}).click();
    const input = page.getByRole('textbox',{name:'Departure',exact:true});
    stage = 'departure date';
    await input.click();
    const dayLabel = departure.toLocaleDateString('en-US', {
      timeZone:'UTC',weekday:'long',month:'long',day:'numeric',year:'numeric',
    });
    await page.locator('[aria-label^="'+dayLabel+'"]').first().click();
    const done = page.getByRole('button',{name:/^Done\. Search for one-way/});
    await done.click();
    stage = 'submit';
    await page.getByRole('button',{name:'Search',exact:true}).click();
    stage = 'results';
    await page.waitForFunction(() => /\d+ results returned\.|Oops, something went wrong\.|No flights found/.test(document.body.innerText), { }, {timeout:20000});
    await Promise.all(pending);
    const body = await page.locator('body').innerText();
    const count = body.match(/(\d+) results returned\./);
    const report = {
      source:'normal_browser_form', origin,destination,date,currency:'INR',
      cabin:'economy',adults:1,observed_at:new Date().toISOString(),
      elapsed_ms:Date.now()-started, visible_result_count:count ? Number(count[1]) : null,
      visible_service_error:body.includes('Oops, something went wrong.'),
      responses:responses.map(r=>({status:r.status,bytes:r.text.length})),
    };
    if (capture) fs.writeFileSync(capture,JSON.stringify({...report,responses}),{flag:'wx',mode:0o600});
    console.log(JSON.stringify(report,null,2));
    if (!count || Number(count[1]) === 0) process.exitCode=2;
  } catch (error) {
    const location = new URL(page?.url() || 'about:blank');
    // Never log query strings, cookies, request headers or challenge tokens.
    console.error(JSON.stringify({
      source:'normal_browser_form',origin,destination,date,stage,
      error_type:error.name,error:String(error.message).split('\n')[0],
      final_host:location.hostname,final_path:location.pathname,
      bot_check:location.hostname === 'www.google.com' && location.pathname.startsWith('/sorry/'),
    }));
    if (capture && page && !page.isClosed()) {
      const options = await page.getByRole('option').evaluateAll(es => es.map(e => ({
        text:e.innerText, label:e.getAttribute('aria-label'),
      }))).catch(() => []);
      fs.writeFileSync(capture, JSON.stringify({stage,options}),{flag:'wx',mode:0o600});
    }
    process.exitCode=1;
  } finally {
    clearTimeout(deadline);
    await browser.close();
  }
}
main().catch(error=>{
  console.error(JSON.stringify({error_type:error.name,error:String(error.message).split('\n')[0]}));
  process.exitCode=1;
});
