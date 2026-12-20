import { chromium } from 'playwright-core'; import fs from 'fs';
const O = process.argv[2]; fs.mkdirSync(O, { recursive: true });
const b = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', args: ['--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] });
const sizes = (process.argv[3] || '744x1133,768x1024,820x1180,1024x1366,1024x768,1133x744,1180x820,1366x1024,1024x690,507x1024,390x844,1366x768').split(',');
for (const z of sizes) { const [w, h] = z.split('x').map(Number);
  const p = await (await b.newContext({ viewport: { width: w, height: h }, hasTouch: true })).newPage(); const out = []; p.on('pageerror', e => out.push('ERR ' + e.message));
  const shot = async (n) => { await p.waitForTimeout(150); await p.screenshot({ path: `${O}/${z}-${n}.png` });
    const r = await p.evaluate(() => { const W = innerWidth, H = innerHeight, bad = []; const vis = e => e.getClientRects().length;
      if (document.documentElement.scrollWidth > W + 1) bad.push('ngang ' + document.documentElement.scrollWidth); if (document.documentElement.scrollHeight > H + 1) bad.push('trang cao ' + document.documentElement.scrollHeight);
      for (const e of document.querySelectorAll('*')) { if (!vis(e)) continue; const s = getComputedStyle(e); if (/auto|scroll/.test(s.overflowY) && e.scrollHeight > e.clientHeight + 2) bad.push('cuộn ' + (e.id || e.className) + ' ' + (e.scrollHeight - e.clientHeight)); }
      for (const e of document.querySelectorAll('button,textarea,input,select')) { if (!vis(e)) continue; const q = e.getBoundingClientRect(); if (q.right > W + 1 || q.left < -1) bad.push('tràn ' + (e.id || e.textContent.slice(0, 20))); if (q.height < 43.5) bad.push('thấp ' + (e.id || e.textContent.trim().slice(0, 20)) + ' ' + q.height.toFixed(0)); if (e.scrollWidth > e.clientWidth + 2 && e.tagName == 'BUTTON') bad.push('chữ tràn ' + (e.id || e.textContent.slice(0, 20))); }
      return bad; }); if (r.length) out.push(n + ': ' + r.join(', ')); };
  await p.goto('http://127.0.0.1:8460/?camera=phone'); await p.waitForSelector('#home-extras:not([hidden])'); await shot('home');
  await p.click('#home-avatar'); await p.waitForFunction(() => document.getElementById('avatar-loading').hidden, null, { timeout: 60000 }); await p.click('#avatar-samples button:nth-child(4)'); await p.waitForTimeout(2500); await shot('avatar');
  await p.click('#avatar-back'); await p.click('#home-quick'); await shot('quick'); await p.click('#quick-back');
  if (await p.isHidden('#home-page')) await p.click('#conversation-back').catch(() => {});
  await p.click('#open-conversation'); await p.click('#open-text'); await p.fill('#text-draft', 'Tôi là bác sĩ, tôi sẽ giúp đỡ bạn'); await p.click('#commit-text'); await shot('conv');
  await p.click('#show-opposite'); await shot('presenter'); await p.click('#presenter-back');
  await p.click('#open-sign'); await p.waitForTimeout(900); await shot('sign'); await p.click('#toggle'); await p.waitForSelector('#conversation-page:not([hidden])', { timeout: 9000 }).catch(() => out.push('sign chưa về'));
  await p.goto('http://127.0.0.1:8460/web/symptom.html'); await p.waitForSelector('[data-region="abdomen"]'); await shot('sym1');
  await p.locator('.zone[data-region="abdomen"]').click(); await p.click('[data-action="after-region"]'); await shot('sym2'); await p.click('[data-symptom="pain"]'); await shot('sym3'); await p.click('[data-impact="sleep"]'); await shot('sym4'); await p.click('[data-action="save"]'); await shot('sym5'); await p.click('[data-action="present"]'); await shot('sym6');
  console.log(z, out.length ? '\n  ' + out.join('\n  ') : 'sạch'); await p.context().close(); }
await b.close();
