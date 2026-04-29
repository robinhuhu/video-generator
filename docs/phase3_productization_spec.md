# Video Generator Phase 3 Productization Spec

Version: v1.0
Date: 2026-03-15
Scope: Template System, Auto Shot Duration, BGM Auto Ducking, Intro/Outro Templates, Minimal Test Suite and CI

## 1. Objectives

### 1.1 Product Objectives
- Standardize output quality via reusable templates.
- Increase throughput by automating repetitive timeline/audio tasks.
- Keep creative control by supporting per-project and per-scene overrides.
- Make releases safe with automated regression checks.

### 1.2 Non-Goals (Phase 3)
- No cloud multi-tenant architecture in this phase.
- No distributed render farm in this phase.
- No full asset marketplace backend in this phase.

## 2. Architecture Changes

### 2.1 New Modules
- `services/template_engine.py`: manage template registry, resolve inheritance, validate template schema.
- `services/pacing_engine.py`: auto duration allocation for scenes.
- `services/audio_ducking.py`: build ducking gain envelope and ffmpeg filter expression.
- `services/intro_outro_engine.py`: materialize intro/outro scenes from templates.
- `services/config_schema.py`: central JSON schema validation for project and template payloads.

### 2.2 Existing Module Touchpoints
- `app.py`
  - Add template CRUD and apply APIs.
  - Add preview API for pacing and ducking effects.
  - Extend generate API with template selection and automation switches.
- `services/video_engine.py`
  - Accept resolved transition pack.
  - Inject ducking filter chain when enabled.
  - Prepend/append intro/outro scene clips.
- `services/subtitle_engine.py`
  - Accept resolved subtitle style profile.

## 3. Data Model and Config Schema

## 3.1 Folder Layout
- `templates/presets/`
  - `subtitle/*.json`
  - `transition/*.json`
  - `pacing/*.json`
  - `intro_outro/*.json`
- `projects/<project_id>/config.json`
  - Stores references + overrides, not full duplicated presets.

## 3.2 Template Entity (Shared)
```json
{
  "id": "subtitle_cn_karaoke_v1",
  "name": "CN Karaoke Clean",
  "type": "subtitle",
  "version": 1,
  "tags": ["cn", "karaoke", "clean"],
  "base_template_id": null,
  "config": {},
  "created_at": "2026-03-15T10:00:00+08:00",
  "updated_at": "2026-03-15T10:00:00+08:00",
  "enabled": true
}
```

## 3.3 Project Template Selection
```json
{
  "template_refs": {
    "subtitle": "subtitle_cn_karaoke_v1",
    "transition": "transition_smooth_story_v1",
    "pacing": "pacing_balanced_v1",
    "intro_outro": "intro_outro_brand_minimal_v1"
  },
  "template_overrides": {
    "subtitle": {
      "font_size": 58,
      "margin_v": 220
    },
    "pacing": {
      "target_total_duration_sec": 75
    }
  }
}
```

## 3.4 Subtitle Template Schema
```json
{
  "font_name": "Microsoft YaHei",
  "font_size": 56,
  "margin_l": 40,
  "margin_r": 40,
  "margin_v": 180,
  "primary_color": "FFFFFF",
  "highlight_color": "00D4FF",
  "outline_color": "000000",
  "outline": 3,
  "shadow": 1,
  "max_chars_per_line": 14,
  "line_break_policy": "punctuation_first",
  "karaoke_mode": true
}
```

## 3.5 Transition Pack Schema
```json
{
  "default_transition": "fade",
  "default_transition_duration": 0.8,
  "allowed_transitions": ["fade", "slideup", "dissolve", "radial"],
  "rules": {
    "high_energy": {"transition": "slideup", "duration": 0.5},
    "normal": {"transition": "fade", "duration": 0.8},
    "calm": {"transition": "dissolve", "duration": 1.0}
  }
}
```

## 3.6 Pacing Preset Schema
```json
{
  "min_scene_sec": 1.8,
  "max_scene_sec": 12.0,
  "speech_factor": 1.05,
  "pause_bonus_by_punctuation": {
    "comma": 0.15,
    "period": 0.35,
    "question": 0.35,
    "exclamation": 0.35
  },
  "dialogue_turn_bonus": 0.2,
  "keyword_bonus": 0.25,
  "transition_guard_sec": 0.4,
  "target_total_duration_sec": null,
  "mode": "balanced"
}
```

## 3.7 Intro/Outro Template Schema
```json
{
  "intro": {
    "enabled": true,
    "duration_sec": 2.0,
    "background": "gradient_navy",
    "title_text": "{{project.title}}",
    "subtitle_text": "{{project.subtitle}}",
    "logo_path": "",
    "sfx_path": "",
    "animation": "fade_up"
  },
  "outro": {
    "enabled": true,
    "duration_sec": 2.5,
    "background": "solid_dark",
    "title_text": "感谢观看",
    "cta_text": "点赞 + 关注，获取更多内容",
    "account_text": "{{project.author}}",
    "animation": "fade_in"
  }
}
```

## 4. API Design

## 4.1 Template APIs
1. `GET /api/templates?type=subtitle|transition|pacing|intro_outro`
- Return available templates and metadata.

2. `POST /api/templates`
- Create template.
- Request body: shared template structure.

3. `PUT /api/templates/<template_id>`
- Update template config.

4. `POST /api/projects/<project_id>/apply-templates`
- Apply template refs and optional overrides to project config.

Request example:
```json
{
  "template_refs": {
    "subtitle": "subtitle_cn_karaoke_v1",
    "transition": "transition_smooth_story_v1",
    "pacing": "pacing_balanced_v1",
    "intro_outro": "intro_outro_brand_minimal_v1"
  },
  "overrides": {
    "subtitle": {"font_size": 60}
  }
}
```

## 4.2 Auto Pacing APIs
1. `POST /api/projects/<project_id>/pacing/preview`
- Input: current scenes and selected pacing preset.
- Output: recommended durations and reason per scene.

Response example:
```json
{
  "scene_recommendations": [
    {
      "scene_index": 0,
      "current_duration": 5.0,
      "recommended_duration": 6.3,
      "reasons": ["tts_base=5.4", "period_bonus=0.35", "dialogue_turn_bonus=0.2"]
    }
  ],
  "estimated_total_duration": 72.4
}
```

2. `POST /api/projects/<project_id>/pacing/apply`
- Persist recommended durations to project scenes.
- Supports partial apply with scene indices.

## 4.3 Ducking APIs
1. `POST /api/projects/<project_id>/ducking/preview`
- Input: ducking parameters and selected scenes.
- Output: gain envelope summary.

Request example:
```json
{
  "enabled": true,
  "ducking_db": -12,
  "attack_ms": 120,
  "release_ms": 250,
  "threshold_db": -28
}
```

2. `POST /api/projects/<project_id>/ducking/apply`
- Save ducking config to project.

## 4.4 Generation API Extension
- Existing: `POST /api/projects/<project_id>/generate`
- Extend payload:
```json
{
  "enable_subtitles": true,
  "template_refs": {
    "subtitle": "subtitle_cn_karaoke_v1",
    "transition": "transition_smooth_story_v1",
    "pacing": "pacing_balanced_v1",
    "intro_outro": "intro_outro_brand_minimal_v1"
  },
  "automation": {
    "auto_pacing": true,
    "auto_ducking": true,
    "include_intro_outro": true
  }
}
```

## 5. Core Algorithms

## 5.1 Auto Shot Duration Allocation
Steps:
1. Base duration:
- if scene has `dialogues`: use multi-role TTS result duration.
- else use scene script TTS duration.
- if no script: fallback to existing duration.

2. Feature adjustments:
- Punctuation bonus from preset map.
- Dialogue turn bonus (`num_dialogue_turns - 1` times factor).
- Keyword bonus when matched in configurable keyword set.

3. Clamp:
- keep within `[min_scene_sec, max_scene_sec]`.

4. Transition guard:
- ensure `scene_duration > transition_duration + transition_guard_sec`.

5. Global normalize (optional):
- if `target_total_duration_sec` set, scale all scene durations proportionally,
  then clamp again and redistribute remainder.

## 5.2 BGM Auto Ducking
v1 approach:
1. Build voice active segments from subtitle word timestamps (`offset_ms`, `duration_ms`).
2. Merge adjacent speech segments with small gap threshold (e.g. 120ms).
3. Generate sidechain compression filter:
- Preferred: `sidechaincompress` with voice track as sidechain input.
- Backup: piecewise `volume` automation using `enable='between(t,start,end)'`.
4. Audio chain order:
- `voice_mix -> loudnorm(optional) -> bgm_ducking -> final_amix`.

Suggested defaults:
- ducking gain: `-12 dB`
- attack: `120 ms`
- release: `250 ms`
- ratio: `6:1`

## 5.3 Intro/Outro Materialization
1. Resolve template variables from project metadata.
2. Render intro/outro cards via PIL first (v1 static image + motion from existing Ken Burns).
3. Auto-generate optional short TTS for intro/outro text.
4. Insert intro scene at index 0 and outro scene at end for composition only.
5. Keep source project scene list unchanged unless user opts to persist.

## 6. Frontend UX Spec

## 6.1 New Panels
1. Template Panel
- dropdowns for subtitle/transition/pacing/intro-outro.
- buttons: `Preview`, `Apply to All`, `Save as New Template`.

2. Pacing Panel
- mode select: `Conservative`, `Balanced`, `Aggressive`.
- button: `Generate Duration Suggestions`.
- table: current vs recommended, with checkboxes.
- actions: `Apply Selected`, `Apply All`.

3. Audio Panel
- ducking switch.
- controls: ducking dB, attack/release, threshold.
- mini chart preview (simple timeline bars for voice vs bgm gain).

4. Intro/Outro Panel
- toggle intro, toggle outro.
- title/subtitle/cta variable preview.
- select style template.

## 6.2 Interaction Rules
- Any template change marks project dirty.
- Generating video uses the resolved effective config snapshot.
- User scene-level manual edits always override template defaults.

## 7. Testing Strategy

## 7.1 Minimal Test Suite
1. API tests (`tests/api/`)
- create/list/get/update/delete project.
- apply templates and validate config persistence.
- pacing preview/apply round trip.
- ducking preview/apply round trip.

2. TTS tests (`tests/tts/`)
- single-role response contract.
- multi-role response contract.
- timestamp monotonicity and positive durations.

3. FFmpeg command tests (`tests/video/`)
- command snapshot for:
  - single scene without subtitles,
  - multi-scene with transition pack,
  - with ducking enabled,
  - with intro/outro enabled.
- Validate command contains expected filters and mappings.

4. Smoke test (`tests/smoke/`)
- mini 3-scene fixture end-to-end render.
- assert output file exists and duration in expected range.

## 7.2 Test Tooling
- `pytest`
- `pytest-mock`
- `coverage`
- Optional: `approvaltests` for command snapshots.

## 7.3 CI Pipeline (GitHub Actions)
Create `.github/workflows/ci.yml`:
1. job `lint`
- run `ruff` + `black --check`

2. job `unit_integration`
- install dependencies
- run `pytest -m "not smoke" --maxfail=1 --disable-warnings`
- upload coverage artifact

3. job `smoke_nightly` (scheduled)
- run smoke marker tests with ffmpeg available
- upload rendered sample artifact for manual QA

Branch policy:
- require `lint` and `unit_integration` pass before merge.

## 8. Milestones

## M1 (Week 1-2): Template System v1
- template storage + CRUD + apply APIs
- subtitle/transition/pacing templates supported
- frontend template panel

## M2 (Week 3-4): Auto Pacing v1
- pacing engine + preview/apply APIs
- frontend recommendation table

## M3 (Week 5-6): Ducking + Intro/Outro v1
- ducking pipeline in audio merge
- intro/outro template rendering and composition

## M4 (Week 7-8): Testing + CI
- minimal test suite complete
- CI gates enabled
- nightly smoke enabled

## 9. Acceptance Criteria
- A project can switch among at least 3 subtitle templates with visible output difference.
- Auto pacing can produce recommendations for all scenes and apply selected rows.
- Ducking clearly lowers BGM during speech and restores after speech.
- Intro/outro can be enabled independently and render correctly.
- CI blocks merge on API/algorithm regressions.

## 10. Risks and Mitigations
- Risk: ffmpeg filter complexity causes platform-specific failures.
- Mitigation: keep fallback path and snapshot tests per OS flavor.

- Risk: over-automation harms creator control.
- Mitigation: all automation outputs are preview-first and reversible.

- Risk: template drift breaks old projects.
- Mitigation: template version pinning + explicit migration command.
