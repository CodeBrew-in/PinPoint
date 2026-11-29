# PinPoint API Contract

This file is the agreement between the backend (Tanmay) and the frontend (Saneh).
Both sides build against it in parallel: the backend implements it, and the frontend
mocks it until the real endpoint is merged.

**Changing the contract:** open a PR that edits this file. Both people must approve it
before either side codes against the change.

| Version | Date | Change |
|---|---|---|
| 1 | 2026-10-11 | Initial contract: auth (Sprint 1), locations (Sprint 2), create location and photos (Sprint 3) |
| 2 | 2026-11-02 | **Proposed, needs approval from both.** Adds maps, extra place fields (map, verify, notes, reports), moderators and profile fields. Everything in version 1 still works. See [Version 2 additions](#version-2-additions-proposed). |
| 3 | 2026-11-15 | **Proposed, needs approval from both.** Pre-deployment hardening: delete routes, account deletion, quotas and rate limits (`429`), sharing only with existing accounts, random default usernames, photo metadata removal, paging. See [Version 3 additions](#version-3-additions-proposed). |
| 4 | 2026-11-16 | **Proposed, needs approval from both.** Free hosting: photo links are signed and expire (`/api/v1/media/photos/{id}?exp&sig`), the public `/media` folder is removed, `GET /config`, signups can be closed (`403`). See [Version 4 additions](#version-4-additions-proposed). |
| 5 | 2026-11-16 | **Proposed, needs approval from both.** E-mail: confirm an address, forgotten password, and the confirmed-e-mail rule. See [Version 5 additions](#version-5-additions-proposed). |

---

## Conventions

- **Base URL:** every route below lives under `/api/v1`.
  In development that is `http://localhost:8000/api/v1`. The frontend reads the host from `VITE_API_URL`.
- **Format:** JSON request and response bodies, except photo upload (multipart).
- **Auth:** protected routes need the header `Authorization: Bearer <access_token>`.
  - **Required:** a missing or invalid token returns `401`.
  - **Optional:** the route works without a token. With a valid token, the response also includes the caller's private data.
- **IDs:** integers.
- **Timestamps:** ISO 8601 in UTC, for example `"2026-10-11T09:30:00Z"`.
- **Coordinates:** WGS 84 decimal degrees, sent as separate `lat` and `lng` fields. The API never exposes raw PostGIS geometry.

### Errors

FastAPI's default shape:

```json
{ "detail": "Email already registered" }
```

Validation errors (`422`) list each failing field:

```json
{
  "detail": [
    { "loc": ["body", "name"], "msg": "String should have at least 1 character", "type": "string_too_short" }
  ]
}
```

| Status | Meaning |
|---|---|
| `400` | Request is valid but not allowed (for example, email already registered) |
| `401` | Token missing, invalid or expired; or wrong login details |
| `403` | Logged in, but not the owner of the resource |
| `404` | Not found, or private and not yours. Private places return 404, not 403, so their existence isn't revealed. |
| `413` | Uploaded file too large |
| `415` | Uploaded file type not allowed |
| `422` | Validation failed (see shape above) |

---

## Schemas

### User

```json
{ "id": 3, "email": "saneh@example.com", "created_at": "2026-10-11T09:30:00Z" }
```

The password hash is never returned.

### Location

Full detail, returned by `GET /locations/{id}` and `POST /locations`.

```json
{
  "id": 42,
  "name": "Library reading room",
  "description": "Quiet, open till 11 pm",
  "lat": 30.3564,
  "lng": 76.3647,
  "visibility": "public",
  "tags": ["study", "wifi"],
  "photos": [{ "id": 7, "url": "/media/photos/7.jpg" }],
  "owner_id": 3,
  "created_at": "2026-10-11T09:30:00Z"
}
```

### LocationPin

The lightweight version used to draw pins on the map.

```json
{
  "id": 42,
  "name": "Library reading room",
  "lat": 30.3564,
  "lng": 76.3647,
  "visibility": "public",
  "tags": ["study", "wifi"]
}
```

### LocationCreate

| Field | Type | Rules |
|---|---|---|
| `name` | string | Required, 1–120 characters after trimming |
| `description` | string | Optional, default `""`, 0–2000 characters |
| `lat` | number | Required, −90 to 90 |
| `lng` | number | Required, −180 to 180 |
| `visibility` | string | Required, `"public"` or `"private"` |
| `tags` | string[] | Optional, default `[]`, up to 10 tags, each 1–30 characters; stored lowercase and trimmed |

### Photo

```json
{ "id": 7, "url": "/media/photos/7.jpg" }
```

`url` may be relative (local storage now) or absolute (S3 later). The frontend should handle both.

---

## Endpoints

### Sprint 1: Auth

#### `GET /health`
- **Auth:** none
- **200:** `{ "status": "ok" }`

#### `POST /auth/signup`
- **Auth:** none
- **Body:** `{ "email": "saneh@example.com", "password": "at-least-8-chars" }`
  - `email` must be a valid email address; `password` must be 8+ characters.
- **201:** `User`
- **400:** `{ "detail": "Email already registered" }`
- **422:** invalid email or short password

#### `POST /auth/login`
- **Auth:** none
- **Body:** `{ "email": "...", "password": "..." }`
- **200:** `{ "access_token": "<jwt>", "token_type": "bearer" }`
- **401:** `{ "detail": "Invalid email or password" }`

#### `GET /auth/me`
- **Auth:** required
- **200:** `User`
- **401:** `{ "detail": "Invalid or expired token" }`

Logout is handled on the frontend only, by deleting the stored token. No endpoint is needed yet.

### Sprint 2: Locations (read)

#### `GET /locations?bbox=west,south,east,north`
- **Auth:** optional
- **Query:** `bbox` is required. It holds four comma-separated numbers in the order
  `west,south,east,north` (min lng, min lat, max lng, max lat). This matches Leaflet's
  `map.getBounds().toBBoxString()`, so the frontend can pass it through unchanged.
- **200:**
  ```json
  { "items": [ /* LocationPin, ... */ ] }
  ```
  - Logged out: public places inside the box.
  - Logged in: public places plus the caller's own private places inside the box.
  - At most 500 items, newest first.
- **422:** `bbox` missing or malformed

#### `GET /locations/{id}`
- **Auth:** optional
- **200:** `Location`
- **404:** the place doesn't exist, or it is private and the caller isn't the owner

### Sprint 3: Add a place

#### `POST /locations`
- **Auth:** required
- **Body:** `LocationCreate`
- **201:** `Location` (with `photos: []`)
- **401 / 422** as above

#### `POST /locations/{id}/photos`
- **Auth:** required; caller must own the place
- **Body:** `multipart/form-data` with one field, `file`
  - JPEG, PNG or WebP only; 5 MB max
- **201:** `Photo`
- **403:** not the owner
- **404:** place not found (same visibility rule as `GET /locations/{id}`)
- **413:** file larger than 5 MB
- **415:** file type not allowed

The frontend uploads photos one at a time after `POST /locations` returns the new `id`.

---

## Version 2 additions (proposed)

Why: the proposal's "Public Maps" and "My Maps" are *named collections of places* (the frontend has
Create map, My Maps, Map view). Version 1 only has flat places, so there is nothing to attach a map to.
Version 2 adds that, plus the actions the interface needs (verify, add a note, report, moderate).

**Nothing here changes a version 1 route or field.** One v1 rule is relaxed and is marked **(changed)**.
Version 2 keeps the same conventions (integer IDs, UTC timestamps, `lat`/`lng`, FastAPI errors).

### Changed and new fields

**User** gains `username`, `name`, `bio`, `role`:

```json
{ "id": 3, "email": "saneh@example.com", "username": "saneh", "name": "Saneh", "bio": "", "role": "member", "created_at": "2026-10-11T09:30:00Z" }
```

- `username`: 3 to 30 characters, letters, digits, `_` and `-`, unique (case-insensitive). If not given at signup, it is a random `explorer-123456` **(changed in version 3; it used to be made from the email)**.
- `name`: defaults to `username`. `bio`: up to 180 characters. `role`: `"member"` or `"moderator"`.
- Moderators are set by the server setting `MODERATOR_EMAILS` (comma-separated emails). There is no admin screen yet.

**Map**:

```json
{
  "id": 5, "title": "Patiala heritage", "description": "Forts and palaces", "category": "Heritage",
  "visibility": "public", "owner_id": 3, "owner_username": "saneh", "owner_name": "Saneh",
  "place_count": 3, "contributor_count": 2,
  "pins": [{ "lat": 30.3241, "lng": 76.4031, "name": "Qila Mubarak" }],
  "shared_with": [], "created_at": "2026-10-11T09:30:00Z", "updated_at": "2026-10-12T10:00:00Z"
}
```

`pins` lists up to 12 places, oldest first, for drawing the map card. `shared_with` is only filled for the owner of a private map.

**Location** gains `map_id`, `owner_username`, `verified_at`, `verified_by`, `notes`:

```json
{
  "id": 42, "map_id": 5, "name": "Qila Mubarak", "description": "Fort in the old city.",
  "lat": 30.3241, "lng": 76.4031, "visibility": "public", "tags": ["heritage"],
  "photos": [{ "id": 7, "url": "/media/photos/7.jpg" }],
  "notes": [{ "id": 1, "username": "ananya", "text": "Best at 8 AM.", "created_at": "2026-10-12T10:00:00Z" }],
  "owner_id": 3, "owner_username": "saneh", "verified_at": "2026-10-12T10:00:00Z", "verified_by": "ananya",
  "created_at": "2026-10-11T09:30:00Z"
}
```

`verified_at` and `verified_by` are `null` until someone confirms the place.

**LocationCreate** gains `map_id` (optional). When `map_id` is given, `visibility` is optional and is copied
from the map. When it is missing, `visibility` is required, as in version 1.

### New endpoints

| Method and path | Auth | What it does |
|---|---|---|
| `PATCH /auth/me` | required | Body `{ "name"?, "bio"? }`. Returns `User`. |
| `GET /maps?scope=public\|mine\|shared&q=&category=` | optional (`mine` and `shared` need a token) | `{ "items": [Map] }`, newest updated first. `public` is the default. `shared` = private maps others shared with my email. |
| `POST /maps` | required | Body `{ "title", "description"?, "category"?, "visibility" }`. Returns `Map` (201). Title 3 to 72 characters. |
| `GET /maps/{id}` | optional | `Map`. `404` if private and the caller is not the owner or shared with. |
| `GET /maps/{id}/locations` | optional | `{ "items": [Location] }`, oldest first. Same visibility rule as the map. |
| `POST /maps/{id}/shares` | required, owner | Body `{ "email" }`. Private maps only. Returns `Map`. `400` for a public map, yourself or a duplicate. |
| `DELETE /maps/{id}/shares/{email}` | required, owner | Returns `Map`. |
| `POST /locations/{id}/notes` | required | Body `{ "text" }` (1 to 500). Returns `Location`. Used when a new submission turns out to be an existing place. |
| `POST /locations/{id}/verify` | required | Sets `verified_at` and `verified_by` to now and the caller. Returns `Location`. |
| `POST /locations/{id}/reports` | required | Body `{ "kind", "note"? }`. `kind` is `wrong_location`, `no_longer_exists`, `duplicate`, `spam` or `other`. Returns `Report` (201). |
| `GET /reports?status=open\|dismissed\|removed` | required, moderator | `{ "items": [Report] }`, newest first. `403` for a non-moderator. |
| `POST /reports/{id}/resolve` | required, moderator | Body `{ "action": "dismiss" \| "remove" }`. `remove` deletes the place and closes every open report about it. Returns `Report`. |

**Report**:

```json
{ "id": 9, "location_id": 42, "place_name": "Qila Mubarak", "map_title": "Patiala heritage", "kind": "wrong_location",
  "note": "Pin looks off", "reporter_username": "ananya", "status": "open", "created_at": "2026-10-12T10:00:00Z" }
```

`location_id` becomes `null` once the place is removed. `place_name` and `map_title` are kept so the report still makes sense.

### Changed rule **(changed)**

- `POST /locations/{id}/photos` (version 1: owner only) now allows **any signed-in user who can see the place**.
  The reason is the duplicate flow: when someone finds an existing place, their photo is added to it instead of
  creating a copy. The `403` case therefore no longer applies; `404` still covers places the caller cannot see.

### Rules that stay on the server

- Visibility: a private map, and every place in it, is invisible (`404`) to everyone except the owner and the
  emails it is shared with. Private places never appear in `GET /locations` or `GET /maps` for anyone else.
- A place added to a public map is public. A place added to a private map is private.
- Only a signed-in user can add, verify, report or share anything. Reading public maps and places needs no account.

### Not in version 2 (still on the frontend)

Tag suggestions and the "is this a duplicate?" check run in the browser for now, using the places already
fetched. They move to the server (embeddings and PostGIS) in a later version.

## Version 3 additions (proposed)

Why: the pre-deployment security review (November 2026) found that nobody could remove content, that limits
were missing, and that some rules could be abused. Version 3 keeps every version 2 route and field; the rules
marked **(changed)** are stricter.

### New endpoints

| Method and path | Auth | What it does |
|---|---|---|
| `DELETE /maps/{id}` | required, owner | Deletes the map and **every place on it** (also places other people added) with their photos. `204`. |
| `DELETE /locations/{id}` | required | The place's author, the owner of its map, or a moderator. Deletes it with its photos; its open reports are closed. `204`, `403` for anyone else. |
| `DELETE /locations/{id}/photos/{photo_id}` | required | The uploader, the place's author, the map owner or a moderator. `204`. |
| `DELETE /locations/{id}/notes/{note_id}` | required | The note's author, the place's author, the map owner or a moderator. `204`. |
| `DELETE /auth/me` | required | Body `{ "password" }`. Deletes the account and what it owns: its maps (with all places on them), its places, the photos it uploaded, its notes and reports, and shares made to its address. `204`, `401` for a wrong password. |

Every deletion is written to an audit log on the server (who, what, when).

### Changed rules **(changed)**

- **Sharing:** `POST /maps/{id}/shares` only accepts an email that already has an account; otherwise `400`
  ("No PinPoint account uses that email"). E-mails are not verified, so sharing with an unused address would
  let whoever registers it first read the map.
- **Moderator addresses:** `POST /auth/signup` answers `400` "Email already registered" for an address listed in
  `MODERATOR_EMAILS`. The account must exist before the address is listed.
- **Verify:** `POST /locations/{id}/verify` answers `400` when the caller added the place. Verifying again changes nothing.
- **Reports:** one open report per person per place; a second answers `400` "You already reported this place".
- **Photos:** at most 10 per place (`422` after that). Every upload is decoded and re-saved without its
  metadata (GPS position, time, camera), so stored files are not byte-identical to the upload. A file that
  only starts like an image, or unpacks to more than 40 megapixels, answers `415`. A request body over
  5.5 MB answers `413` before it is read.
- **Passwords:** 8 to 128 characters.
- **Paging:** `GET /maps` takes `limit` (default 100, max 200) and `offset`; `GET /maps/{id}/locations` takes
  `limit` (default 500, max 500) and `offset`; `GET /reports` takes `limit` (default 100, max 200) and `offset`.
- **Search:** `%` and `_` in `q` match literally.

### Rate limits

Answer `429` with a `Retry-After` header (seconds). The frontend should show "Too many attempts, try again later".

| Action | Limit |
|---|---|
| Login | 10 per email and 30 per IP address per 15 minutes |
| Signup | 10 per IP address per hour |
| New place / photo / note / report / map | 60 / 60 / 30 / 20 / 20 per user per hour |
| Share a map | 30 per user per hour |
| Delete account | 5 attempts per user per 15 minutes |

### Other server behaviour

- `GET /health` checks the database and answers `503` when it is unreachable.
- With `APP_ENV=production` the interactive API docs (`/docs`, `/redoc`, `/openapi.json`) are off.

## Version 4 additions (proposed)

Why: a free host has no permanent disk, so photos are stored in the database, and the pre-deployment review
(SEC-035) asked that a private photo cannot be fetched by anyone who merely has its address.

### Changed: photo links **(changed)**

- A photo's `url` is now a **signed, expiring link**: `/api/v1/media/photos/7?exp=1794787200&sig=<hex>`.
  It is relative to the API host (the frontend already prefixes the API origin for relative photo URLs).
- Only people who may see the place receive the link, so there is no login on the photo route itself
  (an `<img>` tag cannot send one). A link works for 6 to 12 hours and is renewed every time the place is loaded.
  The frontend must therefore **not store photo URLs**; it must read them from the place each time.
- `GET /media/photos/{id}` answers `200` with the picture, `403` for a missing, wrong or expired signature (`422` if `exp` or `sig` is missing)
  and `404` if the photo no longer exists.
- The old public `/media/photos/<name>` address no longer exists (`404`).
- Photos are shrunk to at most 1600 pixels on the longest side, and images over 24 megapixels are refused (`415`).

### New: `GET /config`

- **Auth:** none
- **200:** `{ "signups_open": true }`. The signup page reads this to show "New accounts are closed" before anyone fills in the form.

### Changed: closing signups **(changed)**

- When the server setting `SIGNUPS=closed` is set, `POST /auth/signup` answers **`403`** with
  `{ "detail": "Signups are closed for now. Please check back later." }`. Signing in is not affected.

## Version 5 additions (proposed)

Why: e-mail addresses were never confirmed (SEC-034), and a forgotten password could not be recovered.
E-mail is optional on the server: with no e-mail provider set up, none of this is active and everything behaves as in version 4.

### New field and endpoints

`User` gains `email_verified` (boolean). It is `false` until the person opens the link e-mailed to them.

| Method and path | Auth | What it does |
|---|---|---|
| `POST /auth/verify-email` | none | Body `{ "token" }`. The token comes from the link in the e-mail. Returns `User`. `400` "This link is invalid or has expired" if the token is unknown, used or older than 24 hours. |
| `POST /auth/resend-verification` | required | Sends a new link; older unused links stop working. `202`. `503` if e-mail is not set up. Limit: 3 per hour. |
| `POST /auth/forgot-password` | none | Body `{ "email" }`. **Always `202`** with the same message, whether or not the address has an account, so the form cannot be used to find out who has one. Limits: 10 per IP and 3 per address per hour. |
| `POST /auth/reset-password` | none | Body `{ "token", "password" }` (8 to 128 characters). Sets the new password, confirms the address, and uses the link up. Links expire after 1 hour. `400` for a bad, used or expired link. |

Links in e-mails open the website at `/verify-email?token=...` and `/reset-password?token=...`.
The server keeps only a hash of each token; a link works once; asking for a new link cancels the older one.
A confirmation link cannot be used to reset a password, or the other way round.

### New rule when `EMAIL_VERIFICATION=required` **(changed)**

- The routes that add content answer **`403`** "Please confirm your e-mail address first. We sent you a link." until the address is confirmed:
  `POST /maps`, `POST /maps/{id}/shares`, `POST /locations`, photo upload, notes, verify and reports.
  Reading, signing in and deleting your own things are not affected.
- The `moderator` role applies only to a confirmed address.
- `GET /config` gains `email_verification` (boolean), so the site knows whether to ask people to confirm.
- The server refuses to start if verification is required but no e-mail provider works.

---

## Version 6 additions (proposed): the admin area

Saneh must approve before the website uses these. Part 1 of 2 (people, statistics, reports, audit log). Part 2 adds hiding, bulk actions, export and site settings.

### Roles and suspension **(changed)**

- `User.role` is now `"admin"`, `"moderator"` or `"member"`. An admin is an address listed in the server setting `ADMIN_EMAILS`, or an account an admin made one; the same rules apply as for moderators (confirmed address when `EMAIL_VERIFICATION=required`). Admins also have every moderator power.
- A suspended account gets **`403`** "This account is suspended" on `POST /auth/login` (only after a correct password) and on every route that needs a signed-in user. On public routes it is treated as a guest.

### New endpoints (all need an admin; `401` for guests, `403` for everyone else)

| Method and path | What it does |
|---|---|
| `GET /admin/stats` | `users` (total, confirmed, new_7_days, new_30_days, suspended), `maps` (total, public, private), `content` (places, photos, notes, photo_bytes), `reports` (open, resolved), `signups_per_day` (30 entries, `{day, count}`), `server` (`today`, `last_30_days`, `per_day`: requests, errors_4xx, errors_5xx, average_ms). |
| `GET /admin/users?search=&role=&limit=&offset=` | `{ total, items }`. `role` is `admin`, `moderator`, `member` or `suspended`. Each item: id, email, username, name, role, stored_role, listed_in_settings, email_verified, suspended, suspended_reason, created_at, maps, places. |
| `GET /admin/users/{id}` | The same plus `photos`, `reports_against_their_places`, `reports_made`. |
| `POST /admin/users/{id}/suspend` | Body `{ "reason" }` (3 to 200 characters). Not yourself, not another admin (`400`). |
| `POST /admin/users/{id}/unsuspend` | Lifts the suspension. |
| `POST /admin/users/{id}/verify-email` | Marks the address as confirmed. |
| `PUT /admin/users/{id}/role` | Body `{ "role": "user" \| "moderator" \| "admin" }`. `400` for yourself and for addresses listed in `ADMIN_EMAILS` or `MODERATOR_EMAILS` (change those in the server settings). |
| `DELETE /admin/users/{id}` | Deletes the account and everything it owns. Not yourself, not another admin. `204`. |
| `GET /admin/reports?status=all\|open\|dismissed\|removed&limit=&offset=` | `{ total, items }` of `Report`, newest first. |
| `GET /admin/audit?action=&limit=&offset=` | `{ total, items }`: id, actor (username or null), action, target_type, target_id, detail, created_at. |

Every change above is written to the audit log.

### Part 2: hiding, removing, bulk actions, settings, export (all need an admin)

**Hiding.** A map or place an admin has hidden answers `404` to everyone except admins (the owner too), is left out of every list, search, bounding-box result, map page, place count and pin list, and its photo links stop working at once. Places on a hidden map are hidden with it. Unhiding restores everything. Nothing is deleted.

| Method and path | What it does |
|---|---|
| `GET /admin/maps?search=&visibility=&hidden=&limit=&offset=` | `{ total, items }`: id, title, category, visibility, owner_id, owner_username, places, hidden, created_at, updated_at. Includes private maps. |
| `POST /admin/maps/{id}/hide` | Optional body `{ "reason" }` (up to 200 characters, goes to the audit log). |
| `POST /admin/maps/{id}/unhide` | Makes it visible again. |
| `DELETE /admin/maps/{id}` | Removes the map, its places and photos. `204`. |
| `GET /admin/places?search=&map_id=&hidden=&limit=&offset=` | `{ total, items }`: id, name, map_id, map_title, owner_id, owner_username, visibility, hidden, map_hidden, lat, lng, tags, photos, created_at. |
| `POST /admin/places/{id}/hide` and `/unhide` | As for maps. |
| `DELETE /admin/places/{id}` and `DELETE /admin/places/{id}/photos/{photo_id}` | Remove a place or one photo. `204`. |
| `POST /admin/reports/bulk` | Body `{ "ids": [1 to 100 report ids], "action": "dismiss" \| "remove" }`. Returns `{ done, skipped }` (missing or already resolved reports are skipped). One audit row per report. |
| `POST /admin/places/bulk` | Body `{ "ids": [1 to 100 place ids], "action": "hide" \| "unhide" \| "delete" }`. Returns `{ done, skipped }`. One audit row per place. |
| `GET /admin/settings` | `{ banner_text, banner_level, signups, signups_open, signups_default_open }`. `signups` is `open`, `closed` or `default` (use the server setting `SIGNUPS`). |
| `PUT /admin/settings` | Any of `{ "banner_text" (up to 280 characters, empty removes the banner), "banner_level": "info" \| "warning", "signups": "open" \| "closed" \| "default" }`. Only the fields sent change. |
| `GET /admin/export/{users\|places\|reports\|audit}.csv` | A spreadsheet file (UTF-8 with a byte-order mark, at most 20000 rows). No password hashes or tokens. Cells that start with `=`, `+`, `-` or `@` get a leading `'`. The download is recorded in the audit log. |

**`GET /config` gains** `banner_text` (empty when there is no banner) and `banner_level` (`info` or `warning`). `signups_open` now follows the admin's switch when it has been set, else `SIGNUPS`.

**`GET /admin/stats`** gains `maps.hidden` and `content.hidden_places`; hidden maps are no longer counted as `public` or `private`.

---

## Frontend mocks

While an endpoint isn't merged yet, the frontend uses mock data in `frontend/src/mocks/`,
shaped exactly as above. Set `VITE_USE_MOCKS=true` to use mocks and `false` to call the real API.
If the real API returns something different from this file, fix the side that doesn't
match the contract. Don't quietly adapt the other side.
