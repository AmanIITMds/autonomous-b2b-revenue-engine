import { test, expect } from '@playwright/test';

test('mobile menu and sign out', async ({page}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByRole('button',{name: /Launch Demo Workspace/}).click();
  await expect(page.getByRole('heading',{name: 'Revenue Overview'})).toBeVisible();
  await page.getByRole('button',{name: /Revenue Engine/}).click();
  await page.getByRole('link',{name:'Lead Scoring'}).click();
  await expect(page.getByRole('heading',{name: /Hybrid Lead/})).toBeVisible();
  await page.getByRole('button',{name: /Revenue Engine/}).click();
  await page.getByRole('button',{name: /Sign out/}).click();
  await expect(page.getByRole('button',{name: /Launch Demo Workspace/})).toBeVisible();
  await page.reload();
  await expect(page.getByRole('button',{name: /Launch Demo Workspace/})).toBeVisible();
});
