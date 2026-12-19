# rawcut-skill

A Claude skill + local engine that turns raw footage, references and one-line briefs into finished,
reviewed videos — and remembers what you liked.

```
rawcut-skill/
├── rawcut/                     the installable skill (SKILL.md, workflows, modules, engine, tests)
├── Video_Editing_Workspace/    your studio: drop media into the four folders
├── samples/                    real outputs rendered during the build (synthetic test media)
├── install.sh                  symlink the skill into ~/.claude/skills/rawcut
├── BUILD_STATUS.md             what is implemented, tested, partial or blocked — with evidence
├── Claude_Video_Editing_Skill_Master_Prompt.md   the specification
└── sample-video-editors-skills.md                 short-form strategist knowledge (folded into modules/)
```

Quick start
```bash
brew install ffmpeg-full fribidi && cd rawcut && ./setup.sh && cd .. && ./install.sh
# put footage in Video_Editing_Workspace/01_RAW_CLIPS/Project_A/, then ask Claude:
#   "Make a premium 30-second reel from Project_A. Hindi captions, clean typography."
```
See [setup](rawcut/README.md), the [review and production guide](rawcut/workflows/studio.md) and [test status](BUILD_STATUS.md).
