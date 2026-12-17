import { expect, test } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
import process from 'node:process'

const SAMPLE_PDF_PATH = path.resolve('..', 'sample_documents', 'employment.pdf')
const SAMPLE_TXT_PATH = path.resolve('..', 'sample_documents', 'service_agreement.txt')
const SCREENSHOT_DIR = process.env.PLAYWRIGHT_SCREENSHOT_DIR || ''

async function maybeShot(page, name) {
  if (!SCREENSHOT_DIR) return
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true })
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, `${name}.png`), fullPage: false })
}

test('full redesigned workflow, UI interactions, mobile responsiveness, and two-user isolation', async ({
  page,
}, testInfo) => {
  const consoleErrors = []
  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      const text = msg.text()
      if (!text.includes('401')) consoleErrors.push(text)
    }
  })
  page.on('response', (resp) => {
    if (resp.status() === 404) {
      consoleErrors.push(`HTTP 404 on ${resp.url()}`)
    }
  })
  page.on('pageerror', (err) => consoleErrors.push(err.message))

  const uniqueSuffix = Date.now()
  const aliceEmail = `alice.e2e.${uniqueSuffix}@lawfirm.com`
  const bobEmail = `bob.e2e.${uniqueSuffix}@otherfirm.com`
  const password = 'Password123'

  // 1. Landing page & protected route guard
  await page.goto('/')
  await expect(page.getByText('Understand, analyze, and compare legal contracts')).toBeVisible()
  await expect(page.getByText('From raw agreement to cited PDF dossier in four stages')).toBeVisible()
  await maybeShot(page, '01-landing')

  await page.goto('/dashboard')
  await expect(page).toHaveURL(/\/login$/)

  // Verify password visibility toggle on login
  await page.getByLabel('Show password').click()
  await expect(page.locator('#login-password')).toHaveAttribute('type', 'text')
  await page.getByLabel('Hide password').click()
  await maybeShot(page, '02-login')

  // 2. Register Alice & verify Dashboard panels
  await page.getByRole('link', { name: 'Create an account' }).click()
  await expect(page).toHaveURL(/\/register$/)

  await page.locator('#reg-name').fill('Alice Counsel')
  await page.locator('#reg-email').fill(aliceEmail)
  await page.locator('#reg-pass').fill(password)
  await page.locator('#reg-confirm').fill(password)
  await expect(page.getByText('Confirmation matches')).toBeVisible()
  await page.getByRole('button', { name: 'Create Account' }).click()

  await expect(page).toHaveURL(/\/dashboard$/, { timeout: 15000 })
  await expect(page.getByText('Welcome back, Alice Counsel')).toBeVisible()
  await expect(page.getByText('Recent Conversations')).toBeVisible()
  await expect(page.getByText('Recent Comparisons & Reports')).toBeVisible()

  // 3. Upload Contract A (PDF) and Contract B (TXT)
  await page.getByRole('link', { name: 'Upload Document' }).first().click()
  await expect(page).toHaveURL(/\/upload$/)

  await page.locator('input[type="file"]').setInputFiles(SAMPLE_PDF_PATH)
  await page.getByRole('button', { name: 'Upload & Index' }).click()
  await expect(page.getByText('Document uploaded and indexed successfully.')).toBeVisible()

  await page.locator('input[type="file"]').setInputFiles(SAMPLE_TXT_PATH)
  await page.getByRole('button', { name: 'Upload & Index' }).click()
  await expect(page.getByText('Document uploaded and indexed successfully.')).toBeVisible()

  // Dashboard snapshot with populated activity
  await page.getByRole('link', { name: 'Dashboard' }).first().click()
  await expect(page.getByRole('main').getByText('employment.pdf').first()).toBeVisible()
  await expect(page.getByText('Uploaded Documents')).toBeVisible()
  await maybeShot(page, '03-dashboard')

  // 4. Processing Jobs screen shows completed uploads & filter tabs
  await page.getByRole('link', { name: 'Processing Jobs' }).click()
  await expect(page).toHaveURL(/\/jobs$/)
  await expect(page.getByRole('main').getByText('employment.pdf').first()).toBeVisible()
  await expect(page.getByRole('main').getByText('completed').first()).toBeVisible()

  // 5. Document Library (Card + Table view) & Document Viewer
  await page.getByRole('link', { name: 'Document Library' }).click()
  await expect(page).toHaveURL(/\/documents$/)
  await expect(page.getByRole('main').getByText('employment.pdf').first()).toBeVisible()
  await expect(page.getByRole('main').getByText('service_agreement.txt').first()).toBeVisible()
  await page.getByLabel('Card view').click()
  await expect(page.getByRole('main').getByText('employment.pdf').first()).toBeVisible()
  await page.getByLabel('Table view').click()

  await page.getByRole('link', { name: 'View' }).first().click()
  await expect(page).toHaveURL(/\/documents\/[a-zA-Z0-9_-]+$/)
  await expect(page.getByText('Original Document Preview')).toBeVisible()
  await expect(page.getByText(/Indexed Chunks \(\d+\)/)).toBeVisible()

  // 6. AI Chat + follow-up persistence + custom rename PromptDialog
  await page.getByRole('link', { name: 'AI Document Chat' }).click()
  await expect(page).toHaveURL(/\/chat$/)

  await page.getByPlaceholder('Ask a question about your selected contracts…').fill(
    'What is the termination notice?',
  )
  await page.getByRole('button', { name: 'Ask' }).click()
  await expect(page.getByText(/30 days/i).first()).toBeVisible()
  await expect(page.getByText(/Verified Sources/)).toBeVisible()

  await page.getByPlaceholder('Ask a question about your selected contracts…').fill(
    'Does it apply equally?',
  )
  await page.getByRole('button', { name: 'Ask' }).click()
  await expect(page.getByText('Does it apply equally?')).toBeVisible()
  await maybeShot(page, '04-chat')

  await page.getByLabel('Rename conversation').first().click()
  await page.locator('#prompt-modal-input').fill('Employment Termination Review')
  await page.getByRole('button', { name: 'Save Title' }).click()
  await expect(page.getByText('Employment Termination Review').first()).toBeVisible()

  // 7. Legal Clause Analysis & Risk Analysis
  await page.getByRole('link', { name: 'Clause Analysis' }).click()
  await expect(page).toHaveURL(/\/analysis\/clauses/)
  await page.getByRole('button', { name: 'Extract Clauses' }).click()
  await expect(page.getByText('Verified Source Excerpt').first()).toBeVisible()

  await page.getByRole('link', { name: 'Risk Analysis' }).click()
  await expect(page).toHaveURL(/\/analysis\/risks/)
  await page.getByRole('button', { name: 'Run Risk Screening' }).click()
  await expect(page.getByText('Reason for Human Review').first()).toBeVisible()
  await expect(page.getByText('Questions to Discuss with a Lawyer').first()).toBeVisible()
  await maybeShot(page, '05-risk-analysis')

  // 8. Contract Comparison
  await page.getByRole('link', { name: 'Contract Comparison' }).click()
  await expect(page).toHaveURL(/\/comparisons$/)
  await page.getByRole('button', { name: 'Compare Contracts' }).click()
  await expect(page.getByText('Observed Difference:').first()).toBeVisible()
  await expect(page.getByText('AI Interpretation (Not Legal Advice):').first()).toBeVisible()
  await maybeShot(page, '06-comparison')

  // 9. PDF Report Generation & Actual Browser Download
  await page.getByRole('link', { name: 'PDF Reports' }).click()
  await expect(page).toHaveURL(/\/reports$/)
  await page.getByRole('button', { name: 'Generate PDF Report' }).click()
  await expect(page.getByRole('main').getByText(/Generated PDF report/).first()).toBeVisible()

  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: 'Download' }).first().click(),
  ])
  expect(download.suggestedFilename()).toMatch(/\.pdf$/i)
  const dlPath = testInfo.outputPath(download.suggestedFilename())
  await download.saveAs(dlPath)
  const pdfMagic = fs.readFileSync(dlPath).subarray(0, 5).toString('utf-8')
  expect(pdfMagic).toBe('%PDF-')

  // 10. Mobile responsiveness check (390x844 viewport, drawer open/close, no horizontal overflow)
  await page.setViewportSize({ width: 390, height: 844 })
  for (const routePath of ['/dashboard', '/documents', '/chat', '/comparisons', '/reports']) {
    await page.goto(routePath)
    await page.waitForLoadState('networkidle')
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    )
    expect(overflow, `Horizontal overflow on ${routePath}`).toBeLessThanOrEqual(1)
  }
  await page.getByLabel('Open menu').click()
  await expect(page.getByLabel('Close navigation')).toBeVisible()
  await maybeShot(page, '07-mobile-drawer')
  await page.getByLabel('Close navigation').click()
  await page.setViewportSize({ width: 1280, height: 800 })

  // 11. Settings tabs, Logout & Protected Route enforcement
  await page.getByRole('link', { name: 'Settings & Profile' }).click()
  await expect(page).toHaveURL(/\/settings$/)
  await page.getByRole('tab', { name: 'Backend & Session' }).click()
  await page.getByRole('main').getByRole('button', { name: 'Sign Out' }).click()
  await expect(page).toHaveURL(/\/login$/)

  await page.goto('/documents')
  await expect(page).toHaveURL(/\/login$/)

  // 12. Register Bob -> Two-User Isolation in Browser
  await page.getByRole('link', { name: 'Create an account' }).click()
  await page.locator('#reg-name').fill('Bob Reviewer')
  await page.locator('#reg-email').fill(bobEmail)
  await page.locator('#reg-pass').fill(password)
  await page.locator('#reg-confirm').fill(password)
  await page.getByRole('button', { name: 'Create Account' }).click()
  await expect(page).toHaveURL(/\/dashboard$/)

  await page.getByRole('link', { name: 'Document Library' }).click()
  await expect(page.getByText('No documents uploaded yet.')).toBeVisible()

  await page.getByRole('link', { name: 'PDF Reports' }).click()
  await expect(page.getByText('No PDF reports generated yet.')).toBeVisible()

  await page.getByRole('link', { name: 'Contract Comparison' }).click()
  await expect(page.getByText('No comparisons run yet.')).toBeVisible()

  expect(consoleErrors).toEqual([])
})
