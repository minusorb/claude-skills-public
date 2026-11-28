## Ship a website or app

Before calling a site or app that real people will use done, go through both lists and fix what is missing (skip what does not apply, say so). Then run `/security-review` on the diff when it is a git repo.

Security:
- Auth on every private route and API (server side, not just hidden buttons); admin routes locked to roles; sessions in `HttpOnly; Secure; SameSite` cookies; CSRF protection on cookie-auth forms; password hashing with bcrypt/argon2; reset links single-use and expiring.
- Secrets only in server env vars, never in the client bundle or the repo; `.env` git-ignored; scan git history for leaked keys (`git log -p | grep -iE "sk_|api[_-]?key|secret"`, gitleaks) and rotate any that leaked.
- Database: parameterized queries / ORM only, row-level access rules (Supabase RLS, Firebase rules) on every table, least-privilege keys.
- Input: validate and sanitize on the server; escape output against XSS; upload type and size limits, stored outside the web root.
- HTTPS everywhere; security headers (CSP, HSTS, X-Content-Type-Options, frame-ancestors, Referrer-Policy); CORS limited to real origins.
- Payments: prices and totals computed on the server, webhooks verified by signature, idempotency keys against double charges.
- Rate limits on login, signup, reset and every costly API; spending caps on paid third-party APIs.
- Production: debug off, no stack traces to users, no exposed `.git`, `.env`, source maps or admin panels; dependencies audited (`npm audit`), unused packages removed.
- Log and monitor suspicious activity (failed logins, 4xx/5xx spikes).

Reliability:
- Error handling and a friendly message for every failed request and API timeout; loading, empty and error states on every view.
- Duplicate submissions and payments prevented (disable on submit + server idempotency).
- Database indexes on queried columns, paginated lists, no N+1 queries; cached repeated requests.
- Uploads compressed and size-limited; images responsive.
- Uptime monitoring and error logging (Sentry or similar); backups that have actually been restored once.
- Tested with simultaneous users (a quick load test) and on a phone (advanced-design "Phone").

Legal (any site or app with users, sign-ups, payments or uploads; laws differ by country, so flag, do not give legal advice):
- A privacy policy exists, is linked from signup and footer, and names every kind of data actually collected (analytics, emails, uploads, AI prompts) and every third party it goes to. Collecting what the policy does not mention is the costly case.
- Deletion really deletes: uploads and accounts the policy says are removed are gone from storage and backups on the stated schedule.
- Storage buckets private by default, signed URLs for user files.
- No fake testimonials, reviews, user counts or "as seen on" logos; claims you cannot prove come out.
- Cancelling takes no more steps than signing up; a free trial that turns paid sends a reminder before the first charge and says so at signup.
- Cookie consent where the audience needs it (EU/UK), with a real reject button.
- An AI chat feature answers self-harm and crisis messages with a safe response and a helpline, and is tested with such a message.
- Terms of service, an age gate where the content or law needs one, and a contact address for complaints.

Search (public sites):
- Every page has its own `<title>` and meta description, one `h1`, canonical URL, Open Graph image and text, `lang`; `robots.txt` and `sitemap.xml`; JSON-LD for what it is (LocalBusiness, Product, Event, Article); real image `alt`; Core Web Vitals green on a phone.
- A local business also needs the same name, address and phone on the site and its Google Business Profile; say which listings and backlinks are still missing.

Whole-project audit: `/security-review` only sees the diff. Before a first launch, or when asked "güvenli mi", audit the whole repo: list every entry point (routes, APIs, webhooks, CLI args, file uploads), trace untrusted input from each one to where it is used (SQL, shell, HTML, file paths, redirects, fetch), check auth on each, then secrets and dependencies. Every finding names the file and line, how to exploit it and the fix, and is confirmed by trying it, not guessed. Cloudflare's `security-audit` skill does this in phases (`npx skills add https://github.com/cloudflare/security-audit-skill --skill security-audit`); install it through `find-skills` when a big repo needs it.

Then test the protections themselves (try the attack, see it fail) and report what was checked, found and fixed.
