# Payment dashboard lesson dates

The payment dashboard uses Monday–Sunday billing weeks, assigned to the month containing Monday. A Saturday December 12, 2026 lesson appears in December Week 1 (December 7–13); a December 1 lesson appears in November Week 5 (November 30–December 6). These records are not missing.

Payment week responses now include `lesson_dates`, taken from completed lessons and the explicit active plan. The dashboard displays these dates alongside the existing week label. PUT responses retain the same dates so marking a payment does not hide its lesson label. Existing week IDs, monthly grouping, amounts and paid flags are unchanged. No database migration is needed.

Verified on December 14, 2026: the live API already returns Bella’s December 12 tuition as unpaid, payment ID `50b3175f-44e4-4456-800a-7c4b8e0a5c32`. The UI previously lacked the actual lesson date.

Validation: all 39 backend tests passed, frontend lint passed, production build passed using HP’s existing Node 24 and Vite config runner. Browser interaction remains unverified.

## Owner deployment on HP

Production is unchanged. As `hp`, first preserve the current revision and build for rollback, and inspect `git status --short` before pulling; do not discard local edits.

```sh
cd /home/hp/code-projects/Piano-studio-dashboard
git status --short
git rev-parse HEAD
cp -a dist "../piano-dist-before-lesson-dates-$(date +%Y%m%d-%H%M%S)"
git pull --ff-only origin main
export PATH="$HOME/.nvm/versions/node/v24.22.1/bin:$PATH"
npm run build
sudo systemctl restart piano-dashboard.service
curl --fail http://127.0.0.1:8001/api/health
```

Use the already installed Node 24; HP's default Node 18 cannot build the current Vite version. No new dependencies or database migration are required. This patch changes backend response fields as well as the frontend, so restart the web service after rebuilding; no tunnel changes are required. Do not replace production data with a staging database. Verify Bella's December payment row displays `Lesson: Dec 12, 2026`, remains unpaid at $22, and December 1 appears beside its November 30–December 6 billing week. Browser interaction remains to be checked after owner deployment.
