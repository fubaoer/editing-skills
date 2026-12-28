# Delivery Stages

## Stage 1: Rough-Cut Review

Deliver:

- no-subtitle rough-cut MP4
- confirmed execution script
- source-range plan
- reverse transcript
- rough-cut report

Do not create a Jianying project in this stage.

If the review identifies swallowed syllables or bad cut points:

1. keep the current complete rough cut unchanged
2. identify the smallest safe 20–30 second render atom, preferring real pauses
   and using an exact word-boundary cache split only when necessary
3. render only the changed atom or atoms
4. run targeted clip checks
5. obtain user approval for those clips
6. rerender the complete program while reusing unchanged atoms from the cache
7. run full reverse verification once the correction set is stable

## Stage 2: Approved Baseline

After the user approves the complete rough cut and every correction clip:

- retain the approved MP4 unchanged
- record its path and SHA-256 checksum
- copy it to an explicit baseline name such as `approved_rough_cut.mp4`
- never overwrite this baseline during the fine pass

## Stage 3: Fine Cut

- input is the approved rough-cut MP4
- analyze pauses from the approved file
- change only pauses and breaths
- do not reselect story content or re-map the raw source
- if a word-level source repair is needed, stop and report the affected section
  instead of silently rebuilding the whole edit
- verify the fine-cut result against the approved transcript manifest

## Stage 4: Jianying Delivery

Only after the fine cut is approved:

- create a clean Jianying project
- use the fine-cut result as the media source
- one video track and no text/subtitle tracks
- verify media path, dimensions, frame rate, duration, and track count
- keep the source video, client document, approved rough cut, fine-cut MP4,
  transcript, plan, and report
