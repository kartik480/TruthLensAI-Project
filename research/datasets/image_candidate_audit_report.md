# Image candidate audit report

Date: 2026-12-28, updated 2026-12-29 after the full-size check. Covers the 120 images in `wikimedia_candidates.csv`.

**No person has reviewed these images yet.** An AI assistant viewed the previews and compared the metadata. Its notes are suggestions, not approvals. Every decision in `image_candidate_review.csv` is `pending`.

## Update of 29 December 2026

- All 47 full-size files (41 flagged candidates and 6 reserves) are downloaded. Each matches Wikimedia's published SHA-1 checksum.
- An AI assistant has viewed all 47. **A person has viewed none. All 120 decisions are still `pending`.**
- 17 images are unresolved: 7 because of the licence and 10 because of the date.
- Three images were added to the 38 flagged earlier: wm-073, wm-087 and wm-091, all for licence reasons.
- No duplicates or near-duplicates were found among the 120 candidates and 17 viewed reserves, using an automated picture fingerprint.
- Details: `flagged_image_review.md`. Swaps: `replacement_comparison.csv`. Reviewer steps: `image_review_instructions.md`.

**Corrections to the first report** (its original text is kept in `image_candidate_audit_report.2026-12-28.md`):

- wm-106 is not the only licence conflict. There are seven: wm-004, 059, 073, 087, 091, 106 and 107.
- The 2005 date in wm-054 is an editing date, not a camera date. So three images have conflicting camera dates (wm-026, 031 and 094), and nine have no camera date.
- wm-074 does have GPS data at the museum.
- At full size, the fortress in wm-007, the hiker in wm-031, the tornado in wm-102 and roof damage in wm-101 are visible.
- The time gap in wm-094 is not a simple time-zone shift.

The sections below are from 28 December, with these points corrected.

## Summary

| Measure | Count |
|---|---|
| Candidates viewed by the AI (500-pixel previews) | 120 of 120 |
| Candidates viewed by a person | 0 |
| Accepted | 0 |
| Rejected | 0 |
| Pending | 120 |
| Need additional verification (visual, metadata or licence) | 41 |
| - weak picture | 7 |
| - minor picture concern | 22 |
| - metadata needs a human check | 13 |
| - licence conflict | 7 |
| Nothing flagged | 79 |

Some images have more than one concern, so the sub-counts add up to more than 41.

All 120 previews were downloaded because none had been seen before. Small copies made by Wikimedia were used, not the full-size originals, so fine detail was not checked in the 79 images that were not flagged.

## The three priority images

- **wm-106 (licence): unresolved.** The Wikimedia page says CC BY-SA 2.0. Data embedded in the file says CC BY-SA 3.0. Both allow reuse with attribution and share-alike, but the version to cite is uncertain. A person should open the Flickr page.
- **wm-112 (capture date): consistent.** The camera recorded 2015-07-05 21:38, which matches the stated date. The camera clock itself cannot be verified.
- **wm-115 (source): found, but the time is doubtful.** The source is Flickr, and a Wikimedia review bot confirmed CC BY 2.0 on 2010-01-10. The stated time of 13:25 does not fit the low sun in the picture, and the source title says "dawn". It may be a posting time, so the date also needs checking.

## Weak pictures

| Image | Topic | Problem |
|---|---|---|
| wm-002 | city | The Arch of Titus is small and distant; lawn fills most of the frame. |
| wm-021 | nature | Mostly a stony plain; the glacier is distant. The place name is a beach, which is not what the picture mainly shows. |
| wm-025 | nature | Extremely wide, thin panorama; the volcanoes are unreadable at preview size. |
| wm-038 | nature | Mostly moss plain and cloud; the named glacier is barely visible. |
| wm-059 | animals | The moose is a small dark shape at the edge; this reads as a landscape. |
| wm-076 | transport | Mostly sea and sky; the fishing boat is a tiny dot. |
| wm-101 | weather | Road-closed sign, crane and houses are visible, and one torn roof at full size, but damage is not obvious. Smeared detail and a light streak suggest heavy processing or a photo through glass. |

## Minor picture concerns

| Image | Topic | Concern |
|---|---|---|
| wm-004 | city | Dark, wide view; the named landmarks are small. |
| wm-007 | city | A tanker is as prominent as the bridge; the fortress towers are small but visible at full size. |
| wm-010 | city | The skyline is distant; the shoreline dominates. |
| wm-017 | city | General view without a single main subject. |
| wm-019 | city | Only the dome roof of the named building is visible. |
| wm-020 | city | General view. The cathedral in the location text is the viewpoint, not the subject. |
| wm-031 | nature | The arch is clear; the hiker is visible only at full size. |
| wm-032 | nature | The place or occasion cannot be recognised from the picture alone. |
| wm-034 | nature | The place or occasion cannot be recognised from the picture alone. |
| wm-036 | nature | The place or occasion cannot be recognised from the picture alone. |
| wm-045 | animals | The flamingo is recognisable but small; mudflat and city fill the frame. |
| wm-084 | events | The place or occasion cannot be recognised from the picture alone. |
| wm-085 | events | The place or occasion cannot be recognised from the picture alone. |
| wm-086 | events | The place or occasion cannot be recognised from the picture alone. |
| wm-088 | events | Clear picture of a dog in costume; the parade itself is not visible. |
| wm-093 | events | Very wide, thin panorama; the flower carpet is readable but small. |
| wm-097 | events | Lit gables only; the market is implied. |
| wm-098 | events | Shows a decorated stall; nobody is seen decorating, although the title can be read that way. |
| wm-102 | weather | Dark storm base on the horizon; the tornado is distinct only at full size. |
| wm-104 | weather | Very dark; the funnel is small and faint. |
| wm-107 | weather | Flood is clear. A small figure in the foreground may be a child: check against the no-focus-on-children rule. |
| wm-113 | weather | Cloud and smoke are hard to tell apart; the lake and fire are not clear without the description. |

## Metadata inconsistencies

| Image | Finding |
|---|---|
| wm-012 | No camera capture date. The page describes a composite of six photos. |
| wm-026 | Stated date 2018-01-05, camera date 2018-12-05: possible day/month swap. Place wording is vague. |
| wm-031 | Stated date 2007-07-21, camera date 2007-07-24. |
| wm-046 | No camera capture date; the file was modified in 2019, stated date is 2015. |
| wm-054 | Stated date 2004-07-28, no camera date. The file was edited on 2005-12-05. |
| wm-074 | The place comes from the title, and the camera GPS supports it. |
| wm-094 | Stated date 2019-05-20, camera date 2019-05-21, more than a day apart. |
| wm-102 | No camera capture date. Uploaded the same day; the title also states the date. |
| wm-104 | No camera capture date. |
| wm-106 | Licence version conflict: page says CC BY-SA 2.0, embedded file data says CC BY-SA 3.0. No camera capture date. Check the Flickr page. |
| wm-107 | No camera capture date. Description is in German. |
| wm-108 | No camera capture date. Description is in Italian. |
| wm-115 | Flickr source found; a review bot confirmed CC BY 2.0 on 2010-01-10. Stated time 13:25 does not fit a low sun over London in January, and the source title says dawn. No camera date. |

- For 108 images, the camera date matches the stated date. Three conflict, and nine have no camera date.
- Where the camera recorded GPS (36 images), it agrees with the stated coordinates within 1 km. The two may share one origin, so this is not independent proof.
- Seven images have no coordinates. Their location rests on text only.
- Titles, descriptions and places come from uploaders. None was independently confirmed.

### The ten rows with a review note

- **Still need a check:** wm-026, wm-074, wm-102, wm-106, wm-107, wm-108, wm-115.
- **Explained:** wm-063 (2002 is the vehicle's year) and wm-112 (camera date matches).
- **Handling rule:** wm-091 shows a ceremony crowd. Do not name anyone.

## Licences

- Seven licence conflicts were found: wm-004, 059, 073, 087, 091, 106 and 107. None is resolved.
- 115 images need attribution: creator, licence with link, and a note of any changes. The other five are CC0.
- 100 images are CC BY-SA. Adapted versions that are shared must use the same or a compatible licence.
- The review sheet keeps the creator, licence link and file page for every image.
- These licences cover copyright only. Logos, artworks and recognisable people can raise separate rights.

## Duplicates and related images

- All 120 files are different, and an automated visual comparison found no near-duplicates.
- wm-113 and wm-114 show effects of the same 2018 fire. Keep them in the same split.
- Seven of the 20 event images show fireworks (wm-081 to wm-086 and wm-100). They are different events but look alike, so mismatched claims could be ambiguous.

## Recommended replacements

Seventeen of the 18 reserves were viewed. The Prague guard photo was not, because no event image needed it. Nothing has been swapped.

| Replace | With | Reserve image | Licence | Why |
|---|---|---|---|---|
| wm-002 | reserve-03 | Flag Lowering Ceremony zocalo 20250907 p2.jpg | CC BY 4.0 | Clear flag and ceremony on the square; camera date matches. Its subject is as much an event as a city view. |
| wm-025 | reserve-07 | Skyline Arch, Arches National Park 20110815 1.jpg | CC BY-SA 3.0 | Clear single subject. Same national park as wm-031, so keep both in one split. |
| wm-038 | reserve-08 | View of Svínafellsjökull glacier from Route 1 in Hornafjörður municipality, Iceland, 20240718 1433 2043.jpg | CC BY 4.0 | The glacier is more visible, though still distant. Modest improvement. |
| wm-059 | reserve-12 | Sandhill crane at Llano Seco-7097.jpg | CC BY-SA 4.0 | Clear, large bird; camera date matches. |
| wm-076 | reserve-15 | Байконур, Ан-12 в сквере Авиаторов (2).jpg | CC BY-SA 4.0 | Clear aircraft on a plinth; camera date matches. |
| wm-101 | reserve-18 | View from Doubrava 2019.jpg | CC BY-SA 4.0 | Mist is clearly visible; camera date matches. This is the only weather reserve. |

- **wm-021 has no good replacement.** The remaining nature reserve (Dyrhólaey) also shows a distant subject.
- **Weather has no spare after this swap.** If a person rejects any other weather image, a new one must be collected.

## What the reviewer should do

1. Open each preview and its file page.
2. Set `reviewer_decision` to `accept` or `reject`, and fill in `rejection_reason` for each rejection.
3. Start with the 41 flagged images, but review all 120.
4. Decide on the six suggested swaps.

The 360-pair dataset has not been started. It waits for approval.
