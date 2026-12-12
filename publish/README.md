# Publishing hub

Posts each approved video from this repository to **this channel's** accounts:

| Platform | What happens | When |
|---|---|---|
| YouTube Shorts | Uploaded and scheduled | As soon as the video is approved; YouTube releases it at `publish_at` |
| Instagram Reels | Posted | First run at or after `publish_at` (usually within 30 minutes) |
| TikTok | Sent to the TikTok app as a **draft**; you open TikTok and tap Post | First run at or after `publish_at` |

It runs on GitHub Actions (free for private repositories: 2,000 minutes a month per GitHub account; this uses roughly 300-600). Nothing runs on your computer. Every channel repository has its own copy and its own keys, so a video can only go to that channel's accounts, and the script also refuses to post if the connected account is not the one named in `publish/config.json`.

## Day to day

1. Claude makes the video and writes `videos/<slug>/post.json` with `"approved": false`.
2. You watch the final video. When you are happy, say **"publish"** in chat.
3. Claude puts the video file on the branch `media/<slug>`, sets `"approved": true` and pushes.
4. YouTube is scheduled within a minute. At the posting time Instagram goes out and the TikTok draft arrives in your TikTok app (notification). Open it, paste the caption from `post.json` (`tiktok.caption`), switch on **AI-generated content** in the post settings if you want the label, and tap Post.
5. Results are written to `videos/<slug>/published.json`. If something fails, the run shows a red cross under the repository's **Actions** tab and GitHub emails you; it retries up to 3 times, then waits for a person.

Things it cannot do: pin a comment (do it in YouTube Studio), set a custom Shorts thumbnail (YouTube does not allow it through the API; Instagram uses the frame at `thumb_offset_ms`), or write the TikTok caption (TikTok drafts arrive without one).

## `post.json`

```json
{
  "approved": false,
  "publish_at": "2026-11-20 19:00",
  "youtube": {
    "title": "The Loneliest Place on Earth: Point Nemo",
    "description": "…",
    "tags": ["point nemo", "geography facts"],
    "category_id": "27",
    "made_for_kids": false,
    "synthetic_media": false
  },
  "instagram": {
    "caption": "… #geography #maps",
    "thumb_offset_ms": 3750
  },
  "tiktok": {
    "caption": "… #geography #fyp"
  }
}
```

- `publish_at` is Central European time (`timezone` in `config.json`; summer time is handled).
- Leave a platform out (or set it to `null`) to skip it for that video.
- `synthetic_media` is YouTube's "altered or synthetic content" disclosure. It is meant for realistic content that could be mistaken for real footage; an animated map with a narrator voice normally does not need it.
- Check a file without posting anything: `python3 publish/publish.py check`.

## One-time setup for this channel

Add every value below as a secret: on GitHub open this repository → **Settings → Secrets and variables → Actions → New repository secret**. Never paste them into chat or into a file.

### 0. GitHub token for renewing keys (`GH_SECRETS_TOKEN`)

Instagram and TikTok keys are renewed automatically, and the new key has to be saved back into the secrets.

1. Open https://github.com/settings/personal-access-tokens/new
2. Name: `publish <repository name>`. Expiration: the longest offered (renew it before it runs out). Resource owner: the account that owns this repository.
3. Repository access: **Only select repositories** → this repository.
4. Permissions → Repository permissions → **Secrets: Read and write**. Nothing else.
5. Generate, copy, and save it as the secret `GH_SECRETS_TOKEN`.

### 1. YouTube (`YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`)

One Google Cloud project can serve all your channels; steps a-d are needed only once.

a. https://console.cloud.google.com → create a project, for example `shorts-publisher`.
b. **APIs & Services → Library** → search **YouTube Data API v3** → **Enable**.
c. **Google Auth Platform** (or **OAuth consent screen**) → set it up as **External**, with your email as contact. Then under **Audience**, click **Publish app** so the status is **In production**. (In "Testing" the sign-in stops working after 7 days. Google will call the app "unverified"; that is fine for your own channels.)
d. **Clients → Create client** → type **Web application** → under *Authorized redirect URIs* add `https://developers.google.com/oauthplayground` → Create. Keep the **Client ID** and **Client secret**.

For each channel:

e. Open https://developers.google.com/oauthplayground → gear icon (top right) → tick **Use your own OAuth credentials** → paste the Client ID and secret.
f. In the box under the list on the left, type exactly:
   `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly`
   → **Authorize APIs**.
g. Pick the channel email, then **pick this repository's channel** in the list of channels. On "Google hasn't verified this app" choose **Advanced → Go to … (unsafe)** → Continue/Allow.
h. **Exchange authorization code for tokens** → copy the **Refresh token**.
i. Save the secrets `YT_CLIENT_ID`, `YT_CLIENT_SECRET` and `YT_REFRESH_TOKEN`.

### 2. Instagram (`IG_ACCESS_TOKEN`)

a. The Instagram account must be a **professional account**: Instagram app → Settings → *Account type and tools* → switch to professional (Creator is fine).
b. https://developers.facebook.com → **My Apps → Create app** → use case **Manage messaging & content on Instagram** → no business portfolio yet → Create. One app serves all channels. In **App settings → Basic** set the privacy policy URL `https://ytanimationclaude.github.io/privacy.html` and terms URL `https://ytanimationclaude.github.io/terms.html`.
c. **Use cases → Manage messaging & content on Instagram → Customize → API setup with Unified login.** Attach a business portfolio when asked (free; create one if needed; skip "Verify your business", it is not needed).
d. **Add people → Instagram Tester** → this channel's Instagram username. Accept the invite on instagram.com → Settings → *Website permissions → Apps and websites → Tester invites* (https://www.instagram.com/accounts/manage_access/).
e. **Step 1 – configuration:** create one from the template (system-user token, never expires) and select it.
f. **Generate access tokens → Add account** (this channel's Instagram) → **Generate token** → copy → save as `IG_ACCESS_TOKEN`. Note the number shown under the account name: it goes in `publish/config.json` as `instagram.user_id`, with the username as `instagram.username` (or tell Claude both).

This token never expires and Instagram receives the video file directly. (An Instagram Login token starting with `IG` also works; it expires after 60 days and is renewed by the weekly **Refresh tokens** workflow.)

### 3. TikTok drafts (`TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, then the connect workflow)

This is the least tested part: TikTok's developer site changes often, and the draft upload has to be confirmed on the first real video.

a. https://developers.tiktok.com → log in → **Manage apps → Connect an app**.
b. Add the products **Login Kit** and **Content Posting API**; scopes `user.info.basic` and `video.upload`.
c. Login Kit → Redirect URI: any https address you control or a placeholder such as `https://www.example.com/tiktok`. After signing in, TikTok sends the browser there with the code in the address bar; the page itself does not need to work.
d. Use **Sandbox**: create a sandbox, add **this channel's TikTok account** as a target user, and use the sandbox **Client key** and **Client secret**. Save them as `TIKTOK_CLIENT_KEY` and `TIKTOK_CLIENT_SECRET`.
e. Repository → **Actions → Connect TikTok → Run workflow**: fill in the redirect URI, leave the code empty, run. Open the run's log and open the sign-in link it prints, logged in to this channel's TikTok.
f. After approving, the address bar shows `…?code=XXXX&…`. Copy the part after `code=` up to the next `&`, and within a few minutes run **Connect TikTok** again with that code. It saves `TIKTOK_REFRESH_TOKEN` and prints this account's `open_id`.

### 4. Check and lock the accounts

Repository → **Actions → Publish videos → Run workflow → mode: verify**. The log lists the YouTube channel id, Instagram username and TikTok open_id it is connected to. Put them in `publish/config.json` (or tell Claude to). Until they match, the script refuses to post to that platform.

## Files

- `publish/publish.py` — the script (Python standard library only); `publish/test_publish.py` — offline tests: `python3 -m unittest publish/test_publish.py`
- `publish/config.json` — this channel's account ids, time zone, YouTube category
- `publish/stage_media.sh` — puts a finished video on `media/<slug>`
- `.github/workflows/publish.yml` — runs on approval, around the posting times, or by hand (`run`, `verify`, `refresh`)
- `.github/workflows/refresh-tokens.yml` — weekly key renewal
- `.github/workflows/tiktok-connect.yml` — one-time TikTok sign-in
