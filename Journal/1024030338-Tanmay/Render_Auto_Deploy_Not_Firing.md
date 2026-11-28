# Render did not deploy by itself

## Error / Problem

After merging to `main` the live site kept running the old code, and for a while the map still showed the old "API key required" tiles.
Render's **Events** page listed only deploys that said "Manually triggered by you via Dashboard". Nothing started on its own after merging.

What I found:

-   The static site's **Auto-Deploy** said "After CI Checks Pass", although `render.yaml` said `commit`: changed settings in the file only reach a service when the Blueprint syncs, and syncs were not happening for every merge.
-   The Blueprint's **Auto Sync** was already on (branch `main`, file `render.yaml`), and the Blueprint's sync list showed no entry for several merges.
-   Even after I set Auto-Deploy to **On Commit** on both services, a test merge that touched both folders started no deploy.
-   Each service only watches its own folder (`backend/` or `frontend-redesign/`), so a change to docs alone correctly deploys nothing.

## Solution

I stopped depending on Render's trigger and added a GitHub Actions workflow, `.github/workflows/deploy.yml`:

-   On every push to `main` (and by hand from the Actions tab) it posts to each service's **Deploy Hook**.
-   The two hook URLs are repository secrets (`RENDER_DEPLOY_HOOK_API`, `RENDER_DEPLOY_HOOK_WEB`). They are never printed in the log.
-   The workflow has no permissions and uses no third-party actions. Without the secrets it says so and stops without failing.

### Result

The workflow run after merging showed HTTP 200 for both services, and Render's Events page showed "Triggered via Deploy Hook" followed by "Deploy live". Every merge to `main` now goes live without opening Render.

### Lessons

-   Read the service's own settings page, not only the config file: the file and the dashboard can disagree.
-   A deploy hook plus a small workflow is a reliable fallback when a platform's own trigger does not fire.
-   Test an automation with a real merge and watch the platform's event log, instead of assuming it works.
