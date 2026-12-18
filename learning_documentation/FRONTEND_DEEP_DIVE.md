# Frontend Deep Dive

This guide explains how the React + Vite + Tailwind CSS v4 frontend in `frontend/src/` works from the ground up and how every screen communicates cleanly with our FastAPI backend.

---

## 1. HTML, CSS & JavaScript Entry Flow

1. **[frontend/index.html](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/index.html):** Contains `<div id="root"></div>`, links the custom `/favicon.svg`, and loads `/src/main.jsx` as an ES module.
2. **[frontend/src/main.jsx](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/src/main.jsx):** Imports `./index.css` (Tailwind v4 `@import "tailwindcss";`, `@theme` tokens, keyframe animations) and mounts `<App />` inside React's `<StrictMode>`.
3. **[frontend/vite.config.js](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/vite.config.js):** In local development (`http://127.0.0.1:5173`), Vite proxies any browser request starting with `/api` or `/health` straight to the FastAPI backend (`VITE_API_TARGET`, defaulting to `http://127.0.0.1:8000`). In Docker production, [frontend/nginx.conf](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/nginx.conf) performs the same `/api/` and `/health` reverse proxy so the frontend and backend share one origin!

---

## 2. React Architecture: Components, Props, State & Hooks

In React, every UI element is a JavaScript function returning JSX:
- **Props (read-only inputs):** e.g., `<Button variant="primary" size="sm" loading={running} icon={Play}>Extract Clauses</Button>` ([ui/Button.jsx](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/src/components/ui/Button.jsx)).
- **Local State (`useState`):** Stores component data such as form inputs, active filter tabs (`typeFilter` in `DocumentLibraryPage.jsx`), modal targets (`confirmDoc`), or fetched arrays (`documents`, `chunks`).
- **Side Effects (`useEffect`):** Runs asynchronous API fetches on mount or route change (`documentId` in `DocumentViewerPage.jsx`), always using an `active` cancellation flag and revoking object URLs (`URL.revokeObjectURL(createdUrl)`) in cleanup functions to avoid memory leaks or stale updates!
- **Custom Hooks (`src/hooks/`):**
  - `useAuth()` reads `AuthContext` (`frontend/src/hooks/useAuth.js`).
  - `useToast()` reads `ToastContext` (`frontend/src/hooks/useToast.js`).

### Design System Primitives (`frontend/src/components/ui/`)
- **`Button`, `IconButton`:** Consistent focus rings, disabled states, Lucide icons, and loading spinners.
- **`Input`, `PasswordInput`, `SearchInput`, `Select`, `Textarea`:** Unified validation error display and show/hide eye toggle on `PasswordInput`.
- **`Badge`, `StatusBadge`, `RiskBadge`, `FileTypeBadge`:** Color-coded status dots (`emerald`, `amber`, `rose`, `sky`, `indigo`).
- **`Card`, `CardHeader`, `CardContent`, `StatCard`:** Uses `min-w-0` so long legal filenames truncate properly instead of breaking mobile CSS Grid widths.
- **`Modal`, `ConfirmDialog`, `PromptDialog`:** Replaces native `window.confirm` / `window.prompt` with Escape-key-aware, backdrop-blurred accessible dialogs.
- **`MarkdownContent`:** Zero-dependency React Markdown parser rendering headings, bold, inline code, fenced code blocks, GFM tables, lists, blockquotes, `[C#]` citation chips, and `https?://` links without dangerously injecting raw HTML (`dangerouslySetInnerHTML` is **never** used, protecting against XSS).

---

## 3. Context API, Routing & Authentication Flow

### Global Contexts (`App.jsx`)
`<App />` wraps the router in `<ToastProvider>` and `<AuthProvider>`:
1. On initial page load, `AuthContext` ([frontend/src/context/AuthContext.jsx](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/src/context/AuthContext.jsx)) checks `tokenStorage.get()` (`window.sessionStorage`). If a token exists, it calls `authApi.me()` (`GET /api/v1/auth/me`):
   - `200 OK` -> hydrates `user` and unlocks workspace routes.
   - Error/`401` -> clears `sessionStorage` and sets `user = null`.
2. **`ProtectedRoute` ([ProtectedRoute.jsx](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/src/components/ProtectedRoute.jsx)):**
   - While `initializing` is true, renders a branded verification spinner.
   - If `!isAuthenticated`, redirects to `<Navigate to="/login" replace state={{ from: location }} />` so signing in returns the user to their requested page.

```mermaid
sequenceDiagram
    participant Form as LoginPage / RegisterPage
    participant Ctx as AuthContext
    participant API as api.js (Axios + tokenStorage)
    participant BE as FastAPI /api/v1/auth/*

    Form->>Ctx: login({ email, password })
    Ctx->>API: authApi.login(...)
    API->>BE: POST /api/v1/auth/login
    BE-->>API: 200 { access_token, user }
    API-->>Ctx: Save token in sessionStorage + setUser(user)
    Ctx-->>Form: Navigate to /dashboard
    Note over API,BE: Subsequent requests inject Authorization: Bearer <token>
    BE-->>API: 401 on expired/invalid token
    API->>API: Response interceptor clears sessionStorage -> invokes unauthorizedHandler()
```

---

## 4. Axios API Layer, File Uploads & Binary Downloads

Implemented cleanly in [frontend/src/services/api.js](file:///c:/visual%20studio%20programs/rAG_project/legal_doc/frontend/src/services/api.js):
- **Request Interceptor:** Reads `tokenStorage.get()` and attaches `Authorization: Bearer <token>` on every request.
- **Response Interceptor:** Catches `401` on protected endpoints (ignoring expected `401` wrong-password errors on `/login` or `/change-password`), clears `sessionStorage`, and triggers `unauthorizedHandler()` to log the user out cleanly with an expiration banner.
- **Error Extraction (`extractErrorMessage`):** Handles both custom domain strings (`{ detail: "..." }`) and FastAPI Pydantic validation arrays (`[{ loc, msg }]`).
- **Multipart Upload with Progress (`documentsApi.upload`):** Builds a `FormData` object with `file`, passes `replace_existing` query flag, and reports HTTP upload percentage via Axios `onUploadProgress` to the progress bar in `DocumentUploadPage.jsx`.
- **Authenticated File & PDF Downloads (`fetchFileBlob`, `reportsApi.downloadBlob`, `triggerBlobDownload`):** Because an `<a href="/api/...">` tag cannot send `Authorization: Bearer ...` headers, the frontend downloads protected PDFs and original files via Axios with `{ responseType: 'blob' }`, builds an in-memory object URL (`URL.createObjectURL(blob)`), triggers a hidden `<a download>`, and revokes the temporary URL after `1000ms`!

---

## 5. Responsive Design, Tailwind CSS & Lucide Icons

- **Layout Shell (`Layout.jsx`):**
  - Desktop (`lg:`): Collapsible persistent dark-navy sidebar (`w-64` <-> `w-[72px]`) using `sticky top-0 h-screen`, grouped sections (`Overview`, `Legal Intelligence`, `Workspace`), and tooltips (`Tooltip`) when collapsed.
  - Mobile (`< lg`): Hidden desktop sidebar; hamburger button opens a fixed full-height overlay drawer (`z-50`) with backdrop click & close button.
  - Prevents mobile horizontal overflow across grids/tables using `overflow-x-clip`, `overflow-x-auto` table wrappers, `flex-wrap`, and `min-w-0` on grid cards.
- **Icons (`lucide-react`) + Custom Brand Mark (`BrandLogo.jsx`):** Consistent crisp vector icons (`UploadCloud`, `FileCheck2`, `ShieldAlert`, `GitCompare`, `FileDown`, `MessageSquareText`, etc.) paired with our custom **Legal Assistance AI** SVG mark—zero emoji placeholders.
