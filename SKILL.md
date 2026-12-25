---
name: samia-shorts
description: Edit Yousif Idris's raw recordings into polished vertical shorts for TikTok, Reels and YouTube Shorts, in Arabic, English or bilingual. Use for a new raw take, a revision of an existing short, or a request to match his approved shorts style. Not for podcasts, long YouTube videos or publishing.
---

# Samia Shorts

Turn a raw recording into a finished short in Yousif's approved style. A raw file and "edit this" is a complete request. A specific brief for the job always wins over the defaults here.

Keep his meaning, voice and dialect. The short must make sense with the sound off.

## Read first

- [references/triple-hook.md](references/triple-hook.md): how the opening works. Read it for every short.
- [references/editorial-decisions.md](references/editorial-decisions.md): choosing visuals, retakes, Arabic text and review.
- [references/kallaway-method.md](references/kallaway-method.md): only when the job asks for Style 4 or Kallaway.

## Rules that never bend

- **No music.** Voice plus quiet, purposeful sound effects.
- **The first frame is never his plain face.** Open on a frame that shows the topic.
- **Never crop him out.** Keep his hat, chin and gestures in frame.
- **No fake evidence.** Use real screens, official launch demos, docs and official logos. Never draw an approximate logo or simulate a result.
- **Captions are his exact words.** Never paraphrase or change his dialect. Translations are short and match the meaning of the clause.
- **Captions never repeat as graphics.** The visual adds something the words do not.
- **No decoration.** No floating stars, colourful squares, corner ornaments, series labels or face circles over full-screen footage.
- **Do not publish, schedule or spend money** as part of an edit.

## The current look

The current default is called **V4 Cream**.

- **Layout:** Yousif sits in a lower window with his head breaking the top edge. Above him, one object builds and changes as he speaks. Add short full-frame beats of his face for reactions and personal points.
- **Background:** warm cream paper with a faint fixed grid and broad, slowly shifting light.
- **Colour:** dark navy ink, cobalt emphasis and a yellow underline. One focal colour per frame. Keep a screenshot's own branding intact.
- **Headline:** bold upright Manrope on both lines. No red glow, and no italic second line.
- **Captions:** one spoken word and one translated word on screen at a time. Thmanyah Sans for Arabic, Manrope for Latin text and numbers.
- **Spacing:** keep graphics, his hairline and text clear of each other, and clear of the platform buttons.

Every short also gets the finish that he approved on 22 December 2026: professional animated icons, smooth transitions, enlarged readable prompts, authentic product demos and bilingual captions.

## Edit a raw take

1. **Protect the source.** Work on a copy in a new job folder. Check rotation, size, frame rate and audio.
2. **Transcribe with word timestamps**, then read the whole transcript and watch the footage. The transcript can miss retakes.
3. **Choose the takes.** Yousif counts down ("three, two, one") and claps before a better attempt. The later complete attempt normally replaces the one before it. Compare both, and keep any point that appears in only one.
4. **Cut.** Remove abandoned starts, countdowns, claps and dead air. Keep deliberate pauses, his humour, the qualification and the final question. Keep his natural speed. Save one edit decision list, and derive the picture, audio and captions from it.
5. **Fix the opening.** By 0.5 seconds, a muted viewer can name the topic. In the first three seconds, something real changes on screen.
6. **Plan the beats.** For each phrase, write what the viewer sees and where that visual comes from. Pin each visual to his words, not to a timestamp. If a visual adds nothing, keep his face.
7. **Collect real footage** before designing graphics, and note the source of each item.
8. **Build.** Land each cut, click, zoom or result on the word that describes it. A meaningful change every 0.7 to 1.2 seconds is a starting point, not a quota. Hold longer when the viewer needs to read.
9. **Make one frame worth saving**, such as the exact prompt, setting or comparison, large and steady.
10. **Earn the close.** Come back to his face for the personal point, then show the actual next step. Hold through his last syllable.

If he asks for a script instead, write one natural take with a triple hook. Put a fact-check table under it with these columns: claim, verdict, source opened. Cut any claim that you cannot verify.

## Arabic text

- Use joined letters and right-to-left direction, with no letter spacing.
- Keep each run of English words together as one left-to-right unit, so that names such as "Claude Code" do not flip.
- Write «الذكاء الاصطناعي» in a sentence, or "AI" in Latin letters when it stands alone. Never spell the letters out in Arabic.
- Check every mixed line on a rendered frame, not only in the code.

## Render

Use the editor or renderer that suits the job. For Remotion projects, check still frames of every beat before a full render. Then run these commands from the Remotion project folder, using your composition's name in place of `MyShort`:

```sh
node ~/.claude/skills/samia-shorts/scripts/render.mjs MyShort all     # full picture, no sound
node ~/.claude/skills/samia-shorts/scripts/render.mjs MyShort 36.4    # only the 5 seconds around 36.4
```

If you cut him out of his background, encode the cutout in TV colour range (`scale=in_range=full:out_range=tv`, `-color_range tv`). Otherwise a dark line crosses his hair at the window edge.

Deliver 1080×1920, 30 fps, H.264 yuv420p Rec.709, AAC stereo 48 kHz, faststart. Aim for -14.5 LUFS with a true peak at or below -1.5 dBTP. Keep the file under 100 MB.

## Check before you deliver

```sh
python3 ~/.claude/skills/samia-shorts/scripts/review.py final.mp4 review-01 --at 1.0 --at 12.5
```

This runs the technical checks in `scripts/qa.py` and saves contact sheets. Pass a new folder name each time. Use `--at` for moments that you want to see frame by frame. A pass does not mean that the short is good, so check these yourself:

- The first frame shows the topic, and the claim is clear by three seconds with the sound off.
- His head, hat and hands are never cut off, and no line or halo shows around the cutout.
- Every caption matches what he says, and the Arabic is joined and in order.
- Each planned visual appears on its word.
- Speech is clean across every cut, and the last sentence is complete.
- Everything is readable at phone size.

`scripts/build_receipt.py` is optional. It catches a final file that was built from old inputs.

Deliver one clearly named, versioned MP4 with a cover frame, an SRT file and the review folder. Say what you could not check. Never overwrite an earlier version.
