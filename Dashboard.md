# Build Rawcut Studio — A Local Browser-Based Video Production Dashboard

I want you to extend my existing Rawcut project into a professional,
local-first, browser-based video production management system.

The dashboard should work as a visual CMS for my entire video
production workflow.

I will continue giving creative instructions, discussing editing
decisions and interacting with AI through Claude Code or Codex.

The browser dashboard will be my visual workspace for managing
projects, media, references, rendered videos, versions, assets,
feedback, learning and production status.

Do not build an AI chatbot inside the dashboard.

## 1. Understand the existing project first

Before implementation:

- Read CLAUDE.md, SKILL.md, README.md and BUILD_STATUS.md.
- Inspect the existing Python CLI and workspace architecture.
- Understand the existing project folder structure.
- Inspect the review server and browser review implementation.
- Understand version management, rendering, asset ingestion,
  feedback storage and the learning system.
- Identify existing functionality that can be reused.
- Check existing dependencies and development conventions.

Preserve all existing functionality.

The dashboard must operate on the same workspace, projects,
files, metadata and learning records already used by Rawcut.

Avoid creating a separate source of truth.

## 2. Launch experience

I want to open my dashboard by typing one command in the terminal:

    preview

This should work from the Rawcut project directory and its
subdirectories.

Expected behaviour:

1. Detect the existing Rawcut installation and workspace.
2. Start the local dashboard server.
3. Automatically open the dashboard in my default browser.
4. Show all existing projects.
5. If the server is already running, reuse it and open the
   existing dashboard.
6. Avoid starting duplicate servers.
7. Display the local dashboard URL in the terminal.
8. Handle occupied ports gracefully.

Also support:

    preview Defilade
    preview Race_Condition
    preview --port 8787
    preview --stop
    preview --status

When a project name is provided, open that project's dashboard.

Provide a compatible backend CLI command such as:

    rawcut/bin/rawcut dashboard

Implement a lightweight launcher for macOS and zsh.

If a one-time shell integration is required to make the bare
`preview` command work, provide a safe, idempotent setup mechanism.
Do not overwrite existing shell configuration or conflicting commands.

The dashboard should require no separate daily setup, npm commands,
manual server management or repeated dependency installation.

## 3. Design direction

Create a polished, premium, dark-mode-first creative production
application.

Take inspiration from the usability of:

- Frame.io
- DaVinci Resolve
- Linear
- Raycast
- Professional digital asset management systems

Create an original Rawcut visual identity.

Design requirements:

- Premium charcoal and near-black backgrounds.
- Subtle borders and restrained shadows.
- Carefully selected lime or electric green accent.
- Clear typography and strong visual hierarchy.
- Large video previews.
- Beautiful thumbnail cards.
- Professional icons.
- Smooth, purposeful interactions.
- Responsive layouts.
- Collapsible sidebar.
- Keyboard shortcuts.
- Context menus.
- Useful loading states.
- Empty states with actionable instructions.
- Toast notifications.
- Accessible contrast and keyboard navigation.

Avoid excessive gradients, random decorative elements, oversized
marketing sections and generic admin dashboard templates.

This is a production tool that I will use every day.

## 4. Dashboard navigation

Create a sidebar with the following sections:

- Home
- Projects
- Media Library
- References
- Assets
- Review & Feedback
- Exports
- Learning
- Analytics
- Settings

Include:

- Global search
- Recently opened projects
- Active render and processing status
- Workspace connection indicator
- Storage information
- Command palette using Cmd + K

All functional buttons must perform real actions.

## 5. Home dashboard

Show a useful overview of my actual workspace.

Include:

- Recent projects with video thumbnails.
- Continue working section.
- Total projects.
- Total rendered videos.
- Projects awaiting review.
- Unresolved feedback.
- Recently uploaded footage.
- Recent exports.
- Active processing jobs.
- Workspace storage usage.
- Recent activity.

Provide quick actions:

- Create project
- Upload footage
- Upload reference
- Add assets
- Open latest preview
- Open workspace in Finder

Use actual workspace data.

Do not populate the application with fake production metrics or
hardcoded demonstration projects.

## 6. Project management

Allow me to:

- Create a new project.
- Browse existing projects.
- Search projects.
- Sort by name, creation date and last activity.
- Pin favourite projects.
- Archive and restore projects safely.
- Open the project folder in Finder.
- Add project descriptions and personal notes.
- View project status.
- View project metadata.
- See unresolved comments.
- See the latest rendered version.
- Switch between grid and list views.

Project cards should display:

- Project thumbnail
- Project name
- Latest version
- Duration
- Resolution
- Last modified date
- Review status
- Unresolved feedback count

Do not rename or relocate existing project directories in ways
that break stored paths or version history.

## 7. Individual project workspace

Every project should have its own dedicated page.

Include these tabs:

1. Overview
2. Footage
3. References
4. Assets
5. Preview & Review
6. Versions
7. Feedback
8. Exports
9. Project Notes
10. Activity

The project overview should display the latest preview, production
status, project settings, media counts, recent changes and
outstanding feedback.

Allow editing supported project metadata, including:

- Project title
- Description
- Target platform
- Aspect ratio
- Target duration
- Language
- Brand
- Audience
- Caption preferences
- Editing preferences

Use the existing Rawcut configuration and intake mechanisms.

## 8. Direct browser-based uploads

This is a critical feature.

I want to drag and drop files directly into the browser, and Rawcut
should automatically place those files into their correct existing
workspace locations.

Inspect the actual workspace architecture before implementing.

Expected mapping:

- Raw footage → 01_RAW_CLIPS/<Project>/
- Reference videos → 02_REFERENCES/<Project>/
- Project assets → 03_MISC_ASSETS/<Project>/
- Shared music → existing shared music directory
- Shared SFX → existing shared SFX directory
- Shared stock → existing shared stock directory

Use the existing Workspace path helpers as the authority for all
destinations.

Support:

- Drag and drop.
- File picker.
- Multiple files.
- Folder uploads.
- Large video files.
- Per-file upload progress.
- Upload queue.
- Retry failed uploads.
- Cancel uploads.
- Duplicate detection using content hashes.
- Filename conflict handling.
- Unicode filenames.
- Thumbnail generation.
- Automatic media probing.
- Automatic ingestion and inventory refresh.
- Upload completion notifications.

Stream large uploads to disk.

Never load entire multi-gigabyte videos into browser or backend
memory.

Write incomplete uploads to temporary files and move them into
their final location only after validation.

Never silently overwrite existing media.

When uploaded files are successfully processed, they should
immediately become available to the existing Rawcut editing workflow.

## 9. Reference video management

Create a dedicated reference library.

I should be able to:

- Upload reference videos directly.
- Watch reference videos in the browser.
- Add reference titles.
- Add tags and descriptions.
- Add timestamped reference notes.
- Mark favourite references.
- Organize references by project.
- Maintain global references where supported.
- Select a reference for a particular project.
- View reference analysis results.
- Trigger existing reference analysis tools.
- Compare a reference against my rendered video.

Allow me to annotate why I like a particular reference.

Examples:

- Typography
- Transition style
- Colour treatment
- Pacing
- Hook
- B-roll selection
- Sound design
- Motion graphics
- Storytelling

Store these observations in a format that Claude and Codex can
retrieve through Rawcut's existing project context.

Reference videos must remain separate from editable source footage.
Uploading a reference must never automatically authorize its reuse
in a final video.

## 10. Media library

Build a professional media browser.

Features:

- Grid view
- List view
- Filmstrip view
- Thumbnail previews
- Hover scrubbing where supported
- Video playback
- Audio playback
- Image lightbox
- Fullscreen preview
- Metadata inspector
- Multi-select
- Drag and drop
- Sorting and filters
- Tags and favourites
- Duplicate indicators
- Missing file indicators
- Used and unused media indicators

Display relevant metadata:

- Filename
- File size
- Duration
- Resolution
- Frame rate
- Codec
- Orientation
- Audio channels
- Asset type
- Workspace path
- Usage across project versions
- Analysis status
- License information

Integrate existing local CLIP semantic search.

I should be able to search:

    person working on laptop
    busy city street at night
    frustrated employee
    rain falling on window

Return matching local footage with thumbnails and relevant
timestamps.

Keep local semantic search offline.

## 11. Advanced video preview and review

This is the most important screen of the application.

Redesign the existing review page into a professional video
review experience.

Layout:

- Large central video player.
- Collapsible left panel for projects and versions.
- Right panel for comments and review notes.
- Bottom timeline with thumbnails, markers and controls.
- Top toolbar with version selector and review actions.

Video player controls:

- Play and pause.
- Click-to-seek.
- Frame-by-frame navigation.
- Previous and next frame.
- Jump forward and backward.
- Playback speed from 0.25x to 2x.
- Volume and mute.
- Fullscreen.
- Theatre mode.
- Loop playback.
- Loop selected range.
- Current timestamp.
- Total duration.
- Frame number.
- Playback quality selection where available.
- Original and proxy playback where supported.

Timeline features:

- Video thumbnail filmstrip.
- Audio waveform.
- Comment markers.
- QC issue markers.
- Zoom in and out.
- Precise scrubbing.
- Hover timestamp preview.
- Selected time ranges.
- Scene and chapter markers where available.

Maintain smooth playback and efficient seeking for large videos.

Use proper HTTP byte-range streaming.

Support browser-incompatible source formats through cached,
browser-compatible preview proxies generated with FFmpeg.

Never modify original media to create browser previews.

## 12. Complete review notes management

The existing review page allows adding comments but does not
provide complete management.

Implement full CRUD functionality.

I must be able to:

- Create a comment.
- View comments.
- Edit a comment.
- Delete a comment.
- Undo accidental deletion.
- Resolve a comment.
- Reopen a resolved comment.
- Reply to a comment.
- Add a comment at an exact timestamp.
- Add a comment covering a time range.
- Add a general comment without a timestamp.
- Click a comment to jump to the relevant moment.
- Pin important comments.
- Filter comments.
- Search comments.
- Sort comments by timestamp or creation date.
- Copy feedback as text or Markdown.

Every comment should support:

- Unique ID
- Project
- Version
- Render identity
- Timestamp or time range
- Comment text
- Created date
- Last edited date
- Status
- Priority
- Category
- Replies
- Associated learning proposal
- Edit history

Comment categories:

- General
- Typography
- Animation
- Pacing
- Audio
- Music
- Sound effects
- B-roll
- Colour
- Captions
- Transitions
- VFX
- Technical issue

Priorities:

- Low
- Normal
- High
- Critical

Support Hinglish, Hindi and English comments.

Do not lose existing feedback records.

Implement backward-compatible migration or an event-based storage
approach for existing feedback.jsonl records.

## 13. Visual annotations

Allow me to pause a video and draw directly over the current frame.

Support:

- Freehand drawing
- Arrows
- Rectangles
- Circles
- Text labels
- Highlighting
- Colour selection
- Undo and redo
- Clear annotations

Attach annotations to individual review comments and timestamps.

Store annotation coordinates relative to the displayed video frame
so they remain accurate when the player changes size.

Claude and Codex should be able to access an annotated frame image
when processing feedback.

## 14. Automatic version discovery

Every newly rendered version must automatically appear in the
dashboard.

I should not need to restart the dashboard or manually register
a version.

Read existing Rawcut version records and output directories.

Show all available versions, including:

- v001
- v002
- v003
- Preview renders
- Full-quality renders
- Approved versions
- Final exports

Each version card should display:

- Thumbnail
- Version number
- Creation date
- Duration
- Resolution
- Quality
- File size
- Parent version
- Revision instructions
- Approval status
- QC status
- Comment count
- Unresolved comments

Allow me to:

- Switch versions instantly.
- Watch previous versions.
- View comments specific to a version.
- Download or reveal a version in Finder.
- View the revision history.
- View what changed between versions.
- Select two versions for comparison.

Use filesystem watching, server-sent events or reliable background
refresh to detect changes made externally by Claude, Codex or
the Rawcut CLI.

Do not show incomplete renders as ready for playback.

Preserve historical versions and existing approval locks.

## 15. Side-by-side version comparison

Implement an advanced comparison mode.

Allow comparing:

- Version A vs Version B.
- Reference video vs current render.
- Previous render vs latest revision.

Comparison options:

- Side-by-side playback.
- Synchronized play and pause.
- Linked seeking.
- Independent seeking.
- Before and after wipe slider.
- Toggle between versions.
- Select which video's audio plays.
- Display duration differences.
- Display changes from Rawcut's existing timeline diff system.

Handle different durations safely.

Allow comparison alignment using a user-selected timestamp offset.

## 16. Feedback handoff to Claude and Codex

I will continue using Claude Code and Codex for creative instructions.

The dashboard must make feedback easily available to both.

Add a button:

    Prepare Revision Brief

This should generate a structured revision brief containing:

- Project name.
- Current version.
- Source render.
- Unresolved comments.
- Timestamps.
- Time ranges.
- Categories.
- Priorities.
- Annotation image paths.
- General project notes.
- Relevant reference notes.
- Instructions to preserve unaffected sections.

Example output:

    Project: Defilade
    Source version: v004

    00:03.20 — High — Typography
    Increase the heading size.

    00:08.10–00:11.50 — Normal — Animation
    Make the animation smoother.

    00:15.00 — High — Audio
    Reduce background music under the voice.

    Preserve all unaffected sections.

Save a machine-readable JSON file and a human-readable Markdown file
inside the appropriate project state directory.

Add:

- Copy revision brief.
- Open revision brief.
- Mark feedback as ready for revision.
- Show pending revision status.

Update Rawcut's context command and skill instructions so that
when I tell Claude or Codex:

    Review feedback ke according video revise karo.

It can automatically discover the latest pending revision brief,
read the relevant feedback and prepare the next revision.

Do not automatically invoke external AI services.

Do not automatically run paid generation or publish anything.

Do not mark feedback resolved simply because a new version exists.

## 17. Learning system integration

Connect the dashboard to the existing learning system.

Create a Learning page where I can inspect:

- Proposed rules.
- Approved preferences.
- Rejected rules.
- Retired rules.
- Rules requiring review.
- Learning evidence.
- Counterexamples.
- Rule confidence.
- Application counts.
- Approval and revision rates.
- Applicable project and user scopes.
- Measurable QC checks.

Allow me to:

- Approve a proposed rule.
- Edit a rule.
- Reject a proposal.
- Retire a rule.
- Change the rule's scope.
- Review its source feedback.
- View associated projects.
- Roll back supported changes.

Critical consistency requirements:

- Creating a comment should create or update a learning proposal.
- Editing a comment must update its associated learning evidence.
- Deleting a comment must retract its active evidence.
- Restoring a comment must restore its evidence.
- Avoid duplicate proposals and double-counted evidence.
- Preserve historical audit records.
- Do not silently modify previously approved rules when their
  source comment changes.
- Flag affected approved rules for review where appropriate.

Keep manual approval in control of permanent learning decisions.

## 18. Asset management

Create a dedicated assets page for:

- Music
- Sound effects
- Images
- Stock footage
- Logos
- Graphics
- Fonts
- Overlays
- Generated assets
- VFX outputs

Include:

- Upload
- Preview
- Audio audition
- Waveforms
- Search
- Filters
- Tags
- Favourites
- License metadata
- Attribution requirements
- Source provider
- Asset usage
- Reveal in Finder

Integrate existing providers and libraries:

- Pixabay
- Pexels
- Local semantic search
- Licensed audio library
- Existing synthesized sound library

Show clear connection status when API credentials are missing.

Do not expose API keys in browser responses, logs or frontend code.

## 19. Quality control dashboard

Visualize existing Rawcut QC reports.

Show:

- Overall technical pass or failure.
- Critical errors.
- Major issues.
- Minor issues.
- Warnings.
- Skipped checks.
- Empty-frame detections.
- Typography readability.
- Caption reading speed.
- Audio loudness.
- True peak.
- Silence detection.
- Black frames.
- Frozen frames.
- Text collisions.
- Safe-area violations.
- Licensing issues.
- Learned-rule checks.

Where a QC issue has a timestamp or time range, allow clicking
the issue to jump to that moment in the video.

Provide a visual QC timeline.

Allow adding a review comment directly from a QC issue.

Distinguish measured defects from subjective creative judgments.

## 20. Render and processing monitor

Display real processing activity from existing Rawcut operations.

Include:

- Rendering
- Media ingestion
- Transcription
- Analysis
- Proxy generation
- Thumbnail generation
- Reference analysis
- Denoising
- Export
- QC checks

Show:

- Job name
- Project
- Current stage
- Progress where measurable
- Elapsed time
- Estimated time remaining where reliable
- Errors
- Completion status
- Relevant logs

Integrate with jobs started externally through the existing CLI.

Do not fabricate progress percentages.

Provide safe cancellation only for jobs the dashboard can
reliably control.

## 21. Export management

Show all final deliverables in one place.

Include existing supported exports:

- Final videos
- Preview videos
- SRT subtitles
- VTT subtitles
- OTIO timelines
- EDL files
- Transparent graphics layers
- License manifests
- Credits
- QC reports

Allow previewing, downloading, copying paths and revealing files
in Finder.

Include an explicit approval workflow using existing Rawcut
approval safeguards.

Never automatically approve, deliver or publish a project.

## 22. Analytics

Integrate the existing Instagram and YouTube analytics functionality.

Show:

- Published videos.
- Views.
- Likes.
- Comments.
- Shares and saves where available.
- Performance history.
- Median views by theme.
- Performance by applied editing rules.
- Comparisons across projects.
- Platform-specific performance.

Allow manual performance entry and explicit API refresh.

Display meaningful sample sizes and data limitations.

Never present correlation as proof that an editing decision
caused additional views.

## 23. Settings

Provide a settings page with:

- Current workspace path
- Workspace health
- Existing Rawcut installation status
- FFmpeg status
- Python environment status
- Remotion status
- DeepFilterNet status
- CLIP status
- Human segmentation model status
- Optional API connection status
- Default project preferences
- Theme preferences
- Proxy quality settings
- Thumbnail settings
- Cache size
- Safe cache cleanup
- Dashboard port
- Keyboard shortcut reference

Reuse the existing Rawcut doctor functionality.

Settings must persist across dashboard restarts.

## 24. Technical architecture

Choose an architecture that fits the existing Rawcut project.

Preferred approach:

Backend:
- Python
- FastAPI or an equivalent maintainable local HTTP server
- Existing Rawcut Python modules
- Existing FFmpeg and FFprobe integrations
- Background workers for expensive operations
- Server-Sent Events or WebSockets for live updates

Frontend:
- React
- TypeScript
- Vite
- Tailwind CSS or an equivalent design system
- Lucide icons
- Appropriate video playback and waveform tooling

Use the existing project conventions wherever practical.

Build and bundle the frontend for normal usage.

The user should never need to start a separate frontend development
server during regular use.

Serve the production frontend and API through one local server.

Keep the core workflow functional without an internet connection.

Use local assets, fonts and icons.

Avoid unnecessary third-party cloud dependencies.

## 25. Data integrity and security

This application will have access to my original footage.

Implement strong safeguards:

- Bind to localhost by default.
- Validate Host and Origin headers.
- Protect write endpoints against unauthorized cross-origin requests.
- Validate all workspace paths.
- Prevent path traversal and symlink escapes.
- Restrict uploads to approved workspace directories.
- Never execute shell commands supplied by browser input.
- Use structured subprocess arguments.
- Validate uploaded media.
- Protect existing files from silent overwrites.
- Use atomic metadata writes.
- Implement safe concurrency for CLI and dashboard operations.
- Preserve existing approval locks.
- Keep API secrets server-side.
- Sanitize user-supplied text.
- Do not expose arbitrary filesystem access.
- Never modify original footage during preview or proxy creation.

Use soft deletion and recovery for supported destructive operations.

Before deleting media, identify references from existing timelines
and project versions.

Never permanently delete original media without explicit user
confirmation.

## 26. Performance

Optimize for my MacBook and large local video projects.

Requirements:

- Lazy-loaded thumbnails.
- Virtualized large media lists where necessary.
- Cached metadata.
- Cached thumbnails and waveforms.
- HTTP range streaming.
- Background proxy generation.
- Incremental workspace scanning.
- Efficient file change detection.
- Limited background processing concurrency.
- Responsive controls during rendering.
- No unnecessary repeated media decoding.
- No full workspace scan on every browser interaction.
- Graceful handling of unavailable external drives.
- Cache invalidation when source media changes.

## 27. Keyboard shortcuts

Implement useful shortcuts:

Space       Play / Pause
J           Reverse playback where supported
K           Pause
L           Forward playback
Left/Right  Previous / Next frame
Shift+Arrow Jump backward / forward
C           Add timestamped comment
I           Set range start
O           Set range end
F           Fullscreen
M           Mute
Escape      Close active panel or modal
Cmd + K     Command palette
Cmd + Enter Submit comment
?           Keyboard shortcuts

Disable playback shortcuts while typing in input fields.

## 28. Testing and verification

Do not consider this task complete based only on successful
compilation.

Implement automated tests covering:

- Existing Rawcut regression tests.
- Dashboard API endpoints.
- Project listing and discovery.
- Upload routing.
- Large file streaming.
- Duplicate uploads.
- Invalid uploads.
- Path safety.
- Video range requests.
- Proxy generation.
- Comment creation.
- Comment editing.
- Comment deletion and restoration.
- Comment resolution.
- Learning evidence synchronization.
- Version discovery.
- External render discovery.
- Annotation persistence.
- Revision brief generation.
- Workspace changes.
- Server startup and shutdown.
- Existing server reuse.
- Browser launch.
- Data persistence after restart.

Use browser-based end-to-end testing where available.

Visually inspect the actual dashboard at desktop and smaller
screen sizes.

Test with isolated fixture projects and synthetic media before
testing against my existing workspace.

Do not alter my existing projects just to run tests.

Check for:

- Broken buttons
- Console errors
- Missing assets
- Layout overflow
- Incorrect playback
- Broken seeking
- Incorrect timestamps
- Stale data
- Duplicate comments
- Lost feedback
- Unexpected file modifications
- Memory and performance problems

Fix issues discovered during testing.

## 29. Documentation and skill integration

Update relevant existing documentation:

- README.md
- SKILL.md
- BUILD_STATUS.md
- CLI help
- Review workflow
- Editing workflow
- Learning workflow
- Setup instructions

Document:

- How to launch using preview.
- How to upload raw footage.
- How to upload references.
- How to review multiple versions.
- How to edit and delete feedback.
- How to prepare revision briefs.
- How Claude and Codex should retrieve feedback.
- How to manage assets.
- How to stop the dashboard.
- Known limitations.
- Optional dependencies.

Ensure existing command-line workflows remain supported.

## 30. Implementation order

Work through the following phases in sequence:

Phase 1:
Inspect the repository, understand existing systems and establish
the dashboard backend, frontend and launcher.

Phase 2:
Implement project discovery, project management, media uploads,
references and asset management.

Phase 3:
Implement advanced video playback, review comments, annotations
and version management.

Phase 4:
Implement comparison mode, revision briefs and learning integration.

Phase 5:
Implement QC visualization, processing monitor, exports,
analytics and settings.

Phase 6:
Polish the interface, optimize performance, test all workflows
and update documentation.

Continue through all phases autonomously.

Do not stop after scaffolding, design mockups, planning or the
first working version.

Do not replace requested functionality with placeholder buttons
or simulated backend operations.

If a feature is genuinely blocked by an unavailable dependency
or external service, document the blocker, complete independent
work and report exactly what remains unverified.

## 31. Definition of done

I should be able to:

1. Open my Rawcut project terminal.
2. Type `preview`.
3. Have Rawcut Studio open automatically in my browser.
4. See all my existing projects.
5. Create a new project.
6. Upload raw footage and reference videos.
7. Have those files automatically placed in the correct folders.
8. Give creative instructions through Claude Code or Codex.
9. See newly rendered versions appear automatically.
10. Watch every available version.
11. Compare versions side by side.
12. Add timestamped comments and visual annotations.
13. Edit, delete, restore and resolve comments.
14. Prepare a revision brief.
15. Ask Claude or Codex to revise using dashboard feedback.
16. See the new version appear without restarting the dashboard.
17. Review quality checks.
18. Inspect learned preferences.
19. Manage final exports.
20. Close and reopen the dashboard without losing any data.

The completed dashboard must feel like a cohesive, professional
desktop-grade creative production application running locally
inside my browser.

At the end, provide:

- Summary of implemented functionality.
- Architecture overview.
- Exact launch command.
- Any one-time installation steps.
- Test results.
- Screenshots of the completed interface where available.
- Known limitations.
- Ready-to-paste commit message.

Do not push changes to GitHub.

Begin by inspecting the existing repository and then proceed
with the complete implementation.

## Permanent Product Integration

Rawcut Studio must become the permanent, first-class visual
interface of Rawcut.

Treat it as a core product feature, not a temporary development
server, standalone experiment or disposable review page.

- Include dashboard installation in the existing setup.sh.
- Include dashboard health checks in rawcut doctor.
- Maintain compatibility with future Rawcut updates.
- Keep all dashboard source code within the repository.
- Preserve user data across upgrades and reinstallations.
- Automatically discover existing and future projects.
- Make preview the standard command for opening Rawcut Studio.
- Update SKILL.md so Claude understands that the dashboard is
  the primary visual interface for project management and review.
- Ensure all dashboard functionality remains available across
  terminal sessions, browser restarts and computer restarts.
- Never require manual frontend compilation during normal usage.
- Keep existing CLI commands fully functional.