# samia-shorts

A Claude Code skill for editing Yousif's raw recordings into vertical shorts in the Samia Systems style.

## Install

You need Claude Code, Python 3.11 or later, and ffmpeg. You need Node.js only for Remotion projects.

```bash
git clone https://github.com/samiasystems-afk/samia-shorts ~/.claude/skills/samia-shorts
```

Restart Claude Code. To get the latest rules before an edit, run:

```bash
git -C ~/.claude/skills/samia-shorts pull
```

## Use

Open Claude Code in the folder that holds the raw video, and say:

> Use the samia-shorts skill to edit this video.

## What's inside

- `SKILL.md`: the style, the editing steps and the final checks. Start here.
- `references/`: the hook method, editing decisions, and the optional Kallaway style.
- `scripts/`: fast partial renders, technical checks and contact sheets.

Footage, project templates, logos and fonts are not included. The style uses Manrope and Thmanyah Sans, so install both before you edit.
