# Property Video Studio - Partner API (v1)

DRAFT 2026-12-11. Written from the code (`api_server.py` partner routes, `partner_api.py`, `partner_webhook.py`, `partner_messages.py`),
not from memory. Items marked **[not yet available]** are planned, not live.

Property Video Studio turns the photos and the description of a property listing into a video (about 30 seconds, 1920x1080), narrated
or with music and on-screen texts.
A partner (a CRM, a photography platform) sends a listing; we build the video, a person on our side checks it, and the partner is notified
when it is ready to download.

## Base URL

```
https://api.propertyvideostudioai.com
```

All requests and responses are JSON over HTTPS, except the video download (MP4).

## Authentication

Every request carries the partner API key:

```
Authorization: Bearer <your API key>
```

- Keys are issued by us, one per partner, and shown once. We store only a hash: a lost key cannot be recovered, only replaced.
- A missing or malformed header, or an unknown or deactivated key, gets `401`.
- A partner sees only its own videos: a video of another account gets `403`.

## Endpoints

| Method | Path | What it does |
|---|---|---|
| POST | `/v1/videos` | Request a video for a listing |
| GET | `/v1/videos/{id}` | Status of one video |
| GET | `/v1/videos?external_ref=...` | Status of the video for your own reference |
| GET | `/v1/videos/{id}/download` | Download the MP4 (only once `completed`) |

### POST /v1/videos

Request body:

| Field | Type | Required | Notes |
|---|---|---|---|
| `external_ref` | string | yes | Your unique reference for this listing/video. Also the idempotency key (see below). |
| `agency_name` | string | yes | The agency (or photographer) the video is for. |
| `agency_external_id` | string | no | Your stable id for that agency. Recommended: without it agencies are matched by name. |
| `property_name` | string | no | Title of the property. Default `"Property"`. |
| `description` | string | yes | The listing text. The agency's own self-presentation is removed before the narration is written. |
| `features` | list of strings | no | Extra features (e.g. `"terrace"`, `"parking"`). |
| `photos` | list of objects | yes | See below. |
| `callback_url` | string (URL) | yes | Where we POST the result (see Webhooks). May contain your own token. |
| `listing_url` | string (URL) | no | The public listing page, for our reviewer. |
| `language` | string | no | `"en"`: the video is narrated in American English (US voice) and the messages to the agency (`failure_message`) are in English. Missing or other: Italian. **[English: in test]** |
| `agency_logo_url` | string (URL) | no | The agency logo, shown in a corner of the video. |
| `voice_id` | string | no | Leave empty: the default voice is used. |
| `output_format` | string | no | `"landscape"` (16:9). Leave empty to let us decide from the photos. **[portrait: not yet available]** |
| `presentation` | object | no | How the video sounds and what it shows: voice, background music, on-screen texts. See below. Missing: the choice agreed for the agency, otherwise a narrated video without music or texts. |

Each item of `photos`:

| Field | Type | Required | Notes |
|---|---|---|---|
| `url` | string (URL) | yes | Publicly downloadable image (JPEG/PNG). Full resolution preferred. |
| `category` | string | no | Room type if you have it (e.g. `living_room`, `kitchen`, `bedroom`, `bathroom`, `exterior`, `floorplan`). Missing or unknown: we classify the photo. |
| `order` | integer | no | Your display order. |
| `label` (or `caption`) | string | no | The caption the agency gave the photo. |

`presentation` (all fields optional):

| Field | Type | Default | Notes |
|---|---|---|---|
| `voice` | boolean | `true` | `false`: no narration; the video is about 30 seconds (with music and texts, if asked). |
| `music` | `true`, `"auto"`, `false`, `null` or a track name | none | `true` / `"auto"`: we choose the track from the property type (villa, penthouse, pool...: a cinematic track; modern / loft: an electronic one; other homes: piano or guitar). A track name must be one of `music_options` (see the agency profile). |
| `captions` | boolean | `false` | `true`: the name of the room on each scene (for example "Soggiorno", "Cucina"), in the language of the video. |
| `font` | string | `"moderno"` | The font of the texts: `"moderno"`, `"elegante"`, `"anni20"` or `"classico"`. |

Each choice is independent. Examples: `{"voice": false, "music": true, "captions": true}` (music and texts, no narration);
`{"music": true}` (narration with soft music under it); `{"voice": false, "captions": true}` (a silent video with texts);
`{"voice": false}` (a silent video).
A `presentation` object replaces the agency's defaults as a whole: fields you leave out take the defaults of this table, not
the agency's choice (except `font`, which keeps the agency's when you leave it out). An unknown field, a wrong type, an unknown track or font
gets `422` and creates nothing.

**Narrated videos of a new agency** wait for the agency to confirm how its name is pronounced (see "Agency profile"): the answer is
`queued` with `reason: "waiting_agency_pronunciation"`, `expires_at` and a `message` to show the user, for example:

```json
{ "id": "a1b2c3d4", "status": "queued", "reason": "waiting_agency_pronunciation", "expires_at": "2026-12-22T10:00:00",
  "message": "Il video partirà quando l'agenzia avrà confermato la pronuncia del proprio nome. Senza conferma entro il 22/12/2026 la richiesta verrà annullata." }
```

The video starts by itself as soon as the pronunciation is confirmed. Without confirmation within **7 days** it becomes `failed` with
`failure_code: "pronunciation_not_confirmed"`. Videos without voice (`"voice": false`) never wait.

What makes a listing suitable: at least **5 usable photos** covering at least **4 different environments** (for example living room,
kitchen, bedroom, bathroom, exterior). Floor plans, photos with logos or watermarks, and portrait (vertical) photos are not used in the
video. A listing below that gets `failed` with `input_not_suitable` and a message that says what is missing.

Response `200`:

```json
{ "id": "a1b2c3d4", "status": "processing" }
```

The answer is immediate; the work happens in the background. Keep the `id`.

**Idempotency.** Sending the same `external_ref` again returns the existing video (same `id`, current status) and creates no new job,
unless the previous attempt `failed` without a delivered video: then a fresh attempt is created (send it again only after fixing what `failure_message` says, e.g. more photos). A video already delivered stays the
answer for its `external_ref`.

**Limit per agency.** A maximum number of videos per agency in any rolling 24 hours (agreed per partner). Above it: `429` with a
`Retry-After` header (seconds).

### GET /v1/videos/{id} and GET /v1/videos?external_ref=...

Response `200`:

```json
{
  "id": "a1b2c3d4",
  "external_ref": "LISTING-123",
  "status": "completed",
  "version": 1,
  "video_url": "https://api.propertyvideostudioai.com/v1/videos/a1b2c3d4/download?v=1",
  "expires_at": "2027-01-14T10:00:00",
  "message": "Il link del video resta valido fino al 14/01/2027: scaricalo per conservarlo."
}
```

**Link validity.** A delivered video can be downloaded for **30 days after its last delivery** (`expires_at`, UTC); `message` is a sentence
to show the user, in the language of the video. A new version restarts the 30 days. After that the video is removed on our side:
`GET` still answers `completed`, without `video_url` and `version`, with a `message` saying the link expired; the download answers `410`.
Download and keep the file on your side.

`video_url` and `version` are present only when `status` is `completed`. `version` is 1 for the first delivery, then 2, 3... for each
new version of the same video; `video_url` carries it (`?v=N`), so each version has its own link. `failure_code` and `failure_message` are present only when `status` is `failed`.
`404` when the id or the reference is unknown for your account.

### GET /v1/videos/{id}/download

Returns the MP4 file (`video/mp4`), exactly as produced (no re-encoding on download). Requires the same `Authorization` header.
`400` "Video not ready" before the video is `completed`.

- Without `v`: the latest delivered version (links saved before versions existed keep working).
- `?v=N`: exactly version N. `404` "Version not found" for a version that does not exist (yet). `410` "Version no longer available"
  for an older version replaced before versions were kept (December 2026); the latest is always available. `422` if `v` is not a number.

## Statuses

| Status | Meaning |
|---|---|
| `queued` | Waiting for the agency to confirm the pronunciation of its name (`reason`, `expires_at`, `message`). Nothing is made yet. |
| `processing` | Received; the photos, the narration and the clips are being made. |
| `in_review` | A person on our side is checking the listing or the finished video. Nothing to do on your side. |
| `completed` | Released: `video_url` is valid. |
| `failed` | No video will be delivered for this request. See `failure_code`. |

Typical path: `processing` -> `in_review` -> `completed`. A video is never delivered without our review.

**A new version of a delivered video.** If we improve a video after delivery, you keep the delivered one (`completed`, same
`version` and `video_url`) until the new version is released; then you receive a new `completed` webhook with `updated_at`, `version`
increased by 1 and a `video_url` ending in `?v=` the new version. Download it to show the new version; earlier versions stay downloadable
with their own `?v=`.

## Failure codes

| `failure_code` | Meaning | What to do |
|---|---|---|
| `input_not_suitable` | The listing cannot make a standard video: not enough usable photos or environments, photo quality, or mostly vertical (portrait) photos, found by our automatic check or by our reviewer before production (for example a duplicate listing or a property type not suited to the video). `failure_message` says why. | Add photos and send again (a new request with the same `external_ref` starts a fresh attempt). |
| `generation_failed` | A processing error on our side. Our team is told automatically. | Nothing; we contact you if needed. You may retry later. |
| `rejected_by_operator` | Our reviewer did not accept the finished video. | Contact us. |
| `pronunciation_not_confirmed` | The agency did not confirm the pronunciation of its name within 7 days. | Confirm it (agency profile) and send the request again. |

`failure_message` is a sentence safe to show to the agency; it never contains technical details.

## Agency profile

Filled once per agency, typically the first time the agency uses the service in your CRM. The agency is identified by your
`agency_external_id` (the same value you send in `POST /v1/videos`).

| Method | Path | Purpose |
|---|---|---|
| GET | `/v1/agencies/{agency_external_id}/profile` | Read the profile. `404` if the agency is unknown for your account. |
| PUT | `/v1/agencies/{agency_external_id}/profile` | Create (needs `agency_name`) or update: pronunciation, its confirmation, defaults. |
| POST | `/v1/agencies/{agency_external_id}/pronunciation/sample` | An mp3 of how the voice says the name. At most **5 per agency**, then `429`. |
| GET | `/v1/music/{track}` | The mp3 of a music track, to choose one. |

Profile (GET and PUT answer):

```json
{ "agency_external_id": "agency-42", "agency_name": "THRINAKIE GROUP",
  "pronunciation": "Thrinakie Group", "pronunciation_confirmed": false, "pronunciation_samples_left": 5,
  "defaults": { "voice": true, "music": "auto", "captions": true, "font": "moderno" },
  "music_options": [false, "auto", "abstract_beauty", "acoustic_guitar", "cinematic", "elegant_piano", "luxury_real_estate"],
  "music_previews": { "cinematic": "https://api.propertyvideostudioai.com/v1/music/cinematic", "...": "..." },
  "font_options": ["anni20", "classico", "elegante", "moderno"] }
```

PUT body (all optional; `agency_name` required only for a new agency):

```json
{ "agency_name": "THRINAKIE GROUP", "pronunciation": "Trinachie Group", "pronunciation_confirmed": true,
  "defaults": { "voice": true, "music": "auto", "captions": true, "font": "classico" } }
```

- `pronunciation`: how the name should sound, written as it is read (for example "Trinachie"). We propose one; the user may change it.
- Suggested flow: show the proposal, let the user listen (`sample`), correct it if needed, then save with `"pronunciation_confirmed": true`.
- `defaults` apply to the agency's new videos when the request has no `presentation`; same fields and rules as `presentation`.
- A wrong value gets `422` and nothing is saved.

## Webhooks

When a video reaches `completed` or `failed`, we POST to your `callback_url`:

```json
{ "id": "a1b2c3d4", "external_ref": "LISTING-123", "status": "completed", "version": 1,
  "video_url": "https://api.propertyvideostudioai.com/v1/videos/a1b2c3d4/download?v=1",
  "expires_at": "2027-01-14T10:00:00", "message": "Il link del video resta valido fino al 14/01/2027: scaricalo per conservarlo." }
```

```json
{ "id": "a1b2c3d4", "external_ref": "LISTING-123", "status": "failed",
  "failure_code": "input_not_suitable", "failure_message": "..." }
```

- `updated_at` (ISO 8601, UTC) is added to `completed` when it announces a new version of a video already delivered.
- No `failed` webhook is sent for a video that was already delivered: you keep the delivered video.
- **Success** = any `2xx` answer within 10 seconds. Otherwise we retry after **1, 5 and 15 minutes** (4 attempts in all). If all fail,
  our team is told; the status stays readable with `GET /v1/videos/{id}`.
- **Signature**: each partner gets its own webhook signing secret (`whsec_...`) together with its API key, shown once. Every webhook carries:
  - `X-PVS-Timestamp`: the time of sending, in Unix seconds;
  - `X-PVS-Signature`: `v1=` followed by the hex HMAC-SHA256, with your secret, of the timestamp, a dot, and the raw request body
    (`<timestamp>.<raw body>`).

  Verify it on the raw bytes before parsing, and refuse a timestamp more than 5 minutes away from your clock (protection against a
  replayed webhook). A retry is a new request with a new timestamp and signature. Example (Python):

  ```python
  import hmac, hashlib, time

  def pvs_webhook_ok(secret: str, raw_body: bytes, ts_header: str, sig_header: str) -> bool:
      try:
          ts = int(ts_header)
      except (TypeError, ValueError):
          return False
      if abs(time.time() - ts) > 300:
          return False
      expected = "v1=" + hmac.new(secret.encode(), str(ts).encode() + b"." + raw_body, hashlib.sha256).hexdigest()
      return hmac.compare_digest(expected, sig_header or "")
  ```

  Partners created before 2026-12-13 have no secret until they ask for one; their webhooks are unchanged. (legacy: an installation-wide secret, if
  ever set, signs them with `X-Signature` = hex HMAC-SHA256 of the raw body, without timestamp).
- Treat the webhook as a notification: the source of truth is `GET /v1/videos/{id}`.

## HTTP errors

| Code | When |
|---|---|
| `400` | Download before the video is `completed`. |
| `401` | Missing, malformed or invalid API key. |
| `403` | The video belongs to another account. |
| `404` | Unknown id or `external_ref`. |
| `422` | The request body is not valid (missing required field, wrong type, invalid `presentation`). The answer says what is wrong. |
| `429` | Videos-per-agency limit reached; see `Retry-After`. |
| `500` | Our error. |

## Timing

Measured times per phase are being collected from real videos; this section will give them when there are enough
(at least 20 videos). **[not yet available]** Today: the request is acknowledged at once; the automatic production takes minutes,
then the video waits for our review before `completed`.

## Example

```bash
curl -X POST https://api.propertyvideostudioai.com/v1/videos \
  -H "Authorization: Bearer $PVS_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "external_ref": "LISTING-123",
    "agency_name": "Example Realty",
    "agency_external_id": "agency-42",
    "property_name": "Two-bedroom apartment with terrace",
    "description": "Bright two-bedroom apartment ...",
    "features": ["terrace", "elevator"],
    "photos": [
      {"url": "https://example.com/p1.jpg", "category": "living_room", "order": 1},
      {"url": "https://example.com/p2.jpg", "category": "kitchen", "order": 2}
    ],
    "callback_url": "https://example.com/pvs-callback?token=..."
  }'
```
