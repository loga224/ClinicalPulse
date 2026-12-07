import { test, expect } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
const password = () => process.env.PULSE_BROWSER_PASSWORD || readFileSync('runtime/admin-password.txt','utf8').trim();

test('outage, alert acknowledgment, incident, transaction trace, recovery and export', async ({page}) => {
  await page.goto('/');
  await page.getByLabel('Password').fill(password());
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Operations overview'})).toBeVisible();
  await expect(page.getByText('Live updates',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Simulation',exact:true}).click();
  await page.getByRole('combobox',{name:'Scenario',exact:true}).selectOption('normal');
  await page.getByRole('button',{name:'Start scenario'}).click();
  await expect(page.getByText('Running · normal')).toBeVisible();
  await page.getByRole('button',{name:'Overview',exact:true}).click();
  await expect(page.locator('.stat').filter({hasText:'Transactions'}).locator('strong')).not.toHaveText('0');
  if (process.env.PULSE_SCREENSHOTS) {
    mkdirSync('docs/screenshots',{recursive:true});
    await page.screenshot({path:'docs/screenshots/overview.png',fullPage:true,animations:'disabled'});
  }
  await page.getByRole('button',{name:'Simulation',exact:true}).click();
  await page.getByRole('combobox',{name:'Scenario',exact:true}).selectOption('outage');
  await page.getByRole('button',{name:'Start scenario'}).click();
  await expect(page.getByText('Running · outage')).toBeVisible();
  await page.getByRole('button',{name:'Interfaces',exact:true}).click();
  await expect(page.getByRole('row').filter({hasText:'Synthetic integration bus'})).toContainText('unavailable');
  await page.getByRole('button',{name:'Alerts',exact:true}).click();
  const alert = page.getByRole('row').filter({has:page.getByRole('button',{name:'Acknowledge'})}).first();
  await alert.getByRole('button',{name:'Acknowledge'}).click();
  await expect(alert).toHaveCount(0);
  await page.getByRole('button',{name:'Create incident',exact:true}).first().click();
  await expect(page.getByLabel('Title')).toHaveValue('Unavailable on demo');
  await page.getByRole('button',{name:'Create incident',exact:true}).click();
  const incident = page.getByRole('row').filter({hasText:'Unavailable on demo'}).first();
  await incident.getByRole('button',{name:'Open incident'}).click();
  await expect(page.getByText('Incident opened')).toBeVisible();
  await page.getByRole('button',{name:'Failed transactions',exact:true}).click();
  await page.getByRole('row').filter({hasText:'transport'}).first().getByRole('button',{name:'Trace',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Chronological trace'})).toBeVisible();
  await expect(page.getByRole('row').filter({hasText:'transport'}).first()).toBeVisible();
  await page.getByRole('button',{name:'Simulation',exact:true}).click();
  await page.getByRole('combobox',{name:'Scenario',exact:true}).selectOption('recovery');
  await page.getByRole('button',{name:'Start scenario'}).click();
  await expect(page.getByText('Running · recovery')).toBeVisible();
  await page.getByRole('button',{name:'Alerts',exact:true}).click();
  await expect(page.getByRole('cell',{name:'recovered',exact:true}).first()).toBeVisible();
  await page.getByRole('button',{name:'Incidents',exact:true}).click();
  await page.getByRole('row').filter({hasText:'Unavailable on demo'}).first().getByRole('button',{name:'Open incident'}).click();
  await page.getByRole('combobox',{name:'State',exact:true}).selectOption('resolved');
  await page.getByLabel('Timeline note').fill('Verified synthetic delivery recovery.');
  await page.getByLabel('Resolution summary').fill('Restored synthetic receiver.');
  await page.getByLabel('Root cause category').fill('Demo transport outage');
  await page.getByRole('button',{name:'Update incident'}).click();
  await expect(page.getByText('Verified synthetic delivery recovery.')).toBeVisible();
  if (process.env.PULSE_SCREENSHOTS) {
    await page.screenshot({path:'docs/screenshots/incident.png',fullPage:true,animations:'disabled'});
  }
  await page.getByRole('button',{name:'Performance',exact:true}).click();
  const download = page.waitForEvent('download');
  await page.getByRole('link',{name:'Export CSV'}).click();
  expect((await download).suggestedFilename()).toBe('clinicalpulse-report.csv');
  await page.getByRole('button',{name:'Simulation',exact:true}).click();
  await page.getByRole('button',{name:'Stop simulation'}).click();
  await expect(page.getByText('Stopped · recovery')).toBeVisible();
});

test('SSE reconnect refreshes observations committed while the browser is offline', async ({ page, context, request }) => {
  await page.goto('/');
  await page.getByLabel('Password').fill(password());
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await expect(page.getByText('Live updates',{exact:true})).toBeVisible();
  await expect(page.locator('.stat').filter({hasText:'Transactions'}).locator('strong')).toBeVisible();
  await context.setOffline(true);
  await expect(page.getByText('Reconnecting',{exact:true})).toBeVisible();
  expect((await request.post('/api/login',{data:{name:'admin',password:password()}})).ok()).toBeTruthy();
  const name = 'reconnect-'+Date.now();
  const issued = await request.put('/api/keys',{data:{name,source:'browser-review'}});
  expect(issued.ok()).toBeTruthy();
  const { token } = await issued.json();
  try {
    const sent = await request.post('/api/ingest',{headers:{Authorization:'Bearer '+token},data:{
      id:name,correlation:name,interface:'fhirforge',source:'browser-review',destination:'synthetic',
      protocol:'HTTP',operation:'verification',stage:'processed',ts:new Date().toISOString(),status:'success',
    }});
    expect(sent.status()).toBe(201);
    await context.setOffline(false);
    await expect(page.getByText('Live updates',{exact:true})).toBeVisible({timeout:15000});
    const persisted = await (await request.get('/api/metrics')).json();
    await expect(page.locator('.stat').filter({hasText:'Transactions'}).locator('strong'))
      .toHaveText(new Intl.NumberFormat().format(persisted.total));
  } finally {
    await context.setOffline(false);
    await request.delete('/api/keys/'+name);
  }
});

for (const [width,height] of [[800,950],[390,844]]) {
  test('responsive console at width ' + width, async ({page}) => {
    await page.setViewportSize({width,height});
    await page.goto('/');
    await page.getByLabel('Password').fill(password());
    await page.getByRole('button',{name:'Sign in',exact:true}).click();
    await expect(page.getByRole('heading',{name:'Operations overview'})).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    if (width<761) await page.getByRole('button',{name:'Toggle navigation'}).click();
    await page.getByRole('button',{name:'Interfaces',exact:true}).click();
    await expect(page.getByRole('heading',{name:'Interface registry'})).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  });
}
