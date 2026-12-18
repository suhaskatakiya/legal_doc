# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: app.spec.js >> full redesigned workflow, UI interactions, mobile responsiveness, and two-user isolation
- Location: e2e\app.spec.js:16:1

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByText('Does it apply equally?')
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" getByText('Does it apply equally?') with timeout 5000ms
  - waiting for getByText('Does it apply equally?')

```

```yaml
- complementary:
  - link "Legal Assistance AI Gemini Legal Workspace":
    - /url: /dashboard
    - paragraph: Legal Assistance AI
    - paragraph: Gemini Legal Workspace
  - button "Collapse sidebar"
  - link "New chat":
    - /url: /chat
  - navigation:
    - paragraph: Overview
    - link "Dashboard":
      - /url: /dashboard
    - link "Upload Document":
      - /url: /upload
    - link "Document Library":
      - /url: /documents
    - link "Processing Jobs":
      - /url: /jobs
    - paragraph: Legal Intelligence
    - link "AI Document Chat":
      - /url: /chat
    - link "Clause Analysis":
      - /url: /analysis/clauses
    - link "Risk Analysis":
      - /url: /analysis/risks
    - link "Contract Comparison":
      - /url: /comparisons
    - link "PDF Reports":
      - /url: /reports
    - paragraph: Workspace
    - link "Settings & Profile":
      - /url: /settings
  - text: AC
  - paragraph: Alice Counsel
  - paragraph: alice.e2e.1797607887211@lawfirm.com
  - button "Sign Out"
- banner:
  - paragraph: AI Document Chat
  - paragraph: Evidence-Grounded Legal Review • Not Legal Advice
  - link "Quick Upload":
    - /url: /upload
  - text: alice.e2e.1797607887211@lawfirm.com
- main:
  - heading "AI Document Chat" [level=1]
  - paragraph: Conversational Q&A grounded strictly in retrieved legal document excerpts.
  - button "New Conversation"
  - heading "Document Scope (All)" [level=2]
  - checkbox "service_agreement.txt"
  - text: service_agreement.txt
  - checkbox "employment.pdf"
  - text: employment.pdf
  - heading "Conversations (1)" [level=2]
  - list:
    - listitem:
      - button "What is the termination notice? 2 messages":
        - paragraph: What is the termination notice?
        - paragraph: 2 messages
      - button "Rename conversation"
      - button "Delete conversation"
  - heading "What is the termination notice?" [level=2]
  - paragraph: All indexed documents (2)
  - text: Citations Required
  - paragraph: What is the termination notice?
  - paragraph: Based on the uploaded document, termination requires 30 days notice [S1].
  - paragraph: Verified Sources (1)
  - link "[S1] employment.pdf • Page 2":
    - /url: /documents/6d2631d2d68ee27f
    - strong: "[S1]"
    - text: employment.pdf • Page 2
  - button "Show 5 supporting excerpt(s)"
  - text: Retrieving evidence chunks and verifying citations…
  - textbox "Ask a question about your selected contracts…": Does it apply equally?
  - button "Thinking…" [disabled]
  - text: "Scope: All indexed documents (2) Grounded in uploaded chunks only"
  - paragraph: "Informational Notice: Legal Assistance AI performs informational document screening with verifiable source excerpts only. Outputs do not constitute legal advice or replace review by a qualified attorney."
```

# Test source

```ts
  22  |       const text = msg.text()
  23  |       if (!text.includes('401')) consoleErrors.push(text)
  24  |     }
  25  |   })
  26  |   page.on('response', (resp) => {
  27  |     if (resp.status() === 404) {
  28  |       consoleErrors.push(`HTTP 404 on ${resp.url()}`)
  29  |     }
  30  |   })
  31  |   page.on('pageerror', (err) => consoleErrors.push(err.message))
  32  | 
  33  |   const uniqueSuffix = Date.now()
  34  |   const aliceEmail = `alice.e2e.${uniqueSuffix}@lawfirm.com`
  35  |   const bobEmail = `bob.e2e.${uniqueSuffix}@otherfirm.com`
  36  |   const password = 'Password123'
  37  | 
  38  |   // 1. Landing page & protected route guard
  39  |   await page.goto('/')
  40  |   await expect(page.getByText('Understand, analyze, and compare legal contracts')).toBeVisible()
  41  |   await expect(page.getByText('From raw agreement to cited PDF dossier in four stages')).toBeVisible()
  42  |   await maybeShot(page, '01-landing')
  43  | 
  44  |   await page.goto('/dashboard')
  45  |   await expect(page).toHaveURL(/\/login$/)
  46  | 
  47  |   // Verify password visibility toggle on login
  48  |   await page.getByLabel('Show password').click()
  49  |   await expect(page.locator('#login-password')).toHaveAttribute('type', 'text')
  50  |   await page.getByLabel('Hide password').click()
  51  |   await maybeShot(page, '02-login')
  52  | 
  53  |   // 2. Register Alice & verify Dashboard panels
  54  |   await page.getByRole('link', { name: 'Create an account' }).click()
  55  |   await expect(page).toHaveURL(/\/register$/)
  56  | 
  57  |   await page.locator('#reg-name').fill('Alice Counsel')
  58  |   await page.locator('#reg-email').fill(aliceEmail)
  59  |   await page.locator('#reg-pass').fill(password)
  60  |   await page.locator('#reg-confirm').fill(password)
  61  |   await expect(page.getByText('Confirmation matches')).toBeVisible()
  62  |   await page.getByRole('button', { name: 'Create Account' }).click()
  63  | 
  64  |   await expect(page).toHaveURL(/\/dashboard$/, { timeout: 15000 })
  65  |   await expect(page.getByText('Welcome back, Alice Counsel')).toBeVisible()
  66  |   await expect(page.getByText('Recent Conversations')).toBeVisible()
  67  |   await expect(page.getByText('Recent Comparisons & Reports')).toBeVisible()
  68  | 
  69  |   // 3. Upload Contract A (PDF) and Contract B (TXT)
  70  |   await page.getByRole('link', { name: 'Upload Document' }).first().click()
  71  |   await expect(page).toHaveURL(/\/upload$/)
  72  | 
  73  |   await page.locator('input[type="file"]').setInputFiles(SAMPLE_PDF_PATH)
  74  |   await page.getByRole('button', { name: 'Upload & Index' }).click()
  75  |   await expect(page.getByText('Document uploaded and indexed successfully.')).toBeVisible()
  76  | 
  77  |   await page.locator('input[type="file"]').setInputFiles(SAMPLE_TXT_PATH)
  78  |   await page.getByRole('button', { name: 'Upload & Index' }).click()
  79  |   await expect(page.getByText('Document uploaded and indexed successfully.')).toBeVisible()
  80  | 
  81  |   // Dashboard snapshot with populated activity
  82  |   await page.getByRole('link', { name: 'Dashboard' }).first().click()
  83  |   await expect(page.getByRole('main').getByText('employment.pdf').first()).toBeVisible()
  84  |   await expect(page.getByText('Uploaded Documents')).toBeVisible()
  85  |   await maybeShot(page, '03-dashboard')
  86  | 
  87  |   // 4. Processing Jobs screen shows completed uploads & filter tabs
  88  |   await page.getByRole('link', { name: 'Processing Jobs' }).click()
  89  |   await expect(page).toHaveURL(/\/jobs$/)
  90  |   await expect(page.getByRole('main').getByText('employment.pdf').first()).toBeVisible()
  91  |   await expect(page.getByRole('main').getByText('completed').first()).toBeVisible()
  92  | 
  93  |   // 5. Document Library (Card + Table view) & Document Viewer
  94  |   await page.getByRole('link', { name: 'Document Library' }).click()
  95  |   await expect(page).toHaveURL(/\/documents$/)
  96  |   await expect(page.getByRole('main').getByText('employment.pdf').first()).toBeVisible()
  97  |   await expect(page.getByRole('main').getByText('service_agreement.txt').first()).toBeVisible()
  98  |   await page.getByLabel('Card view').click()
  99  |   await expect(page.getByRole('main').getByText('employment.pdf').first()).toBeVisible()
  100 |   await page.getByLabel('Table view').click()
  101 | 
  102 |   await page.getByRole('link', { name: 'View' }).first().click()
  103 |   await expect(page).toHaveURL(/\/documents\/[a-zA-Z0-9_-]+$/)
  104 |   await expect(page.getByText('Original Document Preview')).toBeVisible()
  105 |   await expect(page.getByText(/Indexed Chunks \(\d+\)/)).toBeVisible()
  106 | 
  107 |   // 6. AI Chat + follow-up persistence + custom rename PromptDialog
  108 |   await page.getByRole('link', { name: 'AI Document Chat' }).click()
  109 |   await expect(page).toHaveURL(/\/chat$/)
  110 | 
  111 |   await page.getByPlaceholder('Ask a question about your selected contracts…').fill(
  112 |     'What is the termination notice?',
  113 |   )
  114 |   await page.getByRole('button', { name: 'Ask' }).click()
  115 |   await expect(page.getByText(/30 days/i).first()).toBeVisible()
  116 |   await expect(page.getByText(/Verified Sources/)).toBeVisible()
  117 | 
  118 |   await page.getByPlaceholder('Ask a question about your selected contracts…').fill(
  119 |     'Does it apply equally?',
  120 |   )
  121 |   await page.getByRole('button', { name: 'Ask' }).click()
> 122 |   await expect(page.getByText('Does it apply equally?')).toBeVisible()
      |                                                          ^ Error: expect(locator).toBeVisible() failed
  123 |   await maybeShot(page, '04-chat')
  124 | 
  125 |   await page.getByLabel('Rename conversation').first().click()
  126 |   await page.locator('#prompt-modal-input').fill('Employment Termination Review')
  127 |   await page.getByRole('button', { name: 'Save Title' }).click()
  128 |   await expect(page.getByText('Employment Termination Review').first()).toBeVisible()
  129 | 
  130 |   // 7. Legal Clause Analysis & Risk Analysis
  131 |   await page.getByRole('link', { name: 'Clause Analysis' }).click()
  132 |   await expect(page).toHaveURL(/\/analysis\/clauses/)
  133 |   await page.getByRole('button', { name: 'Extract Clauses' }).click()
  134 |   await expect(page.getByText('Verified Source Excerpt').first()).toBeVisible()
  135 | 
  136 |   await page.getByRole('link', { name: 'Risk Analysis' }).click()
  137 |   await expect(page).toHaveURL(/\/analysis\/risks/)
  138 |   await page.getByRole('button', { name: 'Run Risk Screening' }).click()
  139 |   await expect(page.getByText('Reason for Human Review').first()).toBeVisible()
  140 |   await expect(page.getByText('Questions to Discuss with a Lawyer').first()).toBeVisible()
  141 |   await maybeShot(page, '05-risk-analysis')
  142 | 
  143 |   // 8. Contract Comparison
  144 |   await page.getByRole('link', { name: 'Contract Comparison' }).click()
  145 |   await expect(page).toHaveURL(/\/comparisons$/)
  146 |   await page.getByRole('button', { name: 'Compare Contracts' }).click()
  147 |   await expect(page.getByText('Observed Difference:').first()).toBeVisible()
  148 |   await expect(page.getByText('AI Interpretation (Not Legal Advice):').first()).toBeVisible()
  149 |   await maybeShot(page, '06-comparison')
  150 | 
  151 |   // 9. PDF Report Generation & Actual Browser Download
  152 |   await page.getByRole('link', { name: 'PDF Reports' }).click()
  153 |   await expect(page).toHaveURL(/\/reports$/)
  154 |   await page.getByRole('button', { name: 'Generate PDF Report' }).click()
  155 |   await expect(page.getByRole('main').getByText(/Generated PDF report/).first()).toBeVisible()
  156 | 
  157 |   const [download] = await Promise.all([
  158 |     page.waitForEvent('download'),
  159 |     page.getByRole('button', { name: 'Download' }).first().click(),
  160 |   ])
  161 |   expect(download.suggestedFilename()).toMatch(/\.pdf$/i)
  162 |   const dlPath = testInfo.outputPath(download.suggestedFilename())
  163 |   await download.saveAs(dlPath)
  164 |   const pdfMagic = fs.readFileSync(dlPath).subarray(0, 5).toString('utf-8')
  165 |   expect(pdfMagic).toBe('%PDF-')
  166 | 
  167 |   // 10. Mobile responsiveness check (390x844 viewport, drawer open/close, no horizontal overflow)
  168 |   await page.setViewportSize({ width: 390, height: 844 })
  169 |   for (const routePath of ['/dashboard', '/documents', '/chat', '/comparisons', '/reports']) {
  170 |     await page.goto(routePath)
  171 |     await page.waitForLoadState('networkidle')
  172 |     const overflow = await page.evaluate(
  173 |       () => document.documentElement.scrollWidth - window.innerWidth,
  174 |     )
  175 |     expect(overflow, `Horizontal overflow on ${routePath}`).toBeLessThanOrEqual(1)
  176 |   }
  177 |   await page.getByLabel('Open menu').click()
  178 |   await expect(page.getByLabel('Close navigation')).toBeVisible()
  179 |   await maybeShot(page, '07-mobile-drawer')
  180 |   await page.getByLabel('Close navigation').click()
  181 |   await page.setViewportSize({ width: 1280, height: 800 })
  182 | 
  183 |   // 11. Settings tabs, Logout & Protected Route enforcement
  184 |   await page.getByRole('link', { name: 'Settings & Profile' }).click()
  185 |   await expect(page).toHaveURL(/\/settings$/)
  186 |   await page.getByRole('tab', { name: 'Backend & Session' }).click()
  187 |   await page.getByRole('main').getByRole('button', { name: 'Sign Out' }).click()
  188 |   await expect(page).toHaveURL(/\/login$/)
  189 | 
  190 |   await page.goto('/documents')
  191 |   await expect(page).toHaveURL(/\/login$/)
  192 | 
  193 |   // 12. Register Bob -> Two-User Isolation in Browser
  194 |   await page.getByRole('link', { name: 'Create an account' }).click()
  195 |   await page.locator('#reg-name').fill('Bob Reviewer')
  196 |   await page.locator('#reg-email').fill(bobEmail)
  197 |   await page.locator('#reg-pass').fill(password)
  198 |   await page.locator('#reg-confirm').fill(password)
  199 |   await page.getByRole('button', { name: 'Create Account' }).click()
  200 |   await expect(page).toHaveURL(/\/dashboard$/)
  201 | 
  202 |   await page.getByRole('link', { name: 'Document Library' }).click()
  203 |   await expect(page.getByText('No documents uploaded yet.')).toBeVisible()
  204 | 
  205 |   await page.getByRole('link', { name: 'PDF Reports' }).click()
  206 |   await expect(page.getByText('No PDF reports generated yet.')).toBeVisible()
  207 | 
  208 |   await page.getByRole('link', { name: 'Contract Comparison' }).click()
  209 |   await expect(page.getByText('No comparisons run yet.')).toBeVisible()
  210 | 
  211 |   expect(consoleErrors).toEqual([])
  212 | })
  213 | 
```