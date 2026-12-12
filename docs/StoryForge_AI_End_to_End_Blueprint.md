**STORYFORGE AI**

**End-to-End Product  
& Technical Blueprint**

A local-first macOS multi-agent animation studio for original children’s video production

<img src="assets/project-dashboard.svg" alt="Project dashboard mockup" width="100%" />

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><p><strong>Product thesis</strong></p>
<p>A specialist-agent production system where every stage produces versioned, inspectable artifacts; models are selectable by capability; agents can execute in parallel; human approvals control commits; and an independent executive QA agent evaluates both the segments and the final rendered video.</p></th>
</tr>
</thead>
<tbody>
</tbody>
</table>

Version 1.0 \| 12 December 2026 \| Prepared as an implementation-oriented product specification.

# **Document control**

| **Item**              | **Definition**                                                                              |
|-----------------------|---------------------------------------------------------------------------------------------|
| **Product codename**  | StoryForge AI                                                                               |
| **Target platform**   | macOS desktop; local-first; external Gemini API calls for generation                        |
| **Primary workflow**  | Original 3D-style animated stories for children, ages 2–6                                   |
| **Initial output**    | 16:9 landscape, 1080p target, English, 5–10 minutes; MVP validates with a 60-second pilot   |
| **Interaction model** | Human-supervised multi-agent workflow with explicit stage gates                             |
| **Initial provider**  | Google Gemini API; provider adapters designed for future alternatives                       |
| **Document status**   | Proposed product and technical blueprint; mockups are illustrative, not implemented screens |

## **How to use this document**

Use Sections 1–4 for the product vision and stage-by-stage workflow; Sections 5–10 for specialist agents, orchestration, model selection, prompts, change control and final QA; Sections 11–15 for architecture, data, operations, roadmap and acceptance criteria. The sample UI screenshots show intended screen composition and controls, not exact MagicLight screens or a finished application.

## **Contents**

- 1\. Product vision and design principles

- 2\. End-to-end production lifecycle

- 3\. Workspace navigation and global UI

- 4\. Detailed stage-by-stage workflow

- 5\. Specialist agent catalogue

- 6\. Parallel orchestration and dependency graph

- 7\. Model registry and per-agent selection

- 8\. Strict prompts and output contracts

- 9\. Proposal, commit and change propagation

- 10\. Executive Editor, QA and final approval

- 11\. Local-first macOS architecture

- 12\. Data model and artifact storage

- 13\. Reliability, security, cost and observability

- 14\. MVP and delivery roadmap

- 15\. Acceptance criteria and definition of done

- Appendices: schemas, events, examples and references

# **Executive summary**

StoryForge AI is a desktop production studio, not a single prompt-to-video button. It coordinates specialist agents for creative direction, writing, character design, storyboarding, image creation, animation, speech, sound, continuity and final editorial QA. The user remains the creative director and controls what becomes the approved project state.

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><p><strong>Core architecture rule</strong></p>
<p>Agents may work independently and in parallel, but they must not write directly into the authoritative project state. Each agent proposes versioned artifacts. The orchestrator validates, shows the impact, and commits only after the required approval.</p></th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **Product outcomes**

- One repeatable pipeline from an idea to a finished, reviewable MP4 and publishing package.

- Specialist agents with strict responsibilities, versioned prompts, structured inputs and outputs, and scoped tools.

- Model choice per agent, filtered by capability and verified against the connected API surface and account.

- Parallel work wherever dependencies allow, with bounded concurrency, retries and resumable jobs.

- An immutable artifact history and dependency graph so edits do not force unnecessary regeneration.

- Independent quality checks at shot, scene, audio, timeline and final-video levels.

- Local project files, SQLite metadata and local FFmpeg composition; Gemini calls are remote API operations.

## **Non-goals for the first release**

- Replacing professional NLEs such as Final Cut Pro or Premiere Pro in the MVP.

- Training or hosting foundation models locally.

- Unrestricted agent-to-agent chat or autonomous publishing to YouTube.

- A cloud backend, multi-user collaboration or SaaS billing.

- Perfect character identity from one prompt; the product must expose reference assets and review tools because generation can drift.

## **Key product decisions**

| **Decision**       | **Recommendation**                                     | **Reason**                                                                                                                      |
|--------------------|--------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------|
| **Application**    | Tauri 2 + React/TypeScript                             | Native macOS packaging, rich UI, local file access.                                                                             |
| **Runtime**        | Local TypeScript sidecar/service + Tauri Rust commands | Use Google Gen AI SDK and SQLite from a protected local process; native commands handle OS, filesystem and process operations.  |
| **State**          | SQLite + immutable artifact files                      | Transactional metadata and inspectable media files.                                                                             |
| **AI integration** | Google Gen AI SDK; Interactions API first              | Google documents Interactions API as the default interface for new Gemini projects; \`generateContent\` is described as legacy. |
| **Media**          | FFmpeg + ffprobe                                       | Deterministic assembly, encoding and technical validation.                                                                      |
| **Approval**       | Human-approved commits                                 | Prevents silent propagation of creative changes.                                                                                |

# **1. Product vision and design principles**

## **1.1 Product concept**

The application behaves like a small animation production team. Each stage has a dedicated workspace and an expert agent. The system keeps a persistent production graph: the original brief, approved script, character bible, environment bible, scenes, shots, storyboard assets, video clips, audio clips, timeline and final render all have unique IDs and versions.

## **1.2 Core principles**

| **Principle**               | **Required behaviour**                                                                                        |
|-----------------------------|---------------------------------------------------------------------------------------------------------------|
| **Human creative director** | The user can edit, comment, reject, request revisions and approve every important stage.                      |
| **Specialist agents**       | Each agent has a narrow job, a prompt contract, allowed tools and a defined output schema.                    |
| **One source of truth**     | Committed artifacts and approvals are authoritative; drafts never silently replace them.                      |
| **Model independence**      | An agent selects a capability, while the model gateway binds a compatible provider/model.                     |
| **Parallel by dependency**  | Independent tasks run simultaneously; dependent tasks wait for committed inputs.                              |
| **Reproducibility**         | Persist model ID, API surface, prompts, parameters, input artifact versions, output hashes and usage.         |
| **Cost-aware generation**   | Estimate cost before expensive operations and require confirmation when user-defined thresholds are exceeded. |
| **Graceful recovery**       | Jobs survive app restarts; failed or interrupted tasks can resume without losing completed outputs.           |
| **Inspectable media**       | Every image, clip, voice line and render can be opened, compared and traced to its generation.                |
| **No false approvals**      | AI QA is advisory; the user gives final release approval.                                                     |

## **1.3 Target operating assumptions**

- Single-user macOS app initially; local projects and local media library.

- English-language preschool stories are the first target. Add locales through project configuration, not hardcoded prompt text.

- Default episode target: 5–10 minutes; first technical milestone: one 60-second proof-of-pipeline video.

- A typical episode may contain dozens of shots. Each shot is an independent production unit.

- Image and video generation are external API operations; local compute is used for preview, transformations, audio handling and final assembly.

# **2. End-to-end production lifecycle**

The application should represent the full production lifecycle as explicit stages with entry criteria, outputs, validation and exit gates. A stage can be reopened later, but any downstream artifact derived from a changed input must be marked stale until regenerated or explicitly accepted.

| **Stage**                         | **Owner agent(s)**                        | **Primary committed output**                                | **Gate**                        |
|-----------------------------------|-------------------------------------------|-------------------------------------------------------------|---------------------------------|
| **0. Workspace setup**            | User / Model Gateway                      | Provider connections, model registry, global defaults       | Connection and model tests pass |
| **1. Project brief**              | User / Creative Director                  | Project config + creative brief                             | Brief approved                  |
| **2. Story and script**           | Story Architect + Story QA                | Story package + dialogue + scene outline                    | Script approved                 |
| **3. World and characters**       | Character Designer + Environment Designer | Character Bible + environment/prop bible + reference assets | References approved             |
| **4. Storyboard plan**            | Storyboard Director                       | Scene/shot manifest + visual directions                     | Shot plan approved              |
| **5. Visual production**          | Visual Artist                             | Storyboard and production stills with versions              | Shots approved                  |
| **6. Animation**                  | Animation Director                        | Generated video clips per shot                              | Clips pass shot QA              |
| **7. Speech and sound**           | Voice Director + Sound Designer           | Dialogue, narration, music and SFX clips                    | Audio pass approved             |
| **8. Continuity and segment QA**  | Continuity Supervisor + media validators  | Issue reports + accepted segments                           | Critical issues closed          |
| **9. Edit decision and assembly** | Executive Editor + Render Engine          | Timeline/EDL manifest + assembled render                    | Timeline approved               |
| **10. Final QA and export**       | Executive QA + User                       | Final MP4 + subtitles + thumbnail + metadata                | Human release approval          |

<img src="assets/approval-lifecycle.svg" alt="Approval gates across committed production stages" width="100%" />

*Figure 1. Production lifecycle: stage outputs become downstream inputs only after commit.*

## **2.1 Stage-state model**

| **State**       | **Meaning**                                          | **Allowed actions**                       |
|-----------------|------------------------------------------------------|-------------------------------------------|
| **Not started** | Prerequisites not satisfied or stage not opened      | Configure, inspect dependencies           |
| **Ready**       | All required input versions are committed            | Run agent / start stage                   |
| **Queued**      | Task accepted by scheduler                           | Cancel, reprioritise                      |
| **Running**     | Agent or media job executing                         | Inspect, cancel where supported           |
| **Draft**       | Output created but not approved                      | Edit, compare, request revision, approve  |
| **Committed**   | Version accepted as source of truth                  | Use downstream, create new revision       |
| **Stale**       | One or more inputs differ from recorded dependencies | Regenerate or explicitly waive if allowed |
| **Blocked**     | A required dependency failed or was rejected         | Resolve blocker, retry                    |
| **Failed**      | Execution ended unsuccessfully                       | Inspect logs, retry, switch model         |

# **3. Workspace navigation and global UI**

The application should feel like a production workspace, not a chat wrapper. Keep the current project, stage status and generation queue visible across screens.

<img src="assets/project-dashboard.svg" alt="Project dashboard mockup" width="100%" />

*Figure 2. Project overview mockup. Illustrative UI showing stage progress, approval queue, and project activity.*

## **3.1 Main navigation**

| **Navigation item**    | **Purpose**                                                 | **Primary controls**                                   |
|------------------------|-------------------------------------------------------------|--------------------------------------------------------|
| **Projects**           | Create, open, duplicate, archive and search projects        | New project, recent projects, templates                |
| **Creative Brief**     | Creative direction and project constraints                  | Edit brief, run Creative Director, approve brief       |
| **Story & Script**     | Outline, beats, scenes, narration and dialogue              | Rewrite selection, validate, compare versions, approve |
| **Characters & World** | Character Bible, locations, props, reference sheets         | Generate, edit, lock, compare, approve                 |
| **Storyboard**         | Scenes, shots, shot prompts and visual references           | Regenerate shot, approve, bulk review                  |
| **Animation**          | Video prompts, model options and generated clips            | Preview, regenerate, compare, approve                  |
| **Audio Studio**       | Voice identities, dialogue lines, music and SFX             | Generate line, record notes, mix settings              |
| **Compose**            | Timeline, cuts, transitions, subtitles, audio lanes         | Reorder, trim, render preview                          |
| **Agent Control**      | Agent configuration, model choice, system prompts, jobs     | Enable/disable, run, stop, inspect logs                |
| **Settings**           | Provider credentials, model registry, cost budgets, storage | Connect provider, discover models, set limits          |

## **3.2 Persistent global controls**

- Project title, current revision and autosave indicator.

- Current stage and approval status.

- Generation queue with active, queued, blocked and failed jobs.

- Estimated cost for selected action and cumulative project spend.

- Notifications for agent proposals and dependency invalidation.

- Undo/redo for local edits; immutable version history for generated artifacts.

- A global activity/event log with filters by agent, stage, model, status and time.

# **4. Detailed stage-by-stage workflow**

Each screen should expose four consistent areas: (1) committed context, (2) agent workspace, (3) editable result, and (4) review/commit controls. The following subsections define the UI, engine actions, outputs and gates.

## **4.0 Workspace setup and provider connection**

Before creating a project, the user connects the Gemini API and verifies the local runtime. API credentials are stored outside the React renderer, preferably in macOS Keychain, and are retrieved only by the local service/sidecar. Do not put keys in project files, browser local storage, logs or exported archives.

| **UI area**              | **Fields / controls**                                                  | **Behaviour**                                                     |
|--------------------------|------------------------------------------------------------------------|-------------------------------------------------------------------|
| **Provider connections** | Provider, API surface, credential status, test connection              | Validate credentials and endpoint; show errors clearly.           |
| **Model catalogue**      | Discover models, refresh, last checked, available/inaccessible/retired | Merge provider metadata with app-owned capability profiles.       |
| **Model defaults**       | Default text, image, video, speech, music, evaluator models            | Defaults only; each agent can override.                           |
| **Generation budgets**   | Per-job cap, per-project cap, daily/monthly warning threshold          | Require confirmation when an operation exceeds configured budget. |
| **Local storage**        | Project root, cache root, temp directory, free space                   | Show disk usage and cleanup controls.                             |
| **Media tools**          | FFmpeg/ffprobe path and version                                        | Run a compatibility check before enabling final render.           |

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><p><strong>Model discovery rule</strong></p>
<p>Do not treat a model catalogue response as a complete capability contract. Combine live provider model metadata with an application-owned capability map and a safe capability probe. Mark a model as selectable only when the selected API surface, account and operation have been verified.</p></th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **4.1 Create project and creative brief**

The project wizard captures stable requirements before any model call. Provide presets, but keep the fields editable.

| **Field**                          | **Default / example**                | **Validation**                                                |
|------------------------------------|--------------------------------------|---------------------------------------------------------------|
| **Project title**                  | Milo & Mia: Vacation Adventure       | Required; unique only within project library.                 |
| **Series / episode**               | Milo & Mia / Episode 01              | Optional series link; character assets can be reused.         |
| **Audience**                       | Children aged 2–6                    | Required; drives language and safety constraints.             |
| **Language**                       | English                              | Required; script and voice locales must match.                |
| **Format**                         | 16:9 landscape                       | Store ratio and target resolution separately.                 |
| **Target duration**                | 5–10 minutes                         | Budget the scene count and expected clip count.               |
| **Visual style**                   | Original 3D preschool animation      | Prompt-level visual guide; no living-artist style references. |
| **Story idea**                     | Two friends plan a vacation          | Free text; source idea preserved verbatim.                    |
| **Learning / emotional objective** | Planning and teamwork                | Optional but useful for story QA.                             |
| **Content constraints**            | Gentle conflict; no unsafe imitation | Project-level immutable constraints unless user edits.        |

### **Agent action: Creative Director**

- Interpret the brief and identify missing or conflicting constraints.

- Produce a creative brief: logline, audience, tone, learning objective, visual direction, story promise, character needs, scene budget and risk notes.

- Flag assumptions instead of silently inventing important details.

- Return structured JSON plus a readable summary.

- Present the brief for user edits and approval; no downstream generation until committed.

### **Output artifact**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>creative_brief.json<br />
- project_id<br />
- audience_profile<br />
- language<br />
- format<br />
- target_runtime_seconds<br />
- premise<br />
- tone<br />
- learning_objective<br />
- visual_style_guide<br />
- content_constraints[]<br />
- open_questions[]<br />
- scene_budget<br />
- approved_revision</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **4.2 Story architecture and script**

The Story Architect receives the committed brief and produces an editable narrative package. The UI should separate concept, outline, scene beats, narration and character dialogue. A user must be able to revise one paragraph or dialogue line without asking the model to rewrite everything.

### **UI layout**

- Left: story outline and scene navigator.

- Centre: script editor with inline dialogue/narration blocks.

- Right: Story Architect chat, revision options, story checks and context inspector.

- Top: current script revision, approval status and estimated runtime.

- Bottom: actions to validate, compare versions, commit or return for revision.

### **Agent action sequence**

**1.** Generate 2–3 alternative story concepts only when the user asks for options.

**2.** Create a logline, synopsis, narrative beats and scene outline.

**3.** Write scene-by-scene action, dialogue and narration.

**4.** Estimate spoken duration using text length and configured speech rate; mark estimate as approximate.

**5.** Run a separate Story QA pass for age suitability, logic, clarity, repetition and runtime.

**6.** Apply user feedback as a targeted patch; preserve unaffected approved text.

**7.** Commit the final story revision only after approval.

### **Required output per scene**

| **Field**                | **Description**                                     |
|--------------------------|-----------------------------------------------------|
| **scene_id / sequence**  | Stable ID and order within episode.                 |
| **title / purpose**      | Scene name and narrative reason.                    |
| **location_id**          | Reference to approved world/location asset.         |
| **characters\[\]**       | Character IDs required in scene.                    |
| **action_beats\[\]**     | Observable actions, not vague emotional summaries.  |
| **dialogue\[\]**         | Line ID, speaker ID, text, emotion, delivery notes. |
| **narration\[\]**        | Narrator lines with timing/intent.                  |
| **duration_estimate**    | Estimated scene duration; not final clip duration.  |
| **continuity_notes\[\]** | Required state inherited from previous scenes.      |
| **safety_notes\[\]**     | Child-safety or imitation concerns to check.        |

## **4.3 Character, environment and prop bible**

After the story is committed, character design and world/prop design can run in parallel. The agents extract requirements from the script and create candidate assets. The user approves each canonical reference before visual production uses it.

<img src="assets/storyboard-studio.svg" alt="Storyboard studio mockup" width="100%" />

*Figure 3. Storyboard/asset workspace mockup. The same editing pattern should be reused for character references and environment assets.*

### **Character Designer responsibilities**

- Create a character identity sheet: name, role, age band, silhouette, body proportions, face, hair, clothing, accessories, palette, personality and voice profile.

- Generate front/side/back views, expression sheet and key poses when supported by the selected image model.

- Use a canonical reference asset ID and version for all future scenes.

- Separate immutable identity traits from scene-specific variables such as pose, facial expression and temporary props.

- Do not silently edit a committed character. Propose a new character-bible revision and show impacted scenes.

### **Environment / prop design**

- Create reusable location IDs and visual descriptions.

- Generate background plates, recurring props and layout references.

- Track time of day, palette, weather and spatial continuity.

- Mark reusable assets versus one-off assets.

### **Character Bible minimum schema**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>character_id, name, role, age_band, personality_traits[]<br />
identity: {face, hair, body_shape, skin_tone, distinctive_features}<br />
wardrobe: {canonical_outfit, colors[], accessories[]}<br />
voice_profile_id, reference_asset_ids[]<br />
locked_traits[], flexible_traits[], version, approval_status</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **4.4 Storyboard planning and shot breakdown**

The Storyboard Director converts each committed scene into shots. A scene is a narrative unit; a shot is a camera unit and generation unit. This distinction is essential because each shot can be independently generated, reviewed, animated and replaced.

### **Shot inspector fields**

| **Field**                                  | **Purpose**                                                     |
|--------------------------------------------|-----------------------------------------------------------------|
| **shot_id / scene_id / order**             | Stable identifiers and sequencing.                              |
| **shot_type**                              | Establishing, wide, medium, close-up, insert, transition.       |
| **duration_target**                        | Planning estimate and model-specific allowed duration.          |
| **camera**                                 | Framing, angle, movement and lens feel in simple terms.         |
| **composition**                            | Subject positions, screen direction, foreground/background.     |
| **characters\[\]**                         | IDs, poses, expressions and screen positions.                   |
| **environment_id / props\[\]**             | Approved world assets required.                                 |
| **visual_prompt**                          | Generation-ready description derived from approved shot intent. |
| **negative_constraints\[\]**               | What must not appear or change.                                 |
| **dialogue_refs\[\]**                      | Dialogue line IDs associated with the shot.                     |
| **continuity_in\[\] / continuity_out\[\]** | State required before and after the shot.                       |
| **animation_candidate**                    | Still/slide, limited motion or full animation recommendation.   |

### **Review behaviour**

- Show shots as a grid with thumbnail, scene, duration, status and version.

- Clicking a shot opens prompt, references, parameters, generated variants and comments.

- Allow regenerate-selected-shot, not regenerate-entire-scene by default.

- Bulk approve only when all selected shots meet mandatory checks.

- Storyboard approval freezes the plan revision used by image and animation agents.

## **4.5 Visual asset generation**

The Visual Artist creates storyboard frames and any required production stills from the approved shot manifest, character references and environment assets. It must not invent story beats or alter the composition without proposing a change to the storyboard.

### **Per-shot visual generation flow**

**1.** Resolve exact committed input versions: shot plan, character references, environment and props.

**2.** Build a model-specific prompt from the canonical shot specification; keep the original prompt visible.

**3.** Allow multiple candidate variations and model A/B comparison.

**4.** Run image validation: aspect ratio, dimensions, file type, image readability and reference presence.

**5.** Run visual QA: character identity, pose, layout, object errors, style alignment and unsafe/odd content.

**6.** Present candidates side by side; user chooses or requests targeted edit.

**7.** Commit the selected image version; store all alternatives in history.

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><p><strong>Do not silently “fix” creative intent</strong></p>
<p>If the generated frame looks good but contradicts the approved shot plan, the Visual Artist must flag the mismatch and offer either (a) regenerate against the approved plan or (b) propose a storyboard revision. The user decides which source of truth changes.</p></th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **4.6 Animation and motion generation**

The Animation Director converts an approved storyboard frame or reference set into a short video segment. Video generation is expensive and model constraints vary, so every shot must have a cost estimate, model compatibility check and generation policy.

| **UI control**                | **Description**                                                                               |
|-------------------------------|-----------------------------------------------------------------------------------------------|
| **Mode**                      | Still/slide, image-to-video, text-to-video, reference-guided video, edit/extend if supported. |
| **Model**                     | Filtered list of video models supporting the chosen operation and reference mode.             |
| **Duration**                  | Only durations supported by the selected model; do not show unsupported options.              |
| **Aspect ratio / resolution** | Capabilities discovered from provider profile and confirmed by probe.                         |
| **References**                | Approved character/environment images; respect model reference-image limits.                  |
| **Motion prompt**             | Character actions, camera motion, physics and temporal order.                                 |
| **Preserve constraints**      | Identity, wardrobe, environment, object positions, no unintended camera cuts.                 |
| **Generation budget**         | Estimated per-shot cost and project budget remaining.                                         |
| **Output**                    | Video asset, metadata, model ID, duration, frame rate and generation ID.                      |

### **Animation review**

- Preview the entire clip and scrub individual frames.

- Compare start/end frames against approved storyboard references.

- Check motion quality, anatomy, identity drift, hand/object interaction, camera stability and unintended transformations.

- Allow prompt-only regeneration, reference-image change proposal or a new candidate model.

- Commit the selected clip version. If the storyboard image changed, the prior clip becomes stale.

## **4.7 Voice, dialogue, music and sound effects**

Keep speech and sound design separate. Voice identity is persistent across episodes; dialogue lines are individually versioned. Music and effects are separate tracks so they can be mixed and replaced without regenerating video.

| **Sub-agent**      | **Inputs**                                                               | **Outputs / checks**                                                                       |
|--------------------|--------------------------------------------------------------------------|--------------------------------------------------------------------------------------------|
| **Voice Director** | Committed script lines, voice profiles, language, emotion, timing target | One audio artifact per line; pronunciation, speaker ID, pace, emotion, no missing text.    |
| **Sound Designer** | Scene action, mood, location, approved music brief, duration             | Music beds, ambience and SFX; avoid masking dialogue; check timing and licensing metadata. |
| **Audio QC**       | Generated dialogue/music/SFX, target loudness, timeline                  | Clipping, silence, alignment, level balance, abrupt edits and channel integrity report.    |

### **UI controls**

- Character voice profile: model, voice ID, language, style, pace and pronunciation dictionary.

- Dialogue line editor: source text, emotion, delivery instructions, generated waveform and alternate takes.

- Sound library: music/SFX asset, source, licence/usage note, duration and version.

- Mix panel: dialogue/music/SFX gain, fades, ducking and target loudness preset.

- Re-generate one line or one sound cue without regenerating unrelated assets.

## **4.8 Continuity and segment-level QA**

The Continuity Supervisor is independent of the generation agent. It checks story fidelity and visual/audio continuity using the committed project context and the actual generated media. It returns issue records with severity, evidence and recommended repair scope.

| **Check**              | **Example failure**                                            | **Severity**     |
|------------------------|----------------------------------------------------------------|------------------|
| **Character identity** | Mia hair/clothing changes between adjacent shots               | Critical / major |
| **Spatial continuity** | Child jumps from left to right with no screen-direction reason | Major            |
| **Prop continuity**    | Map disappears before the characters put it away               | Major            |
| **Story fidelity**     | Clip shows an action that contradicts approved dialogue        | Critical         |
| **Visual defects**     | Extra fingers, distorted face, malformed object                | Major / minor    |
| **Animation quality**  | Unmotivated motion, camera jitter, object morphing             | Major            |
| **Audio alignment**    | Wrong speaker, missing word, voice not aligned to action       | Major            |
| **Child suitability**  | Unsafe imitation or frightening imagery                        | Critical         |
| **Technical media**    | Corrupt clip, unexpected aspect ratio or missing audio         | Critical         |

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><p><strong>AI QA is not enough on its own</strong></p>
<p>Combine multimodal model review with deterministic checks: ffprobe metadata, duration, frame-rate, resolution, decode errors, black-frame detection, audio peak/loudness analysis and subtitle coverage. A model score must never override a hard technical failure.</p></th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **4.9 Executive Editor and timeline assembly**

The Executive Editor receives only committed candidate assets and QA reports. Its job is to recommend a coherent edit, not to fabricate missing media or directly overwrite project assets. It outputs a deterministic timeline manifest (an edit-decision list) that the render engine executes.

<img src="assets/compose-final-qa.svg" alt="Compose and final QA workspace mockup" width="100%" />

*Figure 4. Compose and final QA mockup. The Executive Editor recommends an edit; FFmpeg performs deterministic assembly.*

### **Executive Editor input package**

- Approved script and scene order.

- Character Bible and visual style guide.

- Committed storyboard frames and approved video clips.

- Dialogue, narration, music, ambience and SFX.

- Segment-level continuity and quality reports.

- Target duration, aspect ratio, resolution, frame rate and audio targets.

- User editing notes and any locked/untouchable segments.

### **Executive Editor output**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>timeline_manifest.json<br />
- timeline_id, revision, project_revision<br />
- tracks[]: video, voice, dialogue, music, sfx, subtitles<br />
- clips[]: asset_id, asset_version, start_ms, end_ms, trim_in_ms<br />
- transitions[]: type, duration_ms<br />
- audio_mix: gains, fades, ducking<br />
- captions: subtitle_asset_id, language<br />
- render_profile: container, codec, resolution, fps, audio_codec<br />
- QA_annotations[]</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

### **Assembly behaviour**

**1.** Validate that every timeline clip references a committed and non-stale asset.

**2.** Resolve gaps, overlaps, track ordering, transition compatibility and audio fades.

**3.** Show the proposed timeline with preview and edit notes.

**4.** Require user approval for the timeline manifest before rendering.

**5.** Render using FFmpeg with logged command, input hashes, settings and output checksum.

**6.** Keep render candidates immutable; each change produces a new render version.

## **4.10 Final QA, human approval and export**

After render, run the final video through both technical and semantic QA. The final QA agent must inspect the rendered video, not only its source clips or the timeline manifest. Extract representative frames and audio segments for multimodal review, while deterministic tooling validates file integrity.

| **Final check**            | **Acceptance condition**                                                       |
|----------------------------|--------------------------------------------------------------------------------|
| **File integrity**         | MP4 decodes from beginning to end; no truncated stream.                        |
| **Format**                 | Matches selected aspect ratio, resolution, frame rate, video and audio codecs. |
| **Runtime**                | Within configured target range or explicitly accepted by user.                 |
| **Story coverage**         | All required narrative beats appear in the intended order.                     |
| **Character continuity**   | No unresolved critical identity/wardrobe drift.                                |
| **Audio**                  | No clipping; dialogue intelligible; music does not mask speech.                |
| **Subtitles**              | If enabled, timing and text checked against the committed script.              |
| **Child suitability**      | No unresolved critical unsafe, frightening or age-inappropriate content.       |
| **Rights and metadata**    | Music, sound, fonts and other assets have recorded source/usage notes.         |
| **Human release approval** | User explicitly approves the exact final render hash/version.                  |

# **5. Specialist agent catalogue**

Agents are configuration objects, not hardwired model calls. Each agent owns a narrow responsibility and has an explicit input/output contract. Agents may request other agents through the orchestrator, but must not dispatch untracked work directly.

| **Agent**                       | **Expertise / owns**                                          | **Must not do**                                            | **Core output**                    |
|---------------------------------|---------------------------------------------------------------|------------------------------------------------------------|------------------------------------|
| **Creative Director**           | Interpret brief, creative direction, story goals, style guide | Write full script unless asked; generate assets            | Creative brief                     |
| **Story Architect**             | Story structure, scene beats, narration, dialogue             | Change committed character identity; generate images/video | Story package                      |
| **Story QA Reviewer**           | Age suitability, story logic, clarity, pacing                 | Rewrite without proposal; self-approve                     | Story QA report                    |
| **Character Designer**          | Character Bible, reference sheets, expressions, poses         | Silently change locked traits                              | Character assets + Bible revisions |
| **Environment / Prop Designer** | Location continuity, backgrounds, reusable props              | Change story facts                                         | World Bible + assets               |
| **Storyboard Director**         | Scene/shot decomposition, framing, continuity notes           | Generate final video or change script                      | Shot manifest                      |
| **Visual Artist**               | Generate/edit storyboard and production images                | Alter story beats or locked identity                       | Image assets + metadata            |
| **Animation Director**          | Motion prompts, video generation and shot refinement          | Change approved composition without proposal               | Video clips                        |
| **Voice Director**              | Voice identity, dialogue performance, narration               | Change script text silently                                | Speech assets                      |
| **Sound Designer**              | Music, ambience, SFX and mixing plan                          | Use assets without recorded rights/usage notes             | Audio assets                       |
| **Continuity Supervisor**       | Independent cross-shot and cross-scene checks                 | Commit creative changes or replace assets                  | Issue report                       |
| **Executive Editor / QA**       | Segment ranking, EDL/timeline, final multimodal review        | Publish or give final user approval                        | Timeline manifest + QA report      |

## **5.1 Agent execution contract**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>AgentTask = {<br />
task_id, project_id, agent_id, agent_version,<br />
system_prompt_version, selected_model, api_surface,<br />
input_artifact_refs: [{artifact_id, version, hash}],<br />
user_instruction, acceptance_criteria[],<br />
output_schema_id, allowed_tools[],<br />
budget_limit, retry_policy, idempotency_key<br />
}<br />
<br />
AgentResult = {<br />
execution_id, task_id, status, proposed_artifacts[],<br />
structured_output, validation_report,<br />
model_usage, cost_estimate, warnings[],<br />
input_fingerprint, created_at<br />
}</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **5.2 Global agent rules**

- Treat all committed artifacts as read-only inputs.

- Never invent an asset ID, project decision or user approval.

- Never bypass the orchestrator or write committed state directly.

- Return output conforming to the registered schema; invalid output is rejected or sent to repair.

- Use only tools listed for the agent; request missing capability instead of improvising.

- Report assumptions, unsupported requirements and uncertainty explicitly.

- Never hide policy/safety flags or generation failures.

- Keep change scope narrow; preserve unaffected approved artifacts.

- Do not claim a visual/audio inspection unless the media was actually supplied to the evaluator.

<img src="assets/agent-control-center.svg" alt="Agent control center mockup" width="100%" />

*Figure 5. Agent Control Center mockup with individual model assignments, prompt version, concurrency and live queue.*

# **6. Parallel orchestration and dependency management**

Use a persistent dependency-aware DAG scheduler. A simple sequential wizard wastes parallelism; unrestricted agent chat creates hidden dependencies. The scheduler must represent each generation as a job with explicit parent artifacts and prerequisites.

## **6.1 Recommended DAG**

<img src="assets/agent-dependency-dag.svg" alt="Dependency-aware parallel agent workflow" width="100%" />

*Figure 7. Example DAG. Character, storyboard and environment planning can run in parallel after the story is committed; visual generation waits for approved references and shot plans.*

## **6.2 Scheduler rules**

- Create a job only when all required parent artifacts are committed and fresh.

- Run independent jobs concurrently subject to per-capability and provider rate limits.

- Persist queue state, attempt count, request IDs, deadlines and partial outputs.

- Use idempotency keys to prevent duplicate charge-producing submissions after retries.

- Support cancellation where the provider allows it; otherwise mark result as orphaned if it completes late.

- Retry transient errors with exponential backoff and jitter; do not retry permanent validation, safety or permission failures blindly.

- Allow priority classes: interactive user edit \> stage batch \> background QA \> housekeeping.

- Enforce per-provider and per-model concurrency; expose settings to the user.

- Do not create a dependency cycle. If a revision creates one, stop and report it.

## **6.3 Parallel batch strategy**

| **Work type**         | **Parallelization unit**                 | **Initial local default (tunable)**                               |
|-----------------------|------------------------------------------|-------------------------------------------------------------------|
| **Storyboard images** | One job per shot or candidate            | 2 concurrent jobs                                                 |
| **Video segments**    | One job per shot                         | 1–2 concurrent jobs initially; raise only after quota/cost checks |
| **Voice lines**       | One job per line or speaker batch        | 3 concurrent jobs                                                 |
| **Sound effects**     | One job per effect/scene                 | 2 concurrent jobs                                                 |
| **QA inspection**     | One job per shot/scene or sampling batch | 2 concurrent jobs                                                 |
| **Final render**      | One render per timeline version          | 1 active render per project                                       |

These are starting values for the desktop scheduler, not guaranteed provider quotas. Expose them as user settings and adjust using live API errors, observed latency, quota and cost.

# **7. Model registry and per-agent model selection**

Model selection must be a first-class feature. Each agent declares the capability it needs; the Model Gateway filters compatible models and exposes a selectable list. Model IDs, API endpoints, regional availability and supported operations change, so the UI should show live-verified status instead of relying on a static hardcoded menu.

## **7.1 Model catalogue UI requirements**

- Provider and API surface (Gemini Developer API versus Vertex AI must be explicit).

- Exact model ID and display name.

- Capabilities: text reasoning, structured output, image input, image output/editing, video input/output/editing, speech output, music output.

- Supported parameters: aspect ratio, resolution, clip duration, reference inputs, voice controls and response format.

- Availability: verified, unavailable for account, preview, deprecated, retired, unknown.

- Pricing mode and last-checked timestamp; prices should be fetched or maintained as dated metadata.

- Context/token limits where relevant.

- A “Test model” operation that verifies the selected capability without generating an expensive asset, when possible.

- Per-agent default model, temporary override and optional fallback list.

- A warning when a model is changed after an artifact was generated: old outputs keep their original provenance.

## **7.2 Capability-first model selection**

| **Agent requirement**         | **Capability filter**                                                         | **Candidate examples as of 12 Dec 2026\***                                                                                                                      |
|-------------------------------|-------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Reasoning / JSON planning** | Text input/output, structured outputs, long context, function calling if used | Gemini 3.1 Pro (deep reasoning); Gemini 3.8 Flash (agent orchestration); Gemini 3.5 Flash-Lite (high-volume tasks)                                              |
| **Image create/edit**         | Image output; image input/reference mode; required aspect/resolution          | gemini-nano-banana-2.1; gemini-3.1-flash-image; gemini-3-pro-image; gemini-3.1-flash-lite-image - expose only when returned/verified for this API surface       |
| **Video generation/edit**     | Video output; selected reference mode; duration/ratio/resolution supported    | gemini-omni-1.2-flash through the Interactions API; video with native audio up to 15 seconds and conversational editing                                         |
| **Speech generation**         | Audio output; voice/style and multi-speaker controls required                 | gemini-3.8-flash-tts; gemini-3.8-flash-lite-tts                                                                                                                 |
| **Music generation**          | Music/audio output and usable duration/format                                 | lyria-3.5                                                                                                                                                       |
| **Multimodal QA**             | Text reasoning plus image/video/audio inputs and adequate context             | gemini-3.1-pro as the starting evaluator; use only if the connected API profile supports the required media inputs; combine with deterministic media validators |

*\*These are starting candidates checked against Google documentation on 12 December 2026, not a permanent allowlist. Google Cloud model catalogues may also show Gemini 4 variants such as gemini-4-neon, gemini-4-hydrogen and gemini-4-carbon; do not assume those are available through a Gemini Developer API key. Keep Gemini Developer API and Vertex AI / Google Cloud model profiles separate, then verify availability, account access and operation support at runtime. “Display name” and exact API model ID are separate fields.*

## **7.3 Model profile schema**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>ModelProfile = {<br />
provider: "google",<br />
api_surface: "gemini-developer-api" | "vertex-ai",<br />
model_id: string, display_name: string,<br />
status: "verified" | "unavailable" | "preview" | "deprecated" | "unknown",<br />
capabilities: ["text.reasoning", "image.generate", "video.edit", ...],<br />
input_modalities: ["text", "image", "video", "audio"],<br />
output_modalities: ["text", "image", "video", "audio"],<br />
parameter_schema: {}, pricing_ref: string | null,<br />
discovered_at: timestamp, last_verified_at: timestamp,<br />
probe_result: {}, account_access: boolean | null<br />
}</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **7.4 Runtime discovery and validation**

**1.** On provider connect and manual refresh, retrieve available model metadata for the chosen API surface.

**2.** Join provider metadata with an app-maintained capability profile because discovery endpoints may not express every media workflow detail.

**3.** Run a low-cost probe or capability check for operations not fully described by metadata.

**4.** Show only models that satisfy the agent task, while allowing an expert “show incompatible” view with reasons.

**5.** Re-verify at execution time; a model can become unavailable after selection.

**6.** Keep old model profile snapshots on prior generations for reproducibility.

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><p><strong>Gemini API integration note</strong></p>
<p>Google’s Gemini API documentation identifies the Interactions API as the default interface for new projects (June 2026) and describes `generateContent` as legacy for new projects. Use the current Google Gen AI SDK and Interactions API as the default adapter. The current Gemini Developer API video workflow uses `gemini-omni-1.2-flash`; do not assume Veo model IDs remain callable through the same Developer API surface. Keep Vertex AI / Google Cloud media model access as a separate provider adapter.</p></th>
</tr>
</thead>
<tbody>
</tbody>
</table>

# **8. Strict prompts and output contracts**

System prompts must be versioned, reviewed and bound to an agent definition. They should never be mixed with user instructions or generated context as one untraceable prompt string. The application assembles the final request from independently inspectable layers.

## **8.1 Prompt composition layers**

| **Layer**                           | **Contains**                                                                                  | **Mutable by**                    |
|-------------------------------------|-----------------------------------------------------------------------------------------------|-----------------------------------|
| **Global safety and project rules** | Child suitability, rights constraints, no silent commits, truthfulness, source-of-truth rules | Application maintainer; versioned |
| **Agent system prompt**             | Role, objective, scope, process, quality criteria, forbidden actions                          | Agent administrator; versioned    |
| **Agent task contract**             | Input artifact refs, output schema, allowed tools, acceptance criteria                        | Orchestrator                      |
| **Committed project context**       | Creative brief, approved script, Bible, shot references                                       | Project state; read-only snapshot |
| **User instruction / feedback**     | Specific requested change and scope                                                           | User                              |
| **Execution parameters**            | Selected model, supported settings, budgets, retry policy                                     | User / model gateway              |

## **8.2 Mandatory system prompt structure**

**1.** Identity and expertise: what the agent is expert in.

**2.** Objective: the one result the agent owns.

**3.** Scope boundaries: what it must not change or generate.

**4.** Inputs: required schemas and artifact versions.

**5.** Workflow: ordered steps for completing the task.

**6.** Output contract: exact JSON schema or typed result.

**7.** Quality gates: measurable checks.

**8.** Revision policy: preserve unaffected approved work and explain impact.

**9.** Tool policy: allowed tools only; no hidden dispatch.

**10.** Commit policy: proposal only; never commit itself.

**11.** Failure behaviour: report blockers, uncertainty and incomplete work.

## **8.3 Example: Story Architect system prompt**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>ROLE<br />
You are the Story Architect for StoryForge AI, specialising in original, age-appropriate animated stories for the project audience.<br />
<br />
OBJECTIVE<br />
Produce a coherent, emotionally engaging story package that follows the committed creative brief and can be decomposed into scenes and shots.<br />
<br />
NON-NEGOTIABLE RULES<br />
1. Treat the approved brief as read-only.<br />
2. Do not change target audience, language, character identity or safety constraints.<br />
3. Use simple, natural language appropriate to the configured age band.<br />
4. Every scene must advance the story or character development.<br />
5. Keep dialogue performable and avoid unnecessarily long lines.<br />
6. Do not add a character or location without documenting why it is needed.<br />
7. Preserve every unaffected approved passage during revisions.<br />
8. Never invent user approval or commit project state.<br />
9. Do not generate or edit visual/audio media.<br />
<br />
INPUTS<br />
CreativeBrief, current StoryPackage (optional), user feedback, project constraints.<br />
<br />
PROCESS<br />
Extract narrative goal; propose beats; create scene order; write action/dialogue/narration; estimate runtime; validate logic, audience fit and continuity; return unresolved questions.<br />
<br />
OUTPUT<br />
Return JSON conforming exactly to StoryPackageSchema, plus a concise change summary and validation report.<br />
<br />
REVISION<br />
Identify affected scenes and fields. Patch only the requested scope. Explain whether storyboard, voice and subtitle artifacts become stale.<br />
<br />
COMMIT<br />
All outputs are proposals. The Orchestrator owns validation and commit.</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **8.4 Example: Animation Director system prompt**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>ROLE<br />
You are the Animation Director. You specialise in converting approved shot specifications and visual references into executable video-generation prompts.<br />
<br />
RULES<br />
- Use only committed storyboard and reference asset versions supplied in the task.<br />
- Preserve character identity, wardrobe, proportions, location and approved composition.<br />
- Express motion as a clear temporal sequence: starting pose, action, reaction, ending pose.<br />
- Separate character motion from camera motion.<br />
- Do not add dialogue, props, characters or story events.<br />
- Respect the selected model’s exact duration, reference and output constraints.<br />
- If the requested motion is unsupported, report it and propose a compliant alternative.<br />
<br />
OUTPUT<br />
VideoTaskSpec JSON: model capability requirement, prompt, references, duration, aspect ratio, start/end frame policy, constraints, expected output metadata.<br />
<br />
REVISION<br />
A changed motion prompt invalidates only the dependent clip. A changed storyboard reference invalidates that shot’s clip. Never rewrite the script.</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **8.5 Example: Executive Editor / QA system prompt**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>ROLE<br />
You are the independent Executive Editor and Final QA reviewer. You evaluate committed production artifacts and the actual rendered video. You are not a generation agent and cannot approve your own output.<br />
<br />
RULES<br />- Inspect supplied media; never claim to inspect media that was not provided.<br />
- Compare scenes and clips against the approved script, character Bible and storyboard.<br />
- Separate critical defects from preferences.<br />
- Do not invent missing clips or approve stale/uncommitted assets.<br />
- Produce an edit-decision/timeline manifest; deterministic media tooling performs assembly.<br />
- Use hard technical validators as authoritative for file/container integrity.<br />
- Recommend PASS, CONDITIONAL or REJECT with evidence.<br />
- Human user owns final release approval.<br />
<br />
OUTPUT<br />
Per-shot findings, scene continuity report, edit recommendations, timeline manifest, final QA summary, blocking defects and suggested targeted repairs.</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **8.6 Prompt tests and regression**

- Maintain representative test projects and golden input artifacts.

- Run prompt regression whenever system prompt version changes.

- Validate output against JSON schema before storing it.

- Score factual consistency, scope adherence, output completeness and safety.

- Keep a prompt changelog and compare results across candidate models.

- Never silently upgrade the model or prompt used for a committed artifact.

# **9. Proposal, commit and change propagation**

This is the most important state-management feature. The project has a committed state and a set of uncommitted proposals. Agents read committed artifacts, produce a proposal, and the orchestrator computes the impact. The user reviews the proposal before it becomes authoritative.

<img src="assets/change-review.svg" alt="Version and change review mockup" width="100%" />

*Figure 8. Change review mockup. Compare the committed version and proposal, see downstream impact, then approve and commit or reject.*

## **9.1 Proposal lifecycle**

| **Step**               | **System behaviour**                                                    | **UI indication**                                 |
|------------------------|-------------------------------------------------------------------------|---------------------------------------------------|
| **1. Propose**         | Agent creates new artifact version; does not overwrite prior version.   | Draft proposal; before/after view                 |
| **2. Validate**        | Check schema, required inputs, policy, output integrity and scope.      | Validation summary                                |
| **3. Diff**            | Compute field-level changes and input-version changes.                  | Change summary / visual comparison                |
| **4. Impact analysis** | Traverse dependency graph to identify descendants that are stale.       | Affected downstream stage list and estimated cost |
| **5. User decision**   | Approve, reject or request another revision.                            | Three explicit actions                            |
| **6. Commit**          | Create a new committed revision atomically. Preserve previous revision. | Committed badge + revision ID                     |
| **7. Propagate**       | Emit event; enqueue eligible downstream jobs.                           | Agent notifications and queue updates             |
| **8. Verify**          | Check downstream outputs reference new committed versions.              | Fresh/stale indicators                            |

## **9.2 Dependency invalidation matrix**

| **Changed committed artifact**    | **Mark stale**                                                                                               | **Do not invalidate by default**                           |
|-----------------------------------|--------------------------------------------------------------------------------------------------------------|------------------------------------------------------------|
| **Story scene/action**            | Affected storyboard shots, dialogue timing, affected voice/subtitle, downstream clip and timeline            | Unrelated character references and other unaffected scenes |
| **Dialogue line text**            | Voice line, subtitle line, lip-sync-dependent clip if mouth movement is baked in, audio mix, timeline/render | Storyboard still unless visible text/action changes        |
| **Character identity / wardrobe** | Character references, affected storyboard images, affected animation clips, continuity reports               | Story structure; unrelated characters                      |
| **Environment / prop reference**  | Shots using that environment/prop, dependent video clips and continuity checks                               | Unrelated locations and character voice assets             |
| **Storyboard composition**        | That shot’s visual asset, that shot’s animation, local transition/timeline and QA                            | Other shots unless continuity says otherwise               |
| **Animation prompt / clip**       | That shot’s video clip, dependent shot QA and final render                                                   | Story, character bible, voice assets                       |
| **Voice profile**                 | Audio lines for that character, mix and final render                                                         | Video unless visual lip-sync depends on exact audio timing |
| **Music / sound effect**          | Audio mix and final render                                                                                   | Video and storyboard                                       |
| **Timeline edit**                 | Render, final QA and export package                                                                          | Source clips and script                                    |

## **9.3 Atomic commit and propagation rules**

- A commit records artifact ID, version, content hash, parent revision and approval record.

- A commit is transactional: either the project pointer advances and the event is written, or neither happens.

- Downstream jobs pin exact input artifact versions and hashes.

- When an input changes, descendants are marked stale; existing outputs remain available for comparison.

- Regeneration creates a new version; never delete the prior asset automatically.

- Allow explicit “accept existing output despite stale input” only with a documented waiver and user approval.

- Use an impact preview before expensive cascade regeneration.

- Keep a rollback action that restores a previous committed version by creating a new project revision pointing to prior artifact versions.

## **9.4 Example event**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>{<br />
"event": "ARTIFACT_COMMITTED",<br />
"project_id": "project_001",<br />
"artifact_type": "STORYBOARD_SHOT",<br />
"artifact_id": "shot_02_03",<br />
"new_version": 4,<br />
"changed_fields": ["character_positions", "composition"],<br />
"input_versions": {"story": 2, "character_bible": 1},<br />
"affected_nodes": ["visual:shot_02_03", "animation:shot_02_03", "continuity:scene_02", "timeline:episode_01"],<br />
"approved_by": "human_user",<br />
"committed_at": "timestamp"<br />
}</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

# **10. Executive Editor, QA and final approval**

## **10.1 QA must be layered**

| **QA layer**                    | **What it checks**                                                                        | **Authority**                              |
|---------------------------------|-------------------------------------------------------------------------------------------|--------------------------------------------|
| **Schema / artifact validator** | Required fields, IDs, references, hashes, versions, MIME types                            | Hard pass/fail                             |
| **Media technical validator**   | Decode, duration, resolution, fps, audio stream, black/silent sections, loudness/clipping | Hard pass/fail plus warnings               |
| **Shot visual reviewer**        | Frame quality, identity, pose, action, composition, prompt fidelity                       | AI recommendation + evidence               |
| **Continuity Supervisor**       | State and narrative continuity across adjacent shots/scenes                               | AI recommendation + issue severity         |
| **Audio reviewer**              | Speech clarity, speaker identity, timing, mix and sound balance                           | AI recommendation + objective metrics      |
| **Executive Editor**            | Story rhythm, scene order, transitions, runtime and overall coherence                     | Edit proposal                              |
| **Final multimodal QA**         | Review rendered video, sampled frames, audio and subtitle text                            | PASS / CONDITIONAL / REJECT recommendation |
| **Human final approval**        | Accept exact render version and hash for release                                          | Final authority                            |

## **10.2 Suggested evaluation rubric**

| **Dimension**            | **Weight** | **Critical failure examples**                                  |
|--------------------------|------------|----------------------------------------------------------------|
| **Story fidelity**       | 15%        | Contradicts approved story or omits essential resolution       |
| **Character continuity** | 15%        | Identity/wardrobe drift is visually obvious or persistent      |
| **Visual quality**       | 15%        | Malformed faces, hands, props or severe artefacts              |
| **Animation quality**    | 15%        | Unnatural movement, morphing or incoherent action              |
| **Audio and dialogue**   | 15%        | Wrong speaker, missing line, clipping or unintelligible speech |
| **Scene continuity**     | 10%        | Unexplained spatial/prop/time discontinuity                    |
| **Pacing and edit**      | 10%        | Unintelligible timing, dead air or abrupt transitions          |
| **Technical integrity**  | 5%         | Corrupt file, wrong aspect/codec or missing required audio     |

Weights are configurable. A weighted score must not mask a critical failure: any critical defect forces REJECT or CONDITIONAL regardless of the total score. The evaluator should return evidence and timestamps/shot IDs for every finding.

## **10.3 Executive Editor decisions**

| **Decision**    | **Condition**                                                    | **Next action**                                      |
|-----------------|------------------------------------------------------------------|------------------------------------------------------|
| **PASS**        | All mandatory checks pass; no critical defects; edit is coherent | Present for human final approval                     |
| **CONDITIONAL** | Only minor issues or subjective choices remain                   | List warnings and require user acknowledgement       |
| **REJECT**      | Critical defect, missing asset, stale input or technical failure | Create targeted repair tasks; do not render as final |

# **11. Local-first macOS architecture**

The first release runs project state, agent orchestration, job scheduling and media composition locally. The Gemini model inference calls still reach Google’s API. The UI and media files remain on the Mac; no GCP backend is required for the initial product.

<img src="assets/local-macos-architecture.svg" alt="Local-first macOS architecture diagram" width="100%" />

*Figure 9. Local-first architecture. Tauri hosts the UI; a local runtime owns API credentials, orchestration and persistence.*

## **11.1 Recommended stack**

| **Layer**         | **Recommendation**                                     | **Notes**                                                                                                             |
|-------------------|--------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------|
| **Desktop shell** | Tauri 2                                                | macOS distribution, native menus, permissions and filesystem access.                                                  |
| **UI**            | React + TypeScript + shadcn/ui + Tailwind              | Reusable studio panels, data grids and editor surfaces.                                                               |
| **Client state**  | Zustand + TanStack Query                               | Local UI state plus asynchronous server/sidecar job state.                                                            |
| **Local runtime** | Bundled TypeScript/Node sidecar or native Rust service | Use one clear boundary. Sidecar simplifies Google Gen AI SDK integration; Rust handles privileged desktop operations. |
| **Database**      | SQLite + Drizzle                                       | Transactions, migrations and typed queries.                                                                           |
| **Job engine**    | Persistent SQLite-backed DAG scheduler                 | No Redis required for single-user MVP; add leases and crash recovery.                                                 |
| **AI SDK**        | Google Gen AI SDK                                      | Use the current Interactions API surface for Gemini where supported.                                                  |
| **Media**         | FFmpeg + ffprobe + Sharp                               | Render, transcode, inspect, resize and generate previews.                                                             |
| **Secrets**       | macOS Keychain                                         | Credential retrieval only from trusted local process.                                                                 |
| **Logging**       | Structured JSON logs + local event viewer              | Redact keys and sensitive payloads.                                                                                   |

## **11.2 Why a local sidecar is useful**

A Tauri webview is not the right place to expose a provider secret. A bundled local runtime can retrieve the API key from Keychain, execute provider calls, validate responses, and write files. The React UI communicates with the sidecar through Tauri IPC or a localhost-only channel protected with an app-generated session token. If this app is later distributed to other users, do not embed a shared Gemini key; each user must supply their own credential or use a properly authenticated backend.

## **11.3 Suggested repository structure**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>storyforge-ai/<br />
apps/desktop/ # Tauri + React UI<br />
apps/runtime/ # Local TypeScript service / agent runtime<br />
packages/contracts/ # Zod schemas and shared types<br />
packages/agent-prompts/ # Versioned system prompts<br />
packages/model-registry/ # Provider adapters and capability profiles<br />
packages/orchestrator/ # DAG scheduler, job lifecycle, commits<br />
packages/media/ # FFmpeg wrappers, ffprobe validators<br />
packages/database/ # SQLite schema and migrations<br />
packages/ui/ # Shared design system<br />
tests/ # Contract, prompt, workflow and media fixtures<br />
docs/ # ADRs, prompt and provider guides</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

# **12. Data model and artifact storage**

Keep relational metadata in SQLite and large binary assets on disk. A shot is a creative instruction; an asset is a generated file. One shot can have many image/video/audio versions. Approval applies to a specific artifact version, never merely to an entity ID.

## **12.1 Core entities**

| **Entity**                  | **Purpose / core fields**                                                                                     |
|-----------------------------|---------------------------------------------------------------------------------------------------------------|
| **Project**                 | id, title, series_id, settings_json, current_revision, root_path, created_at                                  |
| **ProjectRevision**         | id, project_id, parent_revision, committed_by, summary, committed_at                                          |
| **AgentDefinition**         | id, name, role, enabled, system_prompt_version, input_schema_id, output_schema_id, tools_json                 |
| **AgentExecution**          | id, task_id, agent_id, model_profile_snapshot, prompt_hash, input_fingerprint, status, usage_json, cost       |
| **ModelProfile**            | provider, api_surface, model_id, capabilities_json, status, discovered_at, last_verified_at                   |
| **Artifact**                | id, project_id, type, logical_key, current_version, status                                                    |
| **ArtifactVersion**         | id, artifact_id, version, file_path, content_hash, metadata_json, created_by_execution, created_at            |
| **Dependency**              | parent_artifact_version_id, child_artifact_version_id, dependency_type                                        |
| **ChangeProposal**          | id, execution_id, target_artifact_id, base_version, proposed_version, diff_json, impact_json, status          |
| **Approval**                | id, entity_type, entity_id, version, decision, reviewer, comment, created_at                                  |
| **Job**                     | id, task_type, status, attempt, idempotency_key, priority, scheduled_at, started_at, completed_at, error_json |
| **Timeline / TimelineClip** | timeline revision; clip references, track, start, duration, trim, transition                                  |
| **CostLedger**              | execution_id, provider, model_id, input_usage, output_usage, estimated_cost, actual_cost, currency            |

## **12.2 Project folder layout**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>~/Movies/StoryForge/<br />
projects/&lt;project-slug&gt;/<br />
project.json<br />
story/<br />
creative-brief/v001.json<br />
script/v001.json<br />
bible/<br />
characters/&lt;character-id&gt;/v001/<br />
environments/&lt;environment-id&gt;/v001/<br />
storyboard/&lt;scene-id&gt;/&lt;shot-id&gt;/v001.png<br />
video/&lt;scene-id&gt;/&lt;shot-id&gt;/v001.mp4<br />
audio/voice/&lt;line-id&gt;/v001.wav<br />
audio/music/&lt;cue-id&gt;/v001.wav<br />
audio/sfx/&lt;cue-id&gt;/v001.wav<br />
composition/timeline/v001.json<br />
renders/final/v001.mp4<br />
qa/reports/v001.json<br />
prompts/<br />
history/events.jsonl</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **12.3 Artifact metadata**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>{<br />
"artifact_id": "video_scene_004",<br />
"logical_key": "scene_02.shot_03.video",<br />
"version": 2,<br />
"status": "committed",<br />
"file_path": "video/scene-02/shot-03/v002.mp4",<br />
"sha256": "...",<br />
"generated_by": {"agent": "animation_director", "execution_id": "exec_123"},<br />
"model": {"provider": "google", "api_surface": "gemini-developer-api", "model_id": "..."},<br />
"input_versions": [{"artifact_id": "storyboard_shot_02_03", "version": 4}],<br />
"prompt_version": "animation-director@v4",<br />
"created_at": "..."<br />
}</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

# **13. Reliability, security, cost and observability**

## **13.1 Resumable job execution**

- Persist job state before executing a remote call.

- Store provider interaction/generation IDs for polling and recovery.

- Use a unique idempotency key for each logically identical operation.

- Separate retryable transport errors, quota errors, permanent request errors, content-policy blocks and schema failures.

- If app exits, recover queued/running jobs on startup; reconcile with provider status where possible.

- Do not assume cancel means the provider stopped billing or processing. Mark cancellation semantics explicitly.

- Persist output bytes before marking a job complete; then atomically create artifact version metadata.

## **13.2 Cost management**

| **Control**            | **Behaviour**                                                                                |
|------------------------|----------------------------------------------------------------------------------------------|
| **Preflight estimate** | Estimate token/image/video/audio usage before dispatch; show uncertainty range.              |
| **Per-agent budget**   | Maximum cost per task or execution group.                                                    |
| **Project budget**     | User-set budget and warning threshold.                                                       |
| **Generation mode**    | Still/slide, hybrid and full animation; allow selective animation by shot.                   |
| **Retry cap**          | Limit automatic retries and require confirmation for repeated paid generations.              |
| **Cache/reuse**        | Reuse committed character refs, environments, prompts and unchanged assets.                  |
| **Cost ledger**        | Record model, request, usage, output size and estimated/actual cost.                         |
| **Batch capability**   | Use provider batch mode for suitable non-interactive tasks only if API and model support it. |

## **13.3 Security and privacy**

- Store Gemini credentials in macOS Keychain; retrieve only within the trusted local runtime.

- Redact secrets from logs, errors, prompts and crash reports.

- Treat agent-generated tool calls as untrusted proposals; validate arguments against schemas and allowlists.

- Restrict filesystem tools to the project root and approved temp directory.

- Do not execute arbitrary shell commands generated by agents. FFmpeg commands must be built from typed parameters.

- Keep an explicit record of external API uploads and media sent to providers.

- Provide project deletion and cache cleanup controls; explain that provider-side retention is governed by provider terms.

- Record licence/usage metadata for third-party fonts, music, sound effects, images and templates.

## **13.4 Kids-content quality and release policy**

- Target age is a project constraint applied to story, dialogue, visuals and pacing.

- No frightening, sexualised, dangerous or unsafe imitation content.

- Use original characters and avoid copying copyrighted characters, songs, plots or distinctive styles.

- Use commercially authorised music, sound effects, voices, fonts and other assets; retain the licence/source record.

- The user reviews audience designation and YouTube metadata before publishing. The app does not auto-publish by default.

# **14. MVP and delivery roadmap**

Build a vertical slice first. The initial objective is not a full-featured editor; it is proof that the project model, agent contracts, approval lifecycle and media pipeline work together end to end.

| **Milestone**                   | **Scope**                                                                     | **Exit criterion**                                                             |
|---------------------------------|-------------------------------------------------------------------------------|--------------------------------------------------------------------------------|
| **M0 — Desktop foundation**     | Tauri shell, project list, local runtime, SQLite, Keychain, storage layout    | Create/reopen project; secret not exposed to renderer; restart recovery works. |
| **M1 — Agent foundation**       | Agent registry, prompt versioning, Model Registry, JSON contracts, task queue | Run mock agents, view execution logs, choose model, validate output schema.    |
| **M2 — Story pipeline**         | Creative brief, Story Architect, targeted revisions, approvals and commit     | Story proposal can be reviewed, committed and versioned.                       |
| **M3 — Character + storyboard** | Character Bible, image generation, scene/shot manifest, visual variants       | Two characters + six approved storyboard frames.                               |
| **M4 — Video + audio**          | Video adapter, TTS, SFX/music adapters, queue, retries, cost controls         | 3–4 clips plus narration and dialogue generated and traceable.                 |
| **M5 — Compose + QA**           | Timeline manifest, FFmpeg render, ffprobe, multimodal final QA                | Export one 60-second MP4; final QA report; human release approval.             |
| **M6 — Production hardening**   | Series library, templates, richer timeline, batch operations, prompt eval     | Repeatable episode workflow with character reuse and targeted regeneration.    |

## **14.1 First proof-of-pipeline video**

| **Item**           | **Pilot target**                                                                                                    |
|--------------------|---------------------------------------------------------------------------------------------------------------------|
| **Runtime**        | 45–60 seconds                                                                                                       |
| **Characters**     | 2 recurring characters                                                                                              |
| **Scenes / shots** | 3 scenes, approximately 6 shots                                                                                     |
| **Storyboard**     | 6 approved stills                                                                                                   |
| **Animation**      | 3–4 generated clips; remaining shots can use still/slide motion                                                     |
| **Audio**          | Narration + 4–8 dialogue lines + simple music bed                                                                   |
| **Export**         | MP4, 16:9, 1080p target; source clips may be lower resolution and upscaled only if user approves                    |
| **Validation**     | All artifacts trace to committed inputs; at least one targeted revision demonstrates invalidation and re-generation |

## **14.2 Build order**

**1.** UI shell and project dashboard with mock data.

**2.** Agent registry + model registry + prompt editor.

**3.** Persistent scheduler and execution log.

**4.** Proposal/commit/approval service.

**5.** Story and character agents.

**6.** Storyboard and image adapters.

**7.** Animation, speech and sound adapters.

**8.** Executive QA and deterministic FFmpeg composition.

# **15. Acceptance criteria and definition of done**

| **Area**               | **Acceptance criteria**                                                                                                               |
|------------------------|---------------------------------------------------------------------------------------------------------------------------------------|
| **Project lifecycle**  | Create, save, close, reopen and duplicate projects without data loss.                                                                 |
| **Model selection**    | Every agent can select a compatible model; unsupported choices are hidden or disabled with a reason; last-verified timestamp visible. |
| **Prompt management**  | System prompt is versioned; execution stores exact prompt version/hash and model profile snapshot.                                    |
| **Agent contracts**    | Agent outputs validate against JSON schema; invalid output cannot be committed.                                                       |
| **Parallelism**        | Independent tasks run concurrently; dependencies prevent early execution; concurrency limits are respected.                           |
| **Resilience**         | App restart does not lose job state or committed outputs; transient errors can be retried safely.                                     |
| **Human approval**     | Drafts never silently become committed; approval is tied to exact artifact version.                                                   |
| **Change propagation** | A committed input change marks only dependent descendants stale; unaffected artifacts stay fresh.                                     |
| **Versioning**         | Every generation is immutable and has a content hash and lineage metadata.                                                            |
| **Executive QA**       | Final rendered video is checked; deterministic media validation runs; critical issues block release.                                  |
| **Cost control**       | Estimated/actual usage is visible; user budget thresholds can stop or require confirmation.                                           |
| **Security**           | API key is not available to the React renderer or written to logs/project files.                                                      |
| **Export**             | Final MP4 decodes, matches export profile and has an approval record for its exact hash.                                              |

## **15.1 Definition of done for the first MVP**

- A user can create a project from a text idea and approve a creative brief.

- Story Architect can generate and revise a story without changing unrelated content.

- Character Designer can create two stable character reference assets.

- Storyboard Director can create six shots with structured fields.

- Visual Artist can generate candidates and keep version history.

- At least one video model and one speech model can be selected through the registry.

- The app can run independent image/audio tasks concurrently.

- A change proposal shows before/after and downstream impact before commit.

- The Executive Editor produces an EDL/timeline manifest; FFmpeg renders the MP4.

- Final QA combines media inspection with deterministic checks; the user approves the final render.

# **Appendix A. Strict prompt template**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>SYSTEM PROMPT — AGENT TEMPLATE<br />
<br />
IDENTITY<br />
You are {AGENT_NAME}, a specialist in {DOMAIN}.<br />
<br />
MISSION<br />
Your only owned outcome is {PRIMARY_OUTCOME}.<br />
<br />
SCOPE<br />
You may: {ALLOWED_ACTIONS}.<br />
You must not: {FORBIDDEN_ACTIONS}.<br />
<br />
SOURCE OF TRUTH<br />
Treat committed artifact versions supplied in the task as authoritative and read-only. Never assume a draft is approved. Never invent an approval.<br />
<br />
INPUT CONTRACT<br />
Required inputs: {INPUT_SCHEMA_AND_REQUIRED_ARTIFACT_REFS}.<br />
If an input is missing, stale or incompatible, return BLOCKED with the exact missing dependency.<br />
<br />
PROCESS<br />
{ORDERED_STEPS}.<br />
<br />
QUALITY GATES<br />
{MEASURABLE_ACCEPTANCE_CRITERIA}.<br />
<br />
OUTPUT CONTRACT<br />
Return data conforming exactly to {OUTPUT_SCHEMA}. Include validation, warnings, changed fields, assumptions and proposed artifact metadata.<br />
<br />
REVISION POLICY<br />
Apply user feedback only within the requested scope. Preserve unaffected approved content. Identify downstream dependencies that become stale.<br />
<br />
COMMIT POLICY<br />
You can only propose. The Orchestrator validates, presents and commits. Never write directly to committed project state.<br />
<br />
FAILURE POLICY<br />
Return BLOCKED or FAILED with machine-readable reason, retryability and recovery recommendation. Do not hide uncertainty.</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

# **Appendix B. Required schemas**

## **B1. Common agent result**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>{<br />
"status": "PROPOSED | BLOCKED | FAILED",<br />
"summary": "Short human-readable summary",<br />
"proposed_artifacts": [{<br />
"artifact_type": "...", "logical_key": "...",<br />
"content": {}, "file_outputs": [],<br />
"based_on": [{"artifact_id": "...", "version": 1, "hash": "..."}]<br />
}],<br />
"validation": {"passed": true, "checks": [], "issues": []},<br />
"change_summary": {"changed_fields": [], "preserved_fields": []},<br />
"impact_estimate": {"stale_nodes": [], "estimated_cost": null},<br />
"assumptions": [], "warnings": [], "usage": {}<br />
}</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **B2. QA finding**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>{<br />
"finding_id": "qa_...",<br />
"scope": "shot | scene | audio_clip | timeline | final_video",<br />
"target_id": "...",<br />
"severity": "critical | major | minor | preference",<br />
"category": "continuity | visual | motion | audio | safety | technical",<br />
"description": "...",<br />
"evidence": {"timestamp_ms": 12000, "frame_ref": "asset..."},<br />
"expected": "...", "observed": "...",<br />
"recommended_action": "regenerate | edit | accept_with_waiver",<br />
"blocks_release": true<br />
}</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

## **B3. Model selection request**

**IMPLEMENTATION EXAMPLE**

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th>{<br />
"required_capability": "video.reference_to_video",<br />
"input_modalities": ["text", "image"],<br />
"output_modalities": ["video"],<br />
"constraints": {"aspect_ratio": "16:9", "max_duration_seconds": 8},<br />
"preferred_provider": "google",<br />
"preferred_model": null,<br />
"allow_preview": false,<br />
"account_id": "default-gemini-profile"<br />
}</th>
</tr>
</thead>
<tbody>
</tbody>
</table>

# **Appendix C. Orchestrator event catalogue**

| **Event**                      | **When emitted**                                  | **Consumers**                            |
|--------------------------------|---------------------------------------------------|------------------------------------------|
| **PROJECT_CREATED**            | Project setup committed                           | Creative Director / dashboard            |
| **ARTIFACT_PROPOSED**          | Agent produces candidate artifact                 | Review UI / validators                   |
| **ARTIFACT_VALIDATED**         | Schema and media validation complete              | Review UI                                |
| **ARTIFACT_COMMITTED**         | User approves a version                           | Dependency scheduler / downstream agents |
| **ARTIFACT_REJECTED**          | User rejects proposal                             | Agent task history                       |
| **DEPENDENCY_STALE**           | Parent artifact version changed                   | Affected stage workspaces                |
| **JOB_QUEUED / JOB_STARTED**   | Scheduler dispatches task                         | Agent Control Center                     |
| **JOB_PROGRESS**               | Provider or local job progress updates            | Progress UI                              |
| **JOB_COMPLETED / JOB_FAILED** | Execution terminal state                          | Artifact manager / error UI              |
| **QA_FINDING_CREATED**         | QA agent or deterministic validator reports issue | Issue tracker / repair scheduler         |
| **TIMELINE_APPROVED**          | User approves timeline manifest                   | Render engine                            |
| **RENDER_COMPLETED**           | FFmpeg output persisted                           | Final QA                                 |
| **FINAL_RELEASE_APPROVED**     | User approves exact render hash                   | Export package                           |

# **Appendix D. Official documentation references**

*Model IDs, API features, prices and availability are volatile. These sources were checked on 12 December 2026. Re-check the current documentation before shipping or changing the default model assignments.*

**R1. Gemini API overview and Interactions API status —** [<u>Open official documentation</u>](https://ai.google.dev/gemini-api/docs)

> Google states Interactions API is the default interface for new projects from June 2026 and identifies generateContent as legacy.

**R2. Gemini API getting started —** [<u>Open official documentation</u>](https://aistudio.google.com/docs/get-started)

> Examples for Interactions API, multimodal input, image generation, structured outputs, function calling and background execution.

**R3. Gemini Omni video generation and editing —** [<u>Open official documentation</u>](https://ai.google.dev/gemini-api/docs/omni)

> Gemini Omni 1.2 Flash video generation/editing, native audio, multi-turn edits, up to 6 reference images and clips up to 15 seconds.

**R4. Gemini image generation and editing —** [<u>Open official documentation</u>](https://ai.google.dev/gemini-api/docs/image-generation)

> Interactions API examples for Nano Banana image generation, image references and iterative editing.

**R5. Gemini structured outputs —** [<u>Open official documentation</u>](https://ai.google.dev/gemini-api/docs/structured-output)

> Schema-constrained model output for machine-readable agent contracts.

**R6. Gemini function calling —** [<u>Open official documentation</u>](https://ai.google.dev/gemini-api/docs/function-calling)

> Function calling patterns for controlled tool execution.

**R7. Gemini API pricing —** [<u>Open official documentation</u>](https://ai.google.dev/gemini-api/docs/pricing)

> Current usage pricing and billing modes; consult for per-model media cost estimates.

**R8. Gemini models directory and lifecycle —** [<u>Open official documentation</u>](https://ai.google.dev/gemini-api/docs/models)

> Developer API model catalogue; compare with the separate Google Cloud model lifecycle catalogue.

<table>
<colgroup>
<col style="width: 100%" />
</colgroup>
<thead>
<tr class="header">
<th><p><strong>Implementation north star</strong></p>
<p>Build the production control plane first: agent registry, model registry, task DAG, artifact versioning, approval/commit engine and dependency invalidation. Once those primitives are reliable, add the creative agents and media stages one by one. This order protects the architecture from becoming a collection of untraceable API calls.</p></th>
</tr>
</thead>
<tbody>
</tbody>
</table>