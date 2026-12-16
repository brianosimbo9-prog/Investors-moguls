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
3. Deploy from the project root. On its first request, the app creates its
   tables and inserts the initial group data. It does not need to contact Neon
   while Vercel is building the function.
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
