# Deploy This Project Online (Everything Working)

This project must run as a Python/Flask app online.  
Do not deploy only HTML/CSS/JS as a static site, because these features need backend APIs:
- admin login/auth
- file upload/delete/restore
- subject name save
- trash/recycle bin

## 1) Use a Python host (recommended: Render/Railway)

### Build command
`pip install -r requirements.txt`

### Start command
`gunicorn --bind 0.0.0.0:$PORT app:app`

(`Procfile` is included, so many hosts detect this automatically.)

## 2) Set environment variables in hosting panel

Required:
- `SECRET_KEY` = strong random string
- `ADMIN_USER` = your admin username
- One of:
  - `ADMIN_PASS` = plain password
  - or `ADMIN_PASS_HASH` = hashed password
- `APP_ENV=production` (or `REQUIRE_SECURE_CONFIG=1`) to enforce safe production config checks

Automatic fallback (if you do not set env values):
- app auto-creates `.secret_key` for Flask session security
- app auto-creates `.admin_pass` for admin login password

Recommended:
- `FLASK_DEBUG=0`
- `SESSION_COOKIE_SECURE=1` (for HTTPS)
- `API_BASE=https://your-domain.com` (or leave empty if same domain)
- `TRUSTED_ORIGINS=https://your-domain.com`

If you use a custom domain, include it in `TRUSTED_ORIGINS`.

## 3) Keep frontend + backend on same domain

Best setup:
- App and APIs both under one domain, for example:
  - `https://your-domain.com/`
  - `https://your-domain.com/api/...`

This avoids cross-domain cookie/session issues.

## 4) Persistent uploads

This app stores files on local disk (`uploads/`).
On some hosts, local disk may reset on redeploy/restart.

If your host has ephemeral storage:
- use a persistent disk/volume, or
- move uploads to cloud storage (S3, etc.).

## 5) Verify after deploy

1. Open login page and sign in.
2. Open admin page.
3. Rename a subject and click Save Names.
4. Upload a file to class+subject.
5. Check class pages show the same renamed subject and file list.

If Save Names shows `HTTP 404`, your backend/API route is not reachable from frontend.
