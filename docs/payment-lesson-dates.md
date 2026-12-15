# Payment dashboard lesson dates

The payment dashboard groups weekly tuition under the month/year of its first explicit lesson date, rather than the month containing the billing week's Monday. A December 1 lesson now displays under December even though its billing week starts November 30. January lessons with a December Monday appear under the correct calendar year too. The year selector uses the calendar year.

Storage and payment updates still use the original Monday-based billing identity. Each API row includes `billing_year` and `billing_month`, and the frontend uses these fields when editing payments rather than the display month. `week_start` is the unique display/update identity; week numbers alone can collide after grouping. No migration, duplicate charge or change to existing paid flags/amounts is needed. Payment PUT responses include lesson dates so updating a row preserves its date display.

When multiple explicit lessons share a billing week across two months, the one weekly tuition row is shown once under the earliest lesson's month, with all dates visible. Payment-only historical rows retain their original billing month. Travel fees remain calendar-month records and are unchanged. MCP weekly billing semantics are unchanged.

Read-only validation against Bella's live 2026 data preserves every weekly payment record/value while moving December 1 beside December 12 in December. Regression tests cover HTTP date responses and updates, cross-year paid-record preservation, and multiple lessons across a boundary without duplicate weekly tuition. Browser interaction remains to be verified after owner deployment.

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

Use the already installed Node 24; HP's default Node 18 cannot build the current Vite version. No new dependencies or database migration are required. This patch changes backend response fields as well as the frontend, so restart the web service after rebuilding; no tunnel changes are required. Do not replace production data with a staging database. Verify Bella's December payment row displays `Lesson: Dec 12, 2026`, remains unpaid at $22, and both December 1 and December 12 appear under December. Browser interaction remains to be checked after owner deployment.
