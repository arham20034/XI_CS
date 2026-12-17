# Vercel deployment with Supabase

This deployment uses Vercel Python Functions for HTTP requests, Supabase Postgres for durable app data, and a private Supabase Storage bucket for PDFs. The local app continues to use SQLite.

## Storage behavior on Vercel

Chapters, exercises, practice questions, users, permissions, settings, announcements, and scrape records are stored in Supabase Postgres. PDFs and hosted exports are stored in Supabase Storage. Vercel mode does not read or write the desktop `settings.json`, `sources.json`, SQLite database, scraper cache, downloads, or exports directories. PDF parsing and document generation use short-lived temporary files that are removed when processing finishes; they are not used as durable storage.

## 1. Create Supabase resources

1. Create a Supabase project.
2. Create a **private** Storage bucket named `xi-files` (or choose another bucket and set `SUPABASE_STORAGE_BUCKET`). Set its file size limit to at least 80 MB if you want to accept large practice PDFs.
3. Copy the project URL, the service-role key, and the Session Pooler Postgres connection string. Keep the service-role key on the server only.

## 2. Migrate local data

Run this from the project folder on the computer that has the current `xi_cs_organiser.db` and its downloaded PDFs:

```bash
source .venv/bin/activate
pip install -r requirements.txt
export SUPABASE_DATABASE_URL='your Supabase Session Pooler connection string'
export SUPABASE_URL='https://your-project.supabase.co'
export SUPABASE_SERVICE_ROLE_KEY='your service-role key'
export SUPABASE_STORAGE_BUCKET='xi-files'
python3 scripts/migrate_sqlite_to_supabase.py
```

The migration stops if the destination tables already contain data. Use a fresh Supabase database. It copies saved users and password hashes, questions, chapters, settings, and announcements; it does not copy login sessions. Referenced local PDFs are uploaded to the private bucket.

If you do not want to migrate the current database, deploy with an empty Supabase database and set `ADMIN_INITIAL_PASSWORD` and `STUDENT_INITIAL_PASSWORD` in Vercel to create the initial accounts.

## 3. Import the GitHub repository into Vercel

1. In Vercel, select **Add New → Project** and import this GitHub repository.
2. Use the repository root as the Root Directory and select the **Other** framework preset. Leave Build Command and Output Directory empty; `vercel.json` routes the static UI and API function.
3. Add these Production environment variables:
   - `SUPABASE_DATABASE_URL`
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `SUPABASE_STORAGE_BUCKET` = `xi-files`
   - `CRON_SECRET` = a long random secret
   - `ADMIN_INITIAL_PASSWORD` and `STUDENT_INITIAL_PASSWORD` only if you did not migrate users
4. Deploy. Vercel will show the live `*.vercel.app` URL. GitHub pushes to the production branch will deploy updates.

The daily scrape runs through the configured Vercel Cron route. Practice PDFs upload directly from the browser to Supabase Storage using a short-lived signed upload URL, then the API extracts and saves their questions. This avoids sending large PDFs through Vercel's function request body. Exports are generated and returned by the API; the local app's continuous scheduler is not started in Vercel Functions.
