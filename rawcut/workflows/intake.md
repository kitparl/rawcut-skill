# Intake — understand the job before touching media

1. **Resolve the project.** `$R list-projects`. Match the user's words to exactly one folder (the engine
   matches case/space-insensitively and refuses ambiguity). New project → `$R new-project NAME`. Never mix
   assets from two projects; shared libraries (`03_MISC_ASSETS/Music`, `SFX`, `Fonts`, `Logos`…) are fine.
2. **Ingest + intake.** `$R ingest -p P` then `$R intake -p P --request "<the user's instruction verbatim>"`.
   Open `.studio/projects/P/intake.yaml` and fill the empty fields from the request, `brief.md`, an optional
   `01_RAW_CLIPS/P/project.yaml`, brand assets and confirmed preferences.
   Precedence: **current request > project brief > approved brand rules > confirmed user preferences > defaults.**
3. **Fill these fields** (write `null` if genuinely unknown, then choose a default and list it under `assumptions`):
   objective · audience · platform · genre · brand · target_duration · aspect · language (speech) · captions
   (language, burned-in?) · tone · mode · quality · must_include · must_avoid · exact_text (names, numbers,
   claims that must be verbatim) · permissions.
4. **Defaults when silent:** platform from aspect (9:16 → instagram_reels), quality `premium`, captions ON for
   short-form with speech, music only if a licensed track exists, loudness −14 LUFS / −1 dBTP (a starting point,
   not a platform rule), type system chosen from tone (see `modules/typography-and-layout.md#choosing`).
5. **Ask only when** the answer changes the deliverable materially and cannot be inferred (e.g. two very
   different concepts are equally plausible and the user is in DIRECTED mode), or there is a rights, cost,
   privacy or destructive-operation risk (unlicensed music, paid generation, uploading footage, overwriting).
   Otherwise decide, record the assumption, proceed.
6. **Knowledge.** `$R context -p P` lists approved learned rules for this scope. Use them unless the current
   request contradicts them (current request wins; note the conflict for the learning step).

Conflicts involving rights or safety are resolved, never silently overridden.
