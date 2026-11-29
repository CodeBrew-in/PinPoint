# E-mail: from the Gmail API to Brevo

## Error / Problem

PinPoint must send two kinds of e-mail (confirm an address, reset a password). The free Render plan blocks the usual SMTP ports,
so I planned to send through the Gmail API over HTTPS from `thecodebrewcompany@gmail.com`.

Setting that up in Google Cloud got stuck:

-   The OAuth consent screen rejected the app name "PinPoint".
-   **Publish app** stayed greyed out. While an app is in "Testing", Google ends its sign-in after 7 days, so e-mail would silently stop every week.
-   Google wants a website domain I own on the Branding page; `onrender.com` is not accepted because it belongs to Render.

## Solution

I added a second sender, **Brevo**, to the backend (`EMAIL_PROVIDER=brevo`, `BREVO_API_KEY`, `EMAIL_FROM`).
Brevo has a free plan (300 e-mails a day), works over HTTPS, and accepts a Gmail address as the sender once I confirm it with a code.
The Gmail API sender stays in the code as an alternative.

-   Created the Brevo account, confirmed `thecodebrewcompany@gmail.com` as a sender, and made a **restricted** API key (only "Transactional email: All").
-   Added the three settings in Render's Environment page, so nothing secret is in the repository.
-   Tested on the live site: both the confirmation e-mail and the password reset arrived in the inbox, not in spam, and both links worked.
-   Then switched `EMAIL_VERIFICATION` to `required`.

### Result

Sign-up confirmation and password reset work for anyone with the link.

### Lessons

-   Check the provider's free-plan limits and rules (domain needed? token expiry?) before building on it.
-   Brevo deletes an API key after 90 days without use; this is written in `docs/EMAIL_SETUP.md`.
-   Sending from a `gmail.com` address through another service can land in spam. A domain of my own would fix this later.
