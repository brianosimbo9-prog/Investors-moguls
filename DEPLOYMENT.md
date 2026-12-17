# Vercel and Neon deployment

Vercel detects the Flask application in the root `app.py`. The function uses
PostgreSQL when `DATABASE_URL`, `POSTGRES_URL`, or `NEON_DATABASE_URL` is set;
local development and tests continue to use SQLite.

## Configure Vercel

1. Create or select a Neon database and copy its pooled connection string (the
   hostname includes `-pooler`).
2. In Vercel, add these environment variables for the environments you deploy:
   - `DATABASE_URL`: the Neon pooled connection string.
   - `INVESTORS_SECRET_KEY`: a long, random secret that remains the same across
     deployments.
   - `ADMIN_SETUP_TOKEN`: a separate, temporary random token for first-time
     administrator setup.
   - `ADMIN_WHATSAPP_NUMBER`: admin WhatsApp number in international format
     without spaces (defaults to the number supplied for this site).
   - `OPENAI_API_KEY`: your OpenAI API key, kept server-side.
   - `OPENAI_MODEL` (optional): model ID; defaults to `gpt-6-luna`.
3. Deploy from the project root. The first database-backed request initializes
   the tables and inserts any missing initial group data. Static public pages
   and the health check do not wait for Neon.
4. Visit `/admin/setup`, enter the setup token, and create the administrator.
   Remove `ADMIN_SETUP_TOKEN` from Vercel and redeploy after setup. Admin setup
   is then closed because an administrator already exists.

Generate secret values locally with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Do not commit real connection strings or secret values. The existing local
SQLite database is not copied automatically to Neon; import it separately if
it contains changes you need to keep.

The public chat endpoint sends the visitor's recent messages and aggregate
public website facts to OpenAI with Responses API storage disabled. First-name
lookups for member savings and contributions are calculated by the site, so
individual financial records are not sent to OpenAI. Contact details, RSVPs, and
administrator records are not sent. Set an OpenAI project usage limit to
control API spending. Common website FAQs (meeting, group, payment, officials,
contribution summaries, and contact details) are answered directly from the
site's data even before an OpenAI key is configured; broader questions require
`OPENAI_API_KEY`.

Public homepage data is cached in each warm app process for 60 seconds. Its
independent database reads run concurrently, and a cold or slow database refresh
is bounded to about 3.5 seconds before the site serves its last cached values or
the built-in public defaults. Admin pages continue to query current database
values. The homepage chatbot script is loaded during browser idle time.

The chatbot includes quick topic choices and a WhatsApp link with a prefilled
message to the administrator. The visitor reviews and sends that message in
WhatsApp. The configured phone number is visible to site visitors.

The public site is installable as a PWA over HTTPS (or localhost during
development). The root-scoped service worker caches only the versioned static
shell and offline page; pages and API requests containing member, financial, or
administrator data are always fetched from the network and are never cached.
When offline, the app displays a reconnect notice and does not show saved
balances. iPhone users can install from Safari using Share → Add to Home Screen.

For local development, set `OPENAI_API_KEY` in the PowerShell session before
starting Flask:

```powershell
$env:OPENAI_API_KEY = "your-key"
$env:ADMIN_WHATSAPP_NUMBER = "254741461244"
python app.py
```
