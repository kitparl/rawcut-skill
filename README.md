# rawcut-skill

## Rawcut Studio

Run `preview` from this repository or any subdirectory to open your local workspace. Use
`preview Defilade` to jump to a project, `preview --status` to print the session URL and
`preview --stop` to stop it. New macOS setups install the launcher. Existing installations can run
`sh rawcut/scripts/install-preview.sh` once. The direct command is `rawcut/bin/rawcut dashboard`.

[Studio guide](rawcut/workflows/dashboard.md) covers imports, version comparison, annotations, revision
briefs, learning, exports, keyboard controls, settings and limitations. Your media and state stay in the
existing workspace. The browser runs the bundled UI with no separate frontend process.

## Engine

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

## License

The code is [MIT](LICENSE) licensed. Third-party parts keep their own terms:

- Bundled fonts, sounds, icons and map data: [asset licenses](rawcut/assets/LICENSES.md). Some music requires attribution.
- [Remotion](https://www.remotion.dev/license) is free for individuals and companies of up to 3 people. Larger companies need a company license.
- Optional models and tools downloaded by `setup.sh` are listed in the same asset licenses file. The local voice tools depend on GPL-3.0 components.
