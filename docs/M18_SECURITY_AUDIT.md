# M18 security audit

30 December 2026. For the project owner and developers. Based on commit `87d7a09` plus the M18 changes.

## Summary

- **Local use on one computer: suitable.** Other websites can no longer send work to the app or read its data.
- **Public hosting: not ready.** There is no login. Anyone who can reach the API can see and use everything. The fixes below do not change that.
- No AI model, score, rule, database table or saved result was changed.

## Findings

Severity is for local use, the way the app runs today. "Shown" means the weakness was reproduced on the old code or in a real browser.

| # | Finding | Severity | Impact | Status |
|---|---|---|---|---|
| 1 | Any website could submit investigations through the visitor's browser (shown) | High | Fake records, a full disk, and use of the paid search allowance | Fixed |
| 2 | The API answered to any host name (shown) | High | A hostile site could point its own name at this computer and read every investigation | Fixed |
| 3 | The dev server let pages on any other local port read all investigations (shown in Chrome) | Medium | Another local program's page could read claims and files | Fixed |
| 4 | No limit on requests or waiting jobs | Medium | Disk, memory and search allowance could be used up | Fixed for local use |
| 5 | A JSON body of up to 300 MB was read into memory (5 MB shown) | Medium | The app could run out of memory | Fixed |
| 6 | Image comparisons could pile up, each holding up to 150 MB | Medium | The app could run out of memory | Fixed |
| 7 | No limit on the size of a video frame | Medium | A small file could unpack into a huge picture | Fixed |
| 8 | A damaged character in a claim caused error 500 (shown) | Low | Confusing failure, no data exposed | Fixed |
| 9 | Invalid-input answers repeated what was sent | Low | Large or unreadable answers | Fixed |
| 10 | Database errors could write claim text to the log | Low | Private text in logs | Fixed |
| 11 | Two source links on the claim page skipped the project's address check | Low | A search result with a `javascript:` address relied on React alone to block it | Fixed |
| 12 | **No login, accounts or ownership** | Low locally, **critical if hosted** | Everyone who can reach the API can read and use everything | **Open** |

## Protections that already existed

- File types are read from the content. The name and declared type are ignored, and files are stored under names the server creates.
- Uploads are limited by size, number and image megapixels. Damaged files are refused and leave nothing behind.
- Database queries use SQLAlchemy parameters. No query is built from user text.
- The page shows outside text as text. The downloaded report escapes it and carries a policy that blocks scripts.
- API keys are stored as secret values, sent only in headers, and never forwarded by a redirect.
- `backend/.env` is ignored by Git and was never committed. A pattern search of all 24 commits found no keys.
- Unexpected errors show only "Internal Server Error".
- The app fetches only from its three research services. It never opens the web pages it finds.
- The backend listens only on this computer. There are no WebSockets and no cookies.

## What was implemented

| Control | How it works |
|---|---|
| Trusted websites | Changing requests must come from the app's own page or API docs. Others get 403. Scripts without browser headers still work |
| Trusted host names | Only `localhost` and `127.0.0.1`. Others get 400 |
| Dev server | Cross-site access switched off in `vite.config.ts` |
| Rate limit | 60 changing requests a minute, shared by everyone, then 429. Refused websites do not use it up |
| Queue limit | 20 unfinished investigations, media analyses and research runs, each, then 429 |
| Comparisons | At most 4 at once, then 429 |
| Request size | 1 MB, except file uploads (300 MB as before) |
| Video frames | At most 36 megapixels, checked before decoding |
| Disk space | Files are refused below 2 GB free (507). Claims still work |
| Response headers | No type guessing, no framing, no use by other sites, no referrer |
| Errors and logs | Input is not repeated, and database errors hide their values |

All limits can be changed with environment variables, listed in the [README](../README.md). The defaults suit local development, so nothing needs to be configured. `.env` files were not touched.

**About CSRF tokens:** they protect logins held in cookies, and this app has none. The origin check stops the same attack today. Keep it when login is added.

## Tests and results

| Check | Result |
|---|---|
| Backend | 205 passed, 0 skipped (65 new) |
| Frontend | 15 passed, 0 skipped (1 new) |
| TypeScript and production build | Passed |
| Chrome, normal use | Create, run, download, JSON claim and image upload all worked |
| Chrome, hostile page on another local port | Created 0 records and could not read the list or show an image, on ports 5173 and 8010 |
| Rate limit on the live server | A burst of 65 quick requests was cut off with 429 |

[test_security.py](../backend/tests/test_security.py) covers trusted and untrusted origins, cross-site requests, hostile files and names, traversal, guessed addresses, bad input, limits, error answers and secret leaks. The normal workflow is covered by the existing tests.

The live check used an empty temporary database with research switched off, so no search allowance was used. **There is no test for one user reading another user's data, because the app has no users.**

### Known package advisories

Checked against the OSV database and `npm audit` on 30 December 2026.

| Package | Advisory | Does it affect the app? |
|---|---|---|
| Pillow 13.0.0 | GHSA-rr9w-vmjp-9cg9, moderate, no fixed version listed | No. The app does not use `ImageMath` and refuses TIFF files |
| torch 2.11.0 | GHSA-rrmf-rvhw-rf47, low, fixed in 2.13.0 | No. The app does not call `torch.jit.script`. An upgrade could change scores, so it needs its own check |
| pip 24.0, setuptools 79.0.1 | Several | Used for installing, not by the running app. Upgrade pip before the next install |
| Frontend packages | None found | |

## Remaining vulnerabilities

1. **No login or ownership.** Any program on this computer can use the API.
2. **Files are decoded inside the main program.** A flaw in Pillow, OpenCV or FFmpeg could affect the whole app.
3. **No limit on video length**, and running work cannot be stopped midway.
4. **The rate limit is shared and kept in memory.** One caller can use it up, and a restart clears it.
5. **An upload is written to a temporary file before the disk check.** Up to 300 MB per request can be used briefly.
6. **No delete function.** Files, including any location data inside them, stay until removed by hand.
7. **Claims are sent to the search services** that are switched on. Do not enter private information.
8. **No script policy on the web page itself**, only on the report. The API docs page loads its scripts from a public CDN.
9. Stored data is not encrypted by the app, and there is no audit log.

## Local deployment limitations

- Keep the default addresses. Do not start the backend with `--host 0.0.0.0` or share port 5173 on a network.
- If the page runs on another port, add its address to `TRUTHLENS_ALLOWED_ORIGINS`.
- `http://[::1]` is not an accepted address. Use `localhost`.
- On a shared computer, other users may be able to reach the app while it runs.

## Public deployment readiness: not ready

| Needed before hosting | Why |
|---|---|
| Login and ownership (below) | Nothing separates one person's data from another's |
| HTTPS behind a proper web server, with the production build | The dev server is not meant for the internet |
| Limits per user, kept outside the program's memory | The shared limit lets one person block everyone |
| File decoding in a separate, restricted process | Contains a decoder flaw |
| Delete function, retention rules and a privacy notice | People upload personal files |
| Script policy for the page, and API docs switched off | Limits the damage of a scripting flaw |
| Database migrations, backups and an audit log | Ownership needs a new column, and data must be recoverable |
| An outside security review | This audit was made by the same assistant that wrote the fixes |

### Suggested login design (not built)

1. Add a `users` table and an `owner_id` on investigations, using Alembic migrations. Existing records go to the owner's account.
2. Use an established library or an outside sign-in provider. Do not write password handling from scratch.
3. Keep sessions on the server, with a `Secure`, `HttpOnly`, `SameSite=Lax` cookie. Keep the origin check and add a CSRF token.
4. Look up every investigation, run, file and frame through its owner. Answer 404 for someone else's, so that nobody can tell it exists.
5. Test each route with two users.

This changes the database and every route, so it needs its own approval.
