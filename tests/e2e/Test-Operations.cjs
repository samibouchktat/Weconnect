
const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { chromium, request } = require('../../apps/frontend/node_modules/playwright');

async function run() {
  const base = process.env.WE_CONNECT_RECIPE_URL;
  const emailAdmin = process.env.WE_CONNECT_RECIPE_ADMIN;
  const passwordAdmin = process.env.WE_CONNECT_RECIPE_PASSWORD;
  assert.ok(base && emailAdmin && passwordAdmin, 'Configurer les variables de la pile de recette.');
  const api = await request.newContext({ baseURL: base, extraHTTPHeaders: { Origin: base } });
  let browser;
  try {
    const adminResponse = await api.post('/api/v1/auth/login', {
      data: { email: emailAdmin, password: passwordAdmin },
    });
    assert.equal(adminResponse.status(), 200);
    const adminToken = { Authorization: 'Bearer ' + (await adminResponse.json()).access_token };
    const email = 'audit-browser-' + randomUUID() + '@example.org';
    const password = randomUUID();
    const created = await api.post('/api/v1/users', {
      headers: adminToken,
      data: { email, password, first_name: 'Recette', last_name: 'Chromium' },
    });
    assert.equal(created.status(), 201);
    const clientId = (await created.json()).id;
    const audit = await api.get('/api/v1/admin/audit?action=user.created', { headers: adminToken });
    assert.equal(audit.status(), 200);
    const event = (await audit.json()).find(row => row.resource_id === clientId);
    assert.ok(event);

    browser = await chromium.launch({
      headless: true,
      executablePath: process.env.WE_CONNECT_RECIPE_CHROMIUM || undefined,
    });
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const admin = await context.newPage();
    const client = await context.newPage();
    const errors = [];
    for (const page of [admin, client]) {
      page.setDefaultTimeout(12000);
      page.on('pageerror', error => errors.push(error.message));
    }

    async function signIn(page, login, secret, heading) {
      await page.goto(base + '/connexion');
      await page.getByLabel('Adresse e-mail', { exact: true }).fill(login);
      await page.getByLabel('Mot de passe', { exact: true }).fill(secret);
      await page.getByRole('button', { name: 'Se connecter', exact: true }).click();
      await page.getByRole('heading', { name: heading, exact: true }).waitFor();
    }

    await signIn(admin, emailAdmin, passwordAdmin, 'Administration');
    await signIn(client, email, password, 'Espace client');
    await admin.getByRole('navigation').getByRole('link', { name: 'Audit et livraisons' }).click();
    await admin.getByRole('heading', { name: 'Livraisons de notifications' }).waitFor();
    await admin.getByRole('heading', { name: 'E-mails', exact: true }).waitFor();
    const journal = admin.getByRole('region', { name: 'Journal d’audit' });
    await journal.getByLabel('Opération', { exact: true }).fill('user.created');
    await journal.getByLabel('Identifiant de corrélation').fill(event.correlation_id);
    const loaded = admin.waitForResponse(response => {
      const url = new URL(response.url());
      return url.pathname === '/api/v1/admin/audit' &&
        url.searchParams.get('correlation_id') === event.correlation_id && response.ok();
    });
    await journal.getByRole('button', { name: 'Filtrer le journal' }).click();
    await loaded;
    await admin.waitForFunction(() => document.querySelectorAll('#audit-log ~ details').length === 1);
    await journal.locator('summary').filter({ hasText: 'user.created' }).click();
    await journal.getByText(event.correlation_id, { exact: true }).waitFor();
    assert.equal(await journal.locator('details').count(), 1);
    assert.equal(await journal.getByText(email, { exact: true }).count(), 0);
    await admin.setViewportSize({ width: 375, height: 812 });
    assert.equal(await admin.evaluate(() => document.documentElement.scrollWidth), 375);

    await client.goto(base + '/administration/audit');
    await client.getByRole('heading', { name: 'Espace client', exact: true }).waitFor();
    assert.equal(await client.getByRole('navigation').getByText('Audit et livraisons').count(), 0);
    await admin.reload();
    await admin.getByRole('heading', { name: 'Audit et livraisons', exact: true }).waitFor();
    assert.deepEqual(errors, []);
    console.log('Chromium : audit filtré, livraison agrégée, mobile, séparation client/admin et rechargement.');
  } finally {
    if (browser) await browser.close();
    await api.dispose();
  }
}

run().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
