import { expect, test } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'

const SAMPLE_PDF_PATH = path.resolve('..', 'sample_documents', 'employment.pdf')
const SAMPLE_TXT_PATH = path.resolve('..', 'sample_documents', 'service_agreement.txt')

test('full legal document workflow and two-user isolation in real Chrome', async ({
  page,
}, testInfo) => {
  const uniqueSuffix = Date.now()
  const aliceEmail = `alice.e2e.${uniqueSuffix}@lawfirm.com`
  const bobEmail = `bob.e2e.${uniqueSuffix}@otherfirm.com`
  const password = 'Password123'

  // 1. Landing page & protected route guard
  await page.goto('/')
  await expect(page.getByText('Understand, analyze, and compare legal contracts')).toBeVisible()

  await page.goto('/dashboard')
  await expect(page).toHaveURL(/\/login$/)

  // 2. Register Alice & verify Dashboard navigation
  await page.getByRole('link', { name: 'Create an account' }).click()
  await expect(page).toHaveURL(/\/register$/)

  await page.locator('#reg-name').fill('Alice Counsel')
  await page.locator('#reg-email').fill(aliceEmail)
  await page.locator('#reg-pass').fill(password)
  await page.locator('#reg-confirm').fill(password)
  await page.getByRole('button', { name: 'Create Account' }).click()

  await expect(page).toHaveURL(/\/dashboard$/, { timeout: 15000 })
  await expect(page.getByText('Welcome back, Alice Counsel')).toBeVisible()

  // 3. Upload Contract A (PDF) and Contract B (TXT)
  await page.getByRole('link', { name: 'Upload Document' }).first().click()
  await expect(page).toHaveURL(/\/upload$/)

  await page.locator('input[type="file"]').setInputFiles(SAMPLE_PDF_PATH)
  await page.getByRole('button', { name: 'Upload & Index' }).click()
  await expect(page.getByText('Document uploaded and indexed successfully.')).toBeVisible()

  await page.locator('input[type="file"]').setInputFiles(SAMPLE_TXT_PATH)
  await page.getByRole('button', { name: 'Upload & Index' }).click()
  await expect(page.getByText('Document uploaded and indexed successfully.')).toBeVisible()

  // 4. Processing Jobs screen shows completed uploads
  await page.getByRole('link', { name: 'Processing Jobs' }).click()
  await expect(page).toHaveURL(/\/jobs$/)
  await expect(page.getByText('employment.pdf')).toBeVisible()
  await expect(page.getByText('completed').first()).toBeVisible()

  // 5. Document Library & Document Viewer
  await page.getByRole('link', { name: 'Document Library' }).click()
  await expect(page).toHaveURL(/\/documents$/)
  await expect(page.getByText('employment.pdf')).toBeVisible()
  await expect(page.getByText('service_agreement.txt')).toBeVisible()

  await page.getByRole('link', { name: 'View' }).first().click()
  await expect(page).toHaveURL(/\/documents\/[a-zA-Z0-9_-]+$/)
  await expect(page.getByText('Original Document Preview')).toBeVisible()
  await expect(page.getByText(/Indexed Chunks \(\d+\)/)).toBeVisible()

  // 6. AI Chat + follow-up persistence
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

  // 8. Contract Comparison
  await page.getByRole('link', { name: 'Contract Comparison' }).click()
  await expect(page).toHaveURL(/\/comparisons$/)
  await page.getByRole('button', { name: 'Compare Contracts' }).click()
  await expect(page.getByText('Observed Difference:').first()).toBeVisible()
  await expect(page.getByText('AI Interpretation (Not Legal Advice):').first()).toBeVisible()

  // 9. PDF Report Generation & Actual Browser Download
  await page.getByRole('link', { name: 'PDF Reports' }).click()
  await expect(page).toHaveURL(/\/reports$/)
  await page.getByRole('button', { name: 'Generate PDF Report' }).click()
  await expect(page.getByText(/Generated PDF report/)).toBeVisible()

  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: 'Download' }).first().click(),
  ])
  expect(download.suggestedFilename()).toMatch(/\.pdf$/i)
  const dlPath = testInfo.outputPath(download.suggestedFilename())
  await download.saveAs(dlPath)
  const pdfMagic = fs.readFileSync(dlPath).subarray(0, 5).toString('utf-8')
  expect(pdfMagic).toBe('%PDF-')

  // 10. Logout & Protected Route enforcement
  await page.getByRole('link', { name: 'Settings & Profile' }).click()
  await expect(page).toHaveURL(/\/settings$/)
  await page.getByRole('main').getByRole('button', { name: 'Sign Out' }).click()
  await expect(page).toHaveURL(/\/login$/)

  await page.goto('/documents')
  await expect(page).toHaveURL(/\/login$/)

  // 11. Register Bob -> Two-User Isolation in Browser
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
})
