import { test, expect } from '@playwright/test';

test('Full E2E GTM Revenue Engine user journeys', async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
  });

  // Journey 1: Launch Demo Workspace -> Overview
  await page.goto('/');
  await expect(page.getByRole('button', { name: /Launch Demo Workspace/i })).toBeVisible();
  await page.getByRole('button', { name: /Launch Demo Workspace/i }).click();
  await expect(page.getByRole('heading', { name: 'Revenue Overview' })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText('DEMO DATA').first()).toBeVisible();

  // Journey 1b: ICP Builder
  await page.getByRole('link', { name: 'ICP Builder' }).click();
  await expect(page.getByRole('heading', { name: 'ICP Builder' })).toBeVisible();

  // Journey 2: Prospect Discovery -> filter & inspect
  await page.getByRole('link', { name: 'Prospect Discovery' }).click();
  await expect(page.getByRole('heading', { name: 'Prospect Discovery' })).toBeVisible();
  await expect(page.getByText(/Showing \d+ of \d+ prospects/)).toBeVisible({ timeout: 15_000 });

  // Journey 3: Prospect Intelligence -> run enrichment & AI research
  await page.getByRole('link', { name: 'Prospect Intelligence' }).click();
  await expect(page.getByRole('heading', { name: 'Prospect Intelligence' })).toBeVisible();
  await page.getByRole('button', { name: /Run AI Research/i }).click();
  await expect(page.getByText('Buying-Intent Signals')).toBeVisible();

  // Journey 4: Lead Scoring -> inspect breakdown
  await page.getByRole('link', { name: 'Lead Scoring' }).click();
  await expect(page.getByRole('heading', { name: 'Hybrid Lead-Scoring Engine' })).toBeVisible();

  // Journey 5: Outbound Campaigns -> approval queue
  await page.getByRole('link', { name: 'Outbound Campaigns' }).click();
  await expect(page.getByRole('heading', { name: 'Personalized Outbound Engine' })).toBeVisible();

  // Journey 6: CRM Management -> sync status
  await page.getByRole('link', { name: 'CRM Management' }).click();
  await expect(page.getByRole('heading', { name: 'CRM Management (HubSpot)' })).toBeVisible();

  // Journey 7: Campaign Analytics & Revenue Intelligence
  await page.getByRole('link', { name: 'Campaign Analytics' }).click();
  await expect(page.getByRole('heading', { name: /Campaign Analytics/i })).toBeVisible();
  await page.getByRole('link', { name: 'Revenue Intelligence' }).click();
  await expect(page.getByRole('heading', { name: 'Revenue Intelligence' })).toBeVisible();

  // Journey 8: Automation Center -> retry failed workflow
  await page.getByRole('link', { name: 'Automation Center' }).click();
  await expect(page.getByRole('heading', { name: /Automation Center/i })).toBeVisible();
  const retryBtn = page.getByRole('button', { name: /Retry/i }).first();
  if (await retryBtn.isVisible()) {
    await retryBtn.click();
  }

  // Integrations & Settings
  await page.getByRole('link', { name: 'Integrations' }).click();
  await expect(page.getByText('Google Gemini AI')).toBeVisible();
  await page.getByRole('link', { name: 'Settings' }).click();
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible();

  expect(consoleErrors).toEqual([]);
});
