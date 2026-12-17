import { randomUUID } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { test, expect } from '@playwright/test'

const apiUrl = process.env.E2E_API_URL || 'http://127.0.0.1:18000'
const operatorEmail = process.env.E2E_OPERATOR_EMAIL || 'operator@example.test'
const operatorPassword = process.env.E2E_OPERATOR_PASSWORD || 'e2e-operator-password'
const samplePhoto = new URL('../public/samples/tomato.jpg', import.meta.url)

function uniqueFarmer() {
  const suffix = randomUUID().replace(/\D/g, '').slice(0, 8)
  return {
    name: `E2E Farmer ${suffix}`,
    mobile: `919${suffix}`,
    password: 'e2e-farmer-password',
    village: 'Test Village',
    district: 'Test District',
    registration: `E2E-${randomUUID().slice(0, 8).toUpperCase()}`,
  }
}

async function createCalledToken(request) {
  const farmer = uniqueFarmer()
  const registration = await request.post(`${apiUrl}/api/auth/register`, {
    data: {
      name: farmer.name,
      mobile: farmer.mobile,
      password: farmer.password,
      village: farmer.village,
      district: farmer.district,
    },
  })
  expect(registration.status()).toBe(201)

  const login = await request.post(`${apiUrl}/api/auth/login`, {
    data: { identifier: farmer.mobile, password: farmer.password },
  })
  expect(login.ok()).toBeTruthy()
  const authorization = { Authorization: `Bearer ${(await login.json()).access_token}` }

  const vehicleResponse = await request.post(`${apiUrl}/api/farmer/vehicles`, {
    headers: authorization,
    data: {
      registration_number: farmer.registration,
      vehicle_type: 'Tractor',
      capacity: 100,
    },
  })
  expect(vehicleResponse.status()).toBe(201)
  const vehicle = await vehicleResponse.json()

  const image = await readFile(samplePhoto)
  const submissionResponse = await request.post(`${apiUrl}/api/farmer/submissions`, {
    headers: authorization,
    multipart: {
      vehicle_id: String(vehicle.id),
      crop_type: 'tomato',
      quantity: '40',
      image: { name: 'tomato.jpg', mimeType: 'image/jpeg', buffer: image },
    },
  })
  expect(submissionResponse.status()).toBe(201)
  const submission = await submissionResponse.json()
  expect(submission.token.status).toBe('called')
  return submission.token
}

test('farmer registers, submits a crop, and tracks the token publicly', async ({ page }) => {
  const farmer = uniqueFarmer()
  await page.goto('/farmer/register')
  await page.getByLabel('Full name').fill(farmer.name)
  await page.getByLabel('Mobile number').fill(farmer.mobile)
  await page.getByLabel('Password').fill(farmer.password)
  await page.getByLabel('Village').fill(farmer.village)
  await page.getByLabel('District').fill(farmer.district)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL(/\/farmer$/)

  await page.goto('/farmer/vehicles')
  await page.getByLabel('Registration number').fill(farmer.registration)
  await page.getByLabel('Vehicle type').selectOption('Tractor')
  await page.getByLabel('Capacity (quintals)').fill('100')
  await page.getByRole('button', { name: 'Save vehicle' }).click()
  await expect(page.getByText(farmer.registration, { exact: true })).toBeVisible()

  await page.goto('/farmer/new')
  await page.getByRole('button', { name: 'tomato', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Continue' })).toBeEnabled({ timeout: 60_000 })
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByLabel('Crop')).toHaveValue('tomato')
  await page.getByLabel('Quantity (quintals)').fill('40')
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('button', { name: 'Get my token' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Confirm and create token' }).click()

  await expect(page).toHaveURL(/\/farmer\/tokens\/\d+$/)
  const tokenNumber = await page.locator('.slip-number').innerText()
  const trackingCode = await page.locator('.slip-foot .code').innerText()
  expect(trackingCode).not.toBe('')

  await page.goto(`/track/${trackingCode}`)
  await expect(page.locator('.slip-number')).toHaveText(tokenNumber)
  const publicIdentity = page.locator('.narrow-page .stack > p.muted')
  await expect(publicIdentity).not.toContainText(farmer.name)
  await expect(publicIdentity).not.toContainText(farmer.mobile)
  await expect(publicIdentity).not.toContainText(farmer.registration)
})

test('operator starts and completes a called vehicle', async ({ page, request }) => {
  const token = await createCalledToken(request)
  await page.goto('/operator/login')
  await page.getByLabel('Email').fill(operatorEmail)
  await page.getByLabel('Password').fill(operatorPassword)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/operator$/)
  await expect(page.getByRole('heading', { name: 'Control room' })).toBeVisible()

  const bay = page.locator('.op-bay').filter({ hasText: token.short })
  await expect(bay).toBeVisible()
  const servedKpi = page.locator('.kpi').filter({ hasText: 'Served today' }).locator('b')
  const servedBefore = Number(await servedKpi.innerText())
  await bay.getByRole('button', { name: 'Start' }).click()
  await bay.getByRole('button', { name: 'Complete' }).click()

  await expect(page.locator('.op-bay').filter({ hasText: token.short })).toHaveCount(0)
  await expect(servedKpi).toHaveText(String(servedBefore + 1))
})
