/**
 * VideoForge - 视频生成工具前端逻辑
 */

// ============ State ============
let currentProjectId = null;
let uploadedImages = []; // [{path, name, url}]
let scenes = [];         // [{image, script, duration, ken_burns, transition, transition_duration}]
let activeSceneIndex = -1;
let lastPacingRecommendations = [];
let lastTtsFitConfig = null;
let lastDuckingPreview = null;
let progressHistoryItems = [];
let progressHistoryFilterValue = 'all';
let progressHistorySearchValue = '';
let titleDragState = null;
let historyState = { undo_count: 0, redo_count: 0 };
let projectSaveTimer = null;
let renderPlanCache = null;
let partialRenderSuggestionCache = null;
let changedSceneSuggestionSet = new Set();
let isABPreviewMode = false;
let abSyncBound = false;
let abSyncLock = false;
let versionCompareCache = null;
let saveState = 'idle';
let importIssues = [];
let selectedIssueIds = new Set();
let timelineDragState = null;
let timelineBoxSelectState = null;
let timelineBoxSelectEnabled = false;
let selectedTimelineScenes = new Set();
let latestAsrSuggestions = null;
let subtitleEditorLoadedItems = [];
let subtitleQcUndoSnapshot = null;
let subtitleDiffRows = [];
let subtitleDiffConfirmed = new Set();
let subtitleDiffShowPendingOnly = false;
let subtitleDiffPersistTimer = null;
let storyVideoConfig = null;
let storyboardDraft = [];
let storyStylePresets = [];
let storyImageProviders = [];
let storyImageUploadSceneId = '';
const I2V_MOTION_PRESETS = [
    ['slow_push', '缓慢推进'],
    ['slow_pull', '缓慢拉远'],
    ['pan_left', '镜头左移'],
    ['pan_right', '镜头右移'],
    ['subject_breathing', '主体微动'],
    ['ambient_flow', '背景流动'],
    ['dramatic_parallax', '视差层次'],
];
const AUTO_PARTIAL_MAX_RATIO = 0.7;

// ============ DOM Refs ============
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const imageInput = $('#imageInput');
const imageUploadZone = $('#imageUploadZone');
const imageList = $('#imageList');
const bgmInput = $('#bgmInput');
const bgmUploadZone = $('#bgmUploadZone');
const bgmInfo = $('#bgmInfo');
const bgmName = $('#bgmName');
const bgmVolume = $('#bgmVolume');
const bgmVolumeLabel = $('#bgmVolumeLabel');
const btnPreviewMixSample = $('#btnPreviewMixSample');
const bgmLibrarySelect = $('#bgmLibrarySelect');
const btnApplyLibraryBgm = $('#btnApplyLibraryBgm');
const sceneListEl = $('#sceneList');
const btnAddScene = $('#btnAddScene');
const storyTitle = $('#storyTitle');
const storyStyle = $('#storyStyle');
const storyTargetDuration = $('#storyTargetDuration');
const storyCopy = $('#storyCopy');
const storyCustomStyle = $('#storyCustomStyle');
const storyNegativePrompt = $('#storyNegativePrompt');
const storyCharacterProfiles = $('#storyCharacterProfiles');
const storyReferenceAssetIds = $('#storyReferenceAssetIds');
const btnPlanStoryboard = $('#btnPlanStoryboard');
const btnApplyStoryboard = $('#btnApplyStoryboard');
const storyboardDraftList = $('#storyboardDraftList');
const storyPlanStatus = $('#storyPlanStatus');
const storyImageProvider = $('#storyImageProvider');
const storyImageCandidateCount = $('#storyImageCandidateCount');
const storyImageEndpoint = $('#storyImageEndpoint');
const storyImageApiKey = $('#storyImageApiKey');
const storyImageModel = $('#storyImageModel');
const storyImageQuality = $('#storyImageQuality');
const storyRemoteProviderFields = $('#storyRemoteProviderFields');
const btnGenerateStoryImages = $('#btnGenerateStoryImages');
const storyImageStatus = $('#storyImageStatus');
const storyImageCandidateList = $('#storyImageCandidateList');
const storySceneImageUpload = $('#storySceneImageUpload');
const btnRenderStoryPreview = $('#btnRenderStoryPreview');
const btnRenderStoryFinal = $('#btnRenderStoryFinal');
const storyRenderVoiceover = $('#storyRenderVoiceover');
const storyRenderCaptions = $('#storyRenderCaptions');
const storyRenderStatus = $('#storyRenderStatus');
const storyRenderDownload = $('#storyRenderDownload');
const storyVoiceoverInput = $('#storyVoiceoverInput');
const btnUploadStoryVoiceover = $('#btnUploadStoryVoiceover');
const storyVoiceoverInfo = $('#storyVoiceoverInfo');
const storyVoiceoverFitMode = $('#storyVoiceoverFitMode');
const btnFitStoryVoiceover = $('#btnFitStoryVoiceover');
const storyVoiceoverEditor = $('#storyVoiceoverEditor');
const storyVoiceoverPlayer = $('#storyVoiceoverPlayer');
const storyVoiceoverTrimStart = $('#storyVoiceoverTrimStart');
const storyVoiceoverTrimEnd = $('#storyVoiceoverTrimEnd');
const storyVoiceoverOffset = $('#storyVoiceoverOffset');
const storyVoiceoverVolume = $('#storyVoiceoverVolume');
const storyVoiceoverFadeIn = $('#storyVoiceoverFadeIn');
const storyVoiceoverFadeOut = $('#storyVoiceoverFadeOut');
const storyVoiceoverTrimStartLabel = $('#storyVoiceoverTrimStartLabel');
const storyVoiceoverTrimEndLabel = $('#storyVoiceoverTrimEndLabel');
const storyVoiceoverOffsetLabel = $('#storyVoiceoverOffsetLabel');
const storyVoiceoverVolumeLabel = $('#storyVoiceoverVolumeLabel');
const storyVoiceoverFadeInLabel = $('#storyVoiceoverFadeInLabel');
const storyVoiceoverFadeOutLabel = $('#storyVoiceoverFadeOutLabel');
const storyVoiceoverTrimStartMarker = $('#storyVoiceoverTrimStartMarker');
const storyVoiceoverTrimEndMarker = $('#storyVoiceoverTrimEndMarker');
const btnBuildStoryPublishPackage = $('#btnBuildStoryPublishPackage');
const storyPublishStatus = $('#storyPublishStatus');
const storyPublishCopy = $('#storyPublishCopy');
const storyPublishDownload = $('#storyPublishDownload');
const btnGenerate = $('#btnGenerate');
const btnCancelGeneration = $('#btnCancelGeneration');
const btnPauseQueue = $('#btnPauseQueue');
const btnResumeQueue = $('#btnResumeQueue');
const partialRenderSelectedOnly = $('#partialRenderSelectedOnly');
const partialRenderMode = $('#partialRenderMode');
const renderStrategyHint = $('#renderStrategyHint');
const btnDownload = $('#btnDownload');
const btnExportDraft = $('#btnExportDraft');
const draftExportSelectedOnly = $('#draftExportSelectedOnly');
const btnOpenDraftFolder = $('#btnOpenDraftFolder');
const btnNewProject = $('#btnNewProject');
const btnPreviewTts = $('#btnPreviewTts');
const btnPreviewLeadTts = $('#btnPreviewLeadTts');
const btnPreviewLeadTtsAB = $('#btnPreviewLeadTtsAB');
const ttsPreviewSentenceCount = $('#ttsPreviewSentenceCount');
const ttsPreviewVoiceB = $('#ttsPreviewVoiceB');
const asrSourceAudio = $('#asrSourceAudio');
const asrAudioPath = $('#asrAudioPath');
const asrMode = $('#asrMode');
const asrServiceUrl = $('#asrServiceUrl');
const asrHotwords = $('#asrHotwords');
const asrCommand = $('#asrCommand');
const asrMaxChars = $('#asrMaxChars');
const asrWriteSceneScripts = $('#asrWriteSceneScripts');
const btnImportAsrSubtitles = $('#btnImportAsrSubtitles');
const btnAsrHealthCheck = $('#btnAsrHealthCheck');
const btnAsrTestRun = $('#btnAsrTestRun');
const btnApplyAsrSuggestions = $('#btnApplyAsrSuggestions');
const asrTestResult = $('#asrTestResult');
const btnOpenSubtitleEditor = $('#btnOpenSubtitleEditor');
const subtitleEditorPanel = $('#subtitleEditorPanel');
const subtitleEditorStats = $('#subtitleEditorStats');
const subtitleEditorText = $('#subtitleEditorText');
const subtitleEditorScope = $('#subtitleEditorScope');
const subtitleEditorSpeakerFilter = $('#subtitleEditorSpeakerFilter');
const subtitleEditorSceneHint = $('#subtitleEditorSceneHint');
const subtitleEditorShiftMs = $('#subtitleEditorShiftMs');
const subtitleEditorMinDurMs = $('#subtitleEditorMinDurMs');
const btnSubtitleEditorLoad = $('#btnSubtitleEditorLoad');
const btnSubtitleEditorMergeShort = $('#btnSubtitleEditorMergeShort');
const btnSubtitleEditorReflow = $('#btnSubtitleEditorReflow');
const btnSubtitleEditorSave = $('#btnSubtitleEditorSave');
const btnSubtitleShiftBack = $('#btnSubtitleShiftBack');
const btnSubtitleShiftForward = $('#btnSubtitleShiftForward');
const btnSubtitleFixOverlap = $('#btnSubtitleFixOverlap');
const btnSubtitleQcPreview = $('#btnSubtitleQcPreview');
const btnSubtitleQcApplySave = $('#btnSubtitleQcApplySave');
const btnSubtitleQcUndo = $('#btnSubtitleQcUndo');
const subtitleQcReport = $('#subtitleQcReport');
const subtitleQcDiff = $('#subtitleQcDiff');
const btnPacingPreview = $('#btnPacingPreview');
const btnPacingApply = $('#btnPacingApply');
const btnTtsFitPreview = $('#btnTtsFitPreview');
const btnTtsFitApply = $('#btnTtsFitApply');
const pacingMode = $('#pacingMode');
const pacingResults = $('#pacingResults');
const duckingEnabled = $('#duckingEnabled');
const duckingDb = $('#duckingDb');
const duckingThreshold = $('#duckingThreshold');
const duckingAttack = $('#duckingAttack');
const duckingRelease = $('#duckingRelease');
const duckingRatio = $('#duckingRatio');
const btnDuckingPreview = $('#btnDuckingPreview');
const btnDuckingApply = $('#btnDuckingApply');
const duckingResults = $('#duckingResults');
const duckingHint = $('#duckingHint');
const btnApplyDouyinPreset = $('#btnApplyDouyinPreset');
const projectPresetSelect = $('#projectPresetSelect');
const btnApplyProjectPreset = $('#btnApplyProjectPreset');
const btnApplyShortVideoFx = $('#btnApplyShortVideoFx');
const renderProfile = $('#renderProfile');
const subtitleSafePreview = $('#subtitleSafePreview');
const subtitleSafeOverlay = $('#subtitleSafeOverlay');
const subtitlePreviewOverlay = $('#subtitlePreviewOverlay');
const titlePreviewOverlay = $('#titlePreviewOverlay');
const qualityReport = $('#qualityReport');
const subtitleStyle = $('#subtitleStyle');
const subtitleFont = $('#subtitleFont');
const subtitleFontLibrarySelect = $('#subtitleFontLibrarySelect');
const btnApplyLibraryFont = $('#btnApplyLibraryFont');
const videoTitle = $('#videoTitle');
const videoTitleFont = $('#videoTitleFont');
const videoTitleX = $('#videoTitleX');
const videoTitleY = $('#videoTitleY');
const videoTitleXLabel = $('#videoTitleXLabel');
const videoTitleYLabel = $('#videoTitleYLabel');
const videoTitleFontSize = $('#videoTitleFontSize');
const videoTitleWidth = $('#videoTitleWidth');
const videoTitlePadding = $('#videoTitlePadding');
const videoTitleFontSizeLabel = $('#videoTitleFontSizeLabel');
const videoTitleWidthLabel = $('#videoTitleWidthLabel');
const videoTitlePaddingLabel = $('#videoTitlePaddingLabel');
const creatorUsername = $('#creatorUsername');
const ttsFallbackEnabled = $('#ttsFallbackEnabled');
const ttsFallbackVoices = $('#ttsFallbackVoices');
const i2vFallbackToStatic = $('#i2vFallbackToStatic');
const audioLufsTarget = $('#audioLufsTarget');
const audioTruePeakDb = $('#audioTruePeakDb');
const projectSelect = $('#projectSelect');
const btnUndo = $('#btnUndo');
const btnRedo = $('#btnRedo');
const btnSyncTimeline = $('#btnSyncTimeline');
const historyBadge = $('#historyBadge');
const saveStatusBadge = $('#saveStatusBadge');
const toastStack = $('#toastStack');
const importIssuePanel = $('#importIssuePanel');
const importIssueList = $('#importIssueList');
const btnCloseImportIssues = $('#btnCloseImportIssues');
const btnResolveSelectedIssues = $('#btnResolveSelectedIssues');
const btnReopenSelectedIssues = $('#btnReopenSelectedIssues');
const issueFilterScene = $('#issueFilterScene');
const issueFilterCode = $('#issueFilterCode');
const issueFilterLevel = $('#issueFilterLevel');
const issueFilterStatus = $('#issueFilterStatus');
const btnRefreshIssues = $('#btnRefreshIssues');
const preflightPanel = $('#preflightPanel');
const preflightSummary = $('#preflightSummary');
const preflightFixActions = $('#preflightFixActions');
const preflightIssueList = $('#preflightIssueList');
const btnClosePreflight = $('#btnClosePreflight');
const btnBatchI2VGenerate = $('#btnBatchI2VGenerate');
const btnRetryFailedI2V = $('#btnRetryFailedI2V');
const progressSection = $('#progressSection');
const progressBar = $('#progressBar');
const progressMessage = $('#progressMessage');
const btnClearProgressHistory = $('#btnClearProgressHistory');
const btnExportProgressSummary = $('#btnExportProgressSummary');
const btnExportProgressJson = $('#btnExportProgressJson');
const progressStages = $('#progressStages');
const progressQueues = $('#progressQueues');
const partialRenderSummary = $('#partialRenderSummary');
const progressLogs = $('#progressLogs');
const progressHistoryFilter = $('#progressHistoryFilter');
const progressHistorySearch = $('#progressHistorySearch');
const progressHistory = $('#progressHistory');
const totalDurationEl = $('#totalDuration');
const sceneCountEl = $('#sceneCount');
const timelineTrack = $('#timelineTrack');
const timelineSelectionCount = $('#timelineSelectionCount');
const timelineChangedHint = $('#timelineChangedHint');
const btnTimelineBatchMinus = $('#btnTimelineBatchMinus');
const btnTimelineBatchPlus = $('#btnTimelineBatchPlus');
const btnTimelineBoxSelect = $('#btnTimelineBoxSelect');
const btnTimelineSelectChanged = $('#btnTimelineSelectChanged');
const timelineRippleMode = $('#timelineRippleMode');
const timelineBatchTransition = $('#timelineBatchTransition');
const timelineBatchTransitionDur = $('#timelineBatchTransitionDur');
const btnTimelineApplyTransition = $('#btnTimelineApplyTransition');
const timelineBatchDurationSet = $('#timelineBatchDurationSet');
const timelineBatchMotion = $('#timelineBatchMotion');
const timelineBatchSubtitleStyle = $('#timelineBatchSubtitleStyle');
const btnTimelineApplyProps = $('#btnTimelineApplyProps');
const rerenderScope = $('#rerenderScope');
const videoPreview = $('#videoPreview');
const abPreviewWrap = $('#abPreviewWrap');
const videoPreviewCurrent = $('#videoPreviewCurrent');
const videoPreviewPrevious = $('#videoPreviewPrevious');
const btnToggleABPreview = $('#btnToggleABPreview');
const btnDownloadPrevious = $('#btnDownloadPrevious');
const versionCompareSummary = $('#versionCompareSummary');
const btnExportVersionCompare = $('#btnExportVersionCompare');
const previewArea = $('#previewArea');

// ============ Init ============
document.addEventListener('DOMContentLoaded', async () => {
    await loadResourceLibraries();
    await loadProjectPresets();
    await loadStoryVideoMeta();
    await loadStoryImageProviders();
    await loadProjects();
    await createNewProject();
    bindEvents();
    window.addEventListener('resize', updateTitlePreview);
    window.addEventListener('resize', updateSubtitlePreview);
    updateSubtitleSafeOverlay();
    updateTitlePreview();
    updateSubtitlePreview();
    resetQualityReport();
    renderProgressHistory();
});

// ============ API Helpers ============
async function api(url, options = {}) {
    const { silentMeta = false, ...fetchOptions } = options || {};
    const res = await fetch(url, fetchOptions);
    const data = await res.json();
    if (!silentMeta) applyServerMeta(data);
    return data;
}

async function apiPost(url, data, options = {}) {
    return api(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
        ...options,
    });
}

async function loadResourceLibraries() {
    try {
        const songResp = await api('/api/library/songs');
        const songs = Array.isArray(songResp?.songs) ? songResp.songs : [];
        if (bgmLibrarySelect) {
            const current = bgmLibrarySelect.value;
            bgmLibrarySelect.innerHTML = '<option value="">-- 请选择库内 BGM --</option>';
            songs.forEach((item) => {
                const opt = document.createElement('option');
                opt.value = item.id || '';
                opt.textContent = item.name || item.id || 'unknown';
                opt.dataset.path = item.path || '';
                bgmLibrarySelect.appendChild(opt);
            });
            if (current) bgmLibrarySelect.value = current;
        }
    } catch (e) {
        // Ignore; library folder may be empty at first run.
    }

    try {
        const fontResp = await api('/api/library/fonts');
        const fonts = Array.isArray(fontResp?.fonts) ? fontResp.fonts : [];
        if (subtitleFontLibrarySelect) {
            const current = subtitleFontLibrarySelect.value;
            subtitleFontLibrarySelect.innerHTML = '<option value="">-- 请选择库字体 --</option>';
            fonts.forEach((item) => {
                const opt = document.createElement('option');
                opt.value = item.id || '';
                opt.textContent = item.name || item.id || 'unknown';
                subtitleFontLibrarySelect.appendChild(opt);
                if (subtitleFont && !subtitleFont.querySelector(`option[value="${opt.value}"]`)) {
                    const subOpt = document.createElement('option');
                    subOpt.value = opt.value;
                    subOpt.textContent = `库字体 · ${item.name || opt.value}`;
                    subtitleFont.appendChild(subOpt);
                }
            });
            if (current) subtitleFontLibrarySelect.value = current;
        }
    } catch (e) {
        // Ignore; font library folder may be empty at first run.
    }
}

async function loadProjectPresets() {
    if (!projectPresetSelect) return;
    try {
        const resp = await api('/api/presets/projects');
        const presets = Array.isArray(resp?.presets) ? resp.presets : [];
        projectPresetSelect.innerHTML = '<option value="">-- 请选择预设 --</option>';
        presets.forEach((p) => {
            const opt = document.createElement('option');
            opt.value = p.id || '';
            opt.textContent = p.name || p.id || 'preset';
            if (p.description) opt.title = p.description;
            projectPresetSelect.appendChild(opt);
        });
    } catch (e) {
        // optional endpoint
    }
}

// ============ Project Management ============
async function loadProjects() {
    const projects = await api('/api/projects');
    projectSelect.innerHTML = '<option value="">新建项目</option>';
    projects.forEach(p => {
        const opt = document.createElement('option');
        opt.value = p.id;
        opt.textContent = `${p.name} (${p.scene_count}个分镜)`;
        projectSelect.appendChild(opt);
    });
}

async function createNewProject() {
    const data = await apiPost('/api/projects', { name: '' });
    currentProjectId = data.id;
    partialRenderSuggestionCache = null;
    changedSceneSuggestionSet = new Set();
    renderRenderStrategyHint();
    uploadedImages = [];
    scenes = [];
    importIssues = [];
    selectedIssueIds = new Set();
    selectedTimelineScenes = new Set();
    activeSceneIndex = -1;
    clearBatchIssues();
    if (preflightPanel) preflightPanel.style.display = 'none';
    renderImageList();
    renderScenes();
    updateTimeline();
    progressHistoryItems = [];
    renderProgressHistory();
    resetPacingResults();
    applyDuckingConfigToUI({});
    resetDuckingResults();
    resetQualityReport();
    updateDuckingHint();
    updateSubtitleSafeOverlay();
    updateTitlePreview();
    updateSubtitlePreview();
    await loadProjects();
    projectSelect.value = currentProjectId;
    if (projectSaveTimer) {
        clearTimeout(projectSaveTimer);
        projectSaveTimer = null;
    }
    renderPlanCache = null;
    setSaveStatus('idle', '未保存');
    await refreshHistoryState();
    await refreshPartialRenderSuggestionUI(true);
    setABPreviewMode(false);
    if (btnToggleABPreview) btnToggleABPreview.style.display = 'none';
    if (btnDownloadPrevious) btnDownloadPrevious.style.display = 'none';
    renderVersionCompareSummary(null, null);
    hydrateStoryVideoConfig(data.story_video || null);
    renderStoryImageCandidates();
    refreshStoryRenderOutputs().catch(() => {});
}

async function loadProject(projectId) {
    const data = await api(`/api/projects/${projectId}`);
    if (!data || data.error) return;
    currentProjectId = projectId;
    hydrateStoryVideoConfig(data.story_video || null);
    partialRenderSuggestionCache = null;
    changedSceneSuggestionSet = new Set();
    renderRenderStrategyHint();
    progressHistoryItems = Array.isArray(data.execution_history) ? data.execution_history : [];
    renderProgressHistory();
    importIssues = Array.isArray(data.import_issues) ? data.import_issues : [];
    selectedIssueIds = new Set();
    selectedTimelineScenes = new Set();
    latestAsrSuggestions = null;
    subtitleEditorLoadedItems = [];
    subtitleQcUndoSnapshot = null;
    subtitleDiffRows = [];
    subtitleDiffConfirmed.clear();
    subtitleDiffShowPendingOnly = false;
    if (subtitleDiffPersistTimer) {
        clearTimeout(subtitleDiffPersistTimer);
        subtitleDiffPersistTimer = null;
    }
    clearBatchIssues();
    if (preflightPanel) preflightPanel.style.display = 'none';
    let loadedScenes = (data.scenes || []).map(normalizeScene);
    try {
        const renderPlan = await api(`/api/projects/${projectId}/timeline/render-plan`);
        if (
            renderPlan &&
            renderPlan.ok &&
            renderPlan.source_mode === 'timeline' &&
            Array.isArray(renderPlan.scenes)
        ) {
            renderPlanCache = renderPlan;
            loadedScenes = renderPlan.scenes.map(normalizeScene);
        }
    } catch (e) {
        // Fallback to scenes from config when render-plan is unavailable.
    }
    scenes = loadedScenes;
    renderStoryImageCandidates();
    refreshStoryRenderOutputs().catch(() => {});
    if (scenes.length === 0) {
        activeSceneIndex = -1;
    } else {
        const order = getSceneDisplayOrder();
        activeSceneIndex = order.length > 0 ? order[0] : 0;
    }
    // Reconstruct uploaded images from scenes
    const imagePaths = new Set();
    scenes.forEach(s => { if (s.image) imagePaths.add(s.image); });
    uploadedImages = Array.from(imagePaths).map(p => ({
        path: p,
        name: p.split(/[\\/]/).pop(),
        url: `/api/image-file?path=${encodeURIComponent(p)}`,
    }));
    renderImageList();
    renderScenes();
    updateTimeline();
    resetPacingResults();

    // Restore settings
    if (data.tts_voice) {
        const voiceKey = Object.entries({
            xiaoxiao: 'zh-CN-XiaoxiaoNeural',
            xiaoyi: 'zh-CN-XiaoyiNeural',
            yunjian: 'zh-CN-YunjianNeural',
            yunxi: 'zh-CN-YunxiNeural',
            yunxia: 'zh-CN-YunxiaNeural',
            yunyang: 'zh-CN-YunyangNeural',
            xiaobei: 'zh-CN-liaoning-XiaobeiNeural',
            xiaoni: 'zh-CN-shaanxi-XiaoniNeural',
            hiugaai: 'zh-HK-HiuGaaiNeural',
            hiumaan: 'zh-HK-HiuMaanNeural',
            wanlung: 'zh-HK-WanLungNeural',
            hsiaochen: 'zh-TW-HsiaoChenNeural',
            hsiaoyu: 'zh-TW-HsiaoYuNeural',
            yunjhe: 'zh-TW-YunJheNeural',
        }).find(([k, v]) => v === data.tts_voice);
        if (voiceKey) $('#ttsVoice').value = voiceKey[0];
    }
    if (data.tts_rate) $('#ttsRate').value = data.tts_rate;
    if (data.tts_volume) $('#ttsVolume').value = data.tts_volume;
    if (data.tts_pitch) $('#ttsPitch').value = data.tts_pitch;
    if (data.bgm_volume) {
        bgmVolume.value = Math.round(data.bgm_volume * 100);
        bgmVolumeLabel.textContent = bgmVolume.value + '%';
    }
    if (data.bgm_path) {
        bgmName.textContent = data.bgm_path.split(/[\\/]/).pop();
        bgmInfo.style.display = 'flex';
        bgmUploadZone.style.display = 'none';
    } else {
        bgmInfo.style.display = 'none';
        bgmUploadZone.style.display = '';
    }
    if (renderProfile && data.render_profile) {
        renderProfile.value = data.render_profile;
    }
    const enableSubtitlesEl = document.getElementById('enableSubtitles');
    const subtitleOptionsEl = document.getElementById('subtitleOptions');
    const subFontSizeEl = document.getElementById('subFontSize');
    const subMarginSideEl = document.getElementById('subMarginSide');
    const subMarginBottomEl = document.getElementById('subMarginBottom');
    if (enableSubtitlesEl) {
        enableSubtitlesEl.checked = data.enable_subtitles !== false;
        if (subtitleOptionsEl) subtitleOptionsEl.style.display = enableSubtitlesEl.checked ? 'block' : 'none';
    }
    if (subFontSizeEl && data.font_size) subFontSizeEl.value = data.font_size;
    if (subMarginSideEl && data.margin_l !== undefined) subMarginSideEl.value = data.margin_l;
    if (subMarginBottomEl && data.margin_v !== undefined) subMarginBottomEl.value = data.margin_v;
    if (subtitleStyle && data.subtitle_style) {
        subtitleStyle.value = data.subtitle_style;
    }
    if (subtitleFont && data.subtitle_font) {
        subtitleFont.value = data.subtitle_font;
    }
    if (videoTitle) {
        videoTitle.value = data.video_title || '';
    }
    if (videoTitleFont && data.video_title_font) {
        videoTitleFont.value = data.video_title_font;
    }
    if (videoTitleX) {
        videoTitleX.value = data.video_title_x_pct ?? 50;
    }
    if (videoTitleY) {
        videoTitleY.value = data.video_title_y_pct ?? 8;
    }
    if (videoTitleFontSize) {
        videoTitleFontSize.value = data.video_title_font_size ?? 44;
    }
    if (videoTitleWidth) {
        videoTitleWidth.value = data.video_title_width_pct ?? 92;
    }
    if (videoTitlePadding) {
        videoTitlePadding.value = data.video_title_padding ?? 14;
    }
    if (creatorUsername) {
        creatorUsername.value = data.creator_username || '';
    }
    const asrCfg = data.asr_config || {};
    if (asrSourceAudio) asrSourceAudio.value = asrCfg.source_audio || 'final';
    if (asrAudioPath) asrAudioPath.value = asrCfg.audio_path || '';
    if (asrMaxChars) asrMaxChars.value = String(asrCfg.max_chars_per_line ?? 24);
    if (asrWriteSceneScripts) asrWriteSceneScripts.checked = !!asrCfg.write_scene_scripts;
    const vv = asrCfg.vibevoice || {};
    if (asrMode) asrMode.value = vv.mode || 'service';
    if (asrServiceUrl) asrServiceUrl.value = vv.service_url || '';
    if (asrCommand) asrCommand.value = vv.command || '';
    if (asrHotwords) asrHotwords.value = Array.isArray(vv.hotwords) ? vv.hotwords.join(',') : '';
    const diffState = data.subtitle_diff_state || {};
    const restoredRows = Array.isArray(diffState.rows) ? diffState.rows : [];
    subtitleDiffRows = restoredRows
        .map((r, idx) => ({
            key: String(r?.key || `row_${idx}`),
            line: Number(r?.line || idx + 1),
            label: String(r?.label || ''),
            desc: String(r?.desc || ''),
        }))
        .slice(0, 200);
    subtitleDiffConfirmed = new Set(
        (Array.isArray(diffState.confirmed_keys) ? diffState.confirmed_keys : [])
            .map((x) => String(x || ''))
            .filter(Boolean)
    );
    subtitleDiffShowPendingOnly = !!diffState.pending_only;
    if (subtitleEditorPanel) subtitleEditorPanel.style.display = 'none';
    if (btnOpenSubtitleEditor) btnOpenSubtitleEditor.textContent = '打开字幕微调';
    if (subtitleEditorStats) subtitleEditorStats.textContent = '统计：-';
    if (subtitleQcReport) subtitleQcReport.innerHTML = '<p class="text-muted">暂无质检报告</p>';
    renderSubtitleDiffPanel();
    if (ttsFallbackEnabled) {
        ttsFallbackEnabled.checked = data.tts_fallback_enabled !== false;
    }
    if (ttsFallbackVoices) {
        const voices = Array.isArray(data.tts_fallback_voices) ? data.tts_fallback_voices : [];
        ttsFallbackVoices.value = voices.join(',');
    }
    if (i2vFallbackToStatic) {
        i2vFallbackToStatic.checked = data.i2v_fallback_to_static !== false;
    }
    if (audioLufsTarget) {
        audioLufsTarget.value = String(data?.audio_config?.lufs_target ?? -16);
    }
    if (audioTruePeakDb) {
        audioTruePeakDb.value = String(data?.audio_config?.true_peak_db ?? -1.5);
    }
    applyDuckingConfigToUI(data.ducking_config || {});
    updateDuckingHint();
    updateSubtitleSafeOverlay();
    updateTitlePreview();
    updateSubtitlePreview();
    resetDuckingResults();
    resetQualityReport();
    if (projectSaveTimer) {
        clearTimeout(projectSaveTimer);
        projectSaveTimer = null;
    }
    renderBatchIssues(getFilteredImportIssues());
    await refreshRenderPlanSummary();
    await refreshHistoryState();
    await refreshPartialRenderSuggestionUI(true);
    setABPreviewMode(false);
    await refreshABPreviewAvailability();
    await refreshVersionCompareSummary();
}

async function saveProject() {
    if (!currentProjectId) return;
    setSaveStatus('saving');
    const resp = await fetch(`/api/projects/${currentProjectId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(getCurrentConfig()),
    });
    const data = await resp.json();
    applyServerMeta(data);
    if (!resp.ok) {
        setSaveStatus('error');
        throw new Error(data.error || 'save project failed');
    }
    await syncTimelineNow(false);
    await refreshRenderPlanSummary();
    setSaveStatus('synced');
    return data;
}

async function syncTimelineNow(showToastOnSuccess = true) {
    if (!currentProjectId) return null;
    setSaveStatus('saving', '同步中');
    const sync = await apiPost(
        `/api/projects/${currentProjectId}/timeline/sync-from-scenes`,
        {},
        { silentMeta: !showToastOnSuccess }
    );
    if (sync && sync.error) {
        setSaveStatus('error');
        showToast(`时间轴同步失败: ${sync.error}`, 'error');
        return sync;
    }
    await refreshRenderPlanSummary();
    setSaveStatus('synced');
    if (showToastOnSuccess) showToast('时间轴已同步', 'success');
    return sync;
}

function scheduleProjectSave(delay = 500) {
    if (!currentProjectId) return;
    renderPlanCache = null;
    partialRenderSuggestionCache = null;
    changedSceneSuggestionSet = new Set();
    renderRenderStrategyHint();
    renderPartialSuggestionHint();
    setSaveStatus('idle', '待保存');
    if (projectSaveTimer) {
        clearTimeout(projectSaveTimer);
    }
    projectSaveTimer = setTimeout(async () => {
        projectSaveTimer = null;
        try {
            await saveProject();
        } catch (e) {
            setSaveStatus('error');
            showToast(e.message || '保存失败', 'error');
        }
    }, delay);
}

function calculateEffectiveDuration(sceneList) {
    let totalDur = 0;
    (sceneList || []).forEach((s, i) => {
        totalDur += Number(s.duration || 5);
        if (i < sceneList.length - 1) {
            totalDur -= Number(s.transition_duration || 0.8);
        }
    });
    return Math.max(0, totalDur);
}

async function refreshRenderPlanSummary() {
    if (!currentProjectId) return;
    try {
        const plan = await api(`/api/projects/${currentProjectId}/timeline/render-plan`);
        if (!plan || plan.error || !Array.isArray(plan.scenes)) return;
        renderPlanCache = plan;
        const total = calculateEffectiveDuration(plan.scenes);
        if (totalDurationEl) totalDurationEl.textContent = total.toFixed(1);
        if (sceneCountEl) sceneCountEl.textContent = String(plan.scene_count ?? plan.scenes.length);
    } catch (e) {
        // Keep local values when render-plan fetch fails.
    }
}

function getCurrentConfig() {
    const enableSubtitles = document.getElementById('enableSubtitles');
    const subFontSize = document.getElementById('subFontSize');
    const subMarginSide = document.getElementById('subMarginSide');
    const subMarginBottom = document.getElementById('subMarginBottom');
    return {
        tts_voice: $('#ttsVoice').value,
        tts_rate: $('#ttsRate').value,
        tts_volume: $('#ttsVolume').value,
        tts_pitch: $('#ttsPitch').value,
        tts_fallback_enabled: ttsFallbackEnabled ? !!ttsFallbackEnabled.checked : true,
        tts_fallback_voices: ttsFallbackVoices
            ? String(ttsFallbackVoices.value || '')
                .split(',')
                .map((s) => s.trim())
                .filter(Boolean)
            : ['xiaoxiao', 'yunxi'],
        i2v_fallback_to_static: i2vFallbackToStatic ? !!i2vFallbackToStatic.checked : true,
        render_profile: renderProfile ? renderProfile.value : 'publish',
        enable_subtitles: enableSubtitles ? !!enableSubtitles.checked : true,
        font_size: subFontSize ? parseInt(subFontSize.value || '56', 10) : 56,
        margin_l: subMarginSide ? parseInt(subMarginSide.value || '40', 10) : 40,
        margin_v: subMarginBottom ? parseInt(subMarginBottom.value || '180', 10) : 180,
        subtitle_char_limit: 56,
        subtitle_style: subtitleStyle ? subtitleStyle.value : 'default',
        subtitle_font: subtitleFont ? subtitleFont.value : 'yahei',
        video_title: videoTitle ? videoTitle.value.trim() : '',
        video_title_font: videoTitleFont ? videoTitleFont.value : 'yahei',
        video_title_x_pct: videoTitleX ? parseInt(videoTitleX.value || '50') : 50,
        video_title_y_pct: videoTitleY ? parseInt(videoTitleY.value || '8') : 8,
        video_title_font_size: videoTitleFontSize ? parseInt(videoTitleFontSize.value || '44') : 44,
        video_title_width_pct: videoTitleWidth ? parseInt(videoTitleWidth.value || '92') : 92,
        video_title_padding: videoTitlePadding ? parseInt(videoTitlePadding.value || '14') : 14,
        creator_username: creatorUsername ? creatorUsername.value.trim() : '',
        bgm_volume: parseInt(bgmVolume.value) / 100,
        ducking_config: getDuckingPayload().ducking,
        audio_config: {
            lufs_target: audioLufsTarget ? Number(audioLufsTarget.value || -16) : -16,
            true_peak_db: audioTruePeakDb ? Number(audioTruePeakDb.value || -1.5) : -1.5,
            limiter_ceiling: 0.95,
        },
        asr_config: {
            provider: 'vibevoice',
            source_audio: asrSourceAudio ? String(asrSourceAudio.value || 'final') : 'final',
            audio_path: asrAudioPath ? String(asrAudioPath.value || '').trim() : '',
            max_chars_per_line: asrMaxChars ? Number(asrMaxChars.value || 24) : 24,
            write_scene_scripts: !!(asrWriteSceneScripts && asrWriteSceneScripts.checked),
            vibevoice: {
                mode: asrMode ? String(asrMode.value || 'service') : 'service',
                service_url: asrServiceUrl ? String(asrServiceUrl.value || '').trim() : '',
                command: asrCommand ? String(asrCommand.value || '').trim() : '',
                hotwords: asrHotwords
                    ? String(asrHotwords.value || '')
                        .split(',')
                        .map((s) => s.trim())
                        .filter(Boolean)
                    : [],
            },
        },
        subtitle_diff_state: currentSubtitleDiffStatePayload(),
        scenes: scenes,
    };
}

// ============ Copy-to-storyboard (phase 1) ============
async function loadStoryVideoMeta() {
    try {
        const data = await api('/api/story-video/meta', { silentMeta: true });
        storyStylePresets = Array.isArray(data?.styles) ? data.styles : [];
    } catch (e) {
        storyStylePresets = [];
    }
    if (storyStyle) {
        storyStyle.innerHTML = storyStylePresets.map((style) =>
            `<option value="${_escAttr(style.id)}">${_esc(style.name)}</option>`
        ).join('') || '<option value="handdrawn_diary">手绘日记漫画</option>';
    }
}

function defaultStoryVideoConfig() {
    return {
        source: { title: '', copy: '', platform: 'douyin', target_duration_sec: 60, ratio: '9:16' },
        visual: { style_preset_id: 'handdrawn_diary' },
    };
}

function hydrateStoryVideoConfig(config) {
    storyVideoConfig = config || defaultStoryVideoConfig();
    const source = storyVideoConfig.source || {};
    const visual = storyVideoConfig.visual || {};
    if (storyTitle) storyTitle.value = source.title || '';
    if (storyCopy) storyCopy.value = source.copy || '';
    if (storyTargetDuration) storyTargetDuration.value = source.target_duration_sec || 60;
    if (storyStyle) storyStyle.value = visual.style_preset_id || 'handdrawn_diary';
    if (storyCustomStyle) storyCustomStyle.value = visual.custom_style_prompt || '';
    if (storyNegativePrompt) storyNegativePrompt.value = visual.negative_prompt || '';
    if (storyCharacterProfiles) storyCharacterProfiles.value = (visual.character_profiles || []).map((profile) => `${profile.name || ''}：${profile.description || profile.appearance || ''}`.replace(/：$/, '')).filter(Boolean).join('\n');
    if (storyReferenceAssetIds) storyReferenceAssetIds.value = (visual.reference_asset_ids || []).join(', ');
    hydrateStoryVoiceover((storyVideoConfig.audio || {}));
    storyboardDraft = [];
    renderStoryboardDraft();
}

function parseStoryCharacterProfiles(value) {
    return String(value || '').split(/\r?\n/).map((line) => line.trim()).filter(Boolean).slice(0, 8).map((line) => {
        const parts = line.split(/[：:]/, 2);
        return { name: String(parts[0] || '').trim(), description: String(parts[1] || '').trim() };
    }).filter((profile) => profile.name || profile.description);
}

function hydrateStoryVoiceover(audio) {
    const uploaded = !!audio.voiceover_path;
    const duration = Math.max(0, Number(audio.voiceover_duration_sec || 0));
    if (storyVoiceoverFitMode) storyVoiceoverFitMode.value = audio.fit_mode || 'keep_timing';
    if (btnFitStoryVoiceover) btnFitStoryVoiceover.disabled = !uploaded;
    if (storyVoiceoverInfo) {
        storyVoiceoverInfo.textContent = uploaded
            ? `${audio.voiceover_name || '已上传配音'} · ${Number(audio.voiceover_duration_sec || 0).toFixed(1)} 秒`
            : '未上传，将按需使用 AI 旁白';
    }
    if (storyRenderVoiceover && uploaded) storyRenderVoiceover.checked = true;
    if (storyVoiceoverEditor) storyVoiceoverEditor.hidden = !uploaded;
    if (uploaded) {
        const values = {
            trimStart: Number(audio.voiceover_trim_start_sec || 0), trimEnd: Number(audio.voiceover_trim_end_sec || 0),
            offset: Number(audio.voiceover_offset_sec || 0), volume: Number(audio.voiceover_volume ?? 1),
            fadeIn: Number(audio.voiceover_fade_in_sec || 0), fadeOut: Number(audio.voiceover_fade_out_sec || 0),
        };
        if (storyVoiceoverPlayer) {
            storyVoiceoverPlayer.src = `/api/projects/${currentProjectId}/story-video/audio/voiceover/stream`;
            storyVoiceoverPlayer.dataset.trimEnd = String(values.trimEnd || 0);
        }
        [[storyVoiceoverTrimStart, values.trimStart, duration], [storyVoiceoverTrimEnd, values.trimEnd || duration, duration], [storyVoiceoverOffset, values.offset, 30], [storyVoiceoverVolume, values.volume, 2], [storyVoiceoverFadeIn, values.fadeIn, 10], [storyVoiceoverFadeOut, values.fadeOut, 10]].forEach(([input, value, max]) => {
            if (!input) return; input.max = String(Math.max(1, max)); input.value = String(Math.max(0, Math.min(Number(value), Number(input.max))));
        });
        renderStoryVoiceoverLabels();
    }
}

function renderStoryVoiceoverLabels() {
    const start = Number(storyVoiceoverTrimStart?.value || 0), end = Number(storyVoiceoverTrimEnd?.value || 0);
    if (storyVoiceoverTrimStartLabel) storyVoiceoverTrimStartLabel.textContent = `${start.toFixed(1)}s`;
    if (storyVoiceoverTrimEndLabel) storyVoiceoverTrimEndLabel.textContent = `${end.toFixed(1)}s`;
    if (storyVoiceoverOffsetLabel) storyVoiceoverOffsetLabel.textContent = `${Number(storyVoiceoverOffset?.value || 0).toFixed(1)}s`;
    if (storyVoiceoverVolumeLabel) storyVoiceoverVolumeLabel.textContent = `${Math.round(Number(storyVoiceoverVolume?.value ?? 1) * 100)}%`;
    if (storyVoiceoverFadeInLabel) storyVoiceoverFadeInLabel.textContent = `${Number(storyVoiceoverFadeIn?.value || 0).toFixed(1)}s`;
    if (storyVoiceoverFadeOutLabel) storyVoiceoverFadeOutLabel.textContent = `${Number(storyVoiceoverFadeOut?.value || 0).toFixed(1)}s`;
    const max = Math.max(1, Number(storyVoiceoverTrimStart?.max || 1));
    if (storyVoiceoverTrimStartMarker) storyVoiceoverTrimStartMarker.style.left = `${Math.min(100, start / max * 100)}%`;
    if (storyVoiceoverTrimEndMarker) storyVoiceoverTrimEndMarker.style.left = `${Math.min(100, end / max * 100)}%`;
    if (storyVoiceoverPlayer) storyVoiceoverPlayer.dataset.trimEnd = String(end || 0);
}

async function uploadStoryVoiceover() {
    const file = storyVoiceoverInput?.files?.[0];
    if (!currentProjectId || !file) return;
    const form = new FormData(); form.append('voiceover', file);
    try {
        if (storyVoiceoverInfo) storyVoiceoverInfo.textContent = '正在上传并检测时长…';
        const response = await fetch(`/api/projects/${currentProjectId}/story-video/audio/voiceover`, { method: 'POST', body: form });
        const data = await response.json();
        applyServerMeta(data);
        if (!response.ok) throw new Error(data.error || '配音上传失败');
        storyVideoConfig = { ...(storyVideoConfig || {}), audio: data.audio };
        hydrateStoryVoiceover(data.audio || {});
        showToast('整段配音已上传，渲染时会替代 AI 旁白', 'success');
    } catch (e) { showToast(e.message || '配音上传失败', 'error'); }
    finally { if (storyVoiceoverInput) storyVoiceoverInput.value = ''; }
}

async function updateStoryVoiceoverSettings() {
    if (!currentProjectId) return;
    const data = await fetch(`/api/projects/${currentProjectId}/story-video/audio`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            fit_mode: storyVoiceoverFitMode?.value || 'keep_timing',
            voiceover_trim_start_sec: Number(storyVoiceoverTrimStart?.value || 0),
            voiceover_trim_end_sec: Number(storyVoiceoverTrimEnd?.value || 0),
            voiceover_offset_sec: Number(storyVoiceoverOffset?.value || 0),
            voiceover_volume: Number(storyVoiceoverVolume?.value ?? 1),
            voiceover_fade_in_sec: Number(storyVoiceoverFadeIn?.value || 0),
            voiceover_fade_out_sec: Number(storyVoiceoverFadeOut?.value || 0),
        }),
    }).then((response) => response.json());
    if (data.error) throw new Error(data.error);
    storyVideoConfig = { ...(storyVideoConfig || {}), audio: data.audio };
    hydrateStoryVoiceover(data.audio || {});
}

async function fitStoryVoiceover() {
    try {
        await updateStoryVoiceoverSettings();
        if (storyVoiceoverFitMode?.value !== 'fit_to_voiceover') { showToast('已设置为保持当前镜头节奏', 'success'); return; }
        const data = await apiPost(`/api/projects/${currentProjectId}/story-video/audio/fit`, {});
        if (data.error) throw new Error(data.error);
        await loadProject(currentProjectId);
        showToast(`镜头时长已适配配音（${data.timeline_duration_sec} 秒）`, 'success');
    } catch (e) { showToast(e.message || '时长匹配失败', 'error'); }
}

function getStoryVideoPatch() {
    return {
        source: {
            title: String(storyTitle?.value || '').trim(),
            copy: String(storyCopy?.value || '').trim(),
            target_duration_sec: Number(storyTargetDuration?.value || 60),
        },
        visual: {
            style_preset_id: String(storyStyle?.value || 'handdrawn_diary'),
            custom_style_prompt: String(storyCustomStyle?.value || '').trim(),
            negative_prompt: String(storyNegativePrompt?.value || '').trim(),
            character_profiles: parseStoryCharacterProfiles(storyCharacterProfiles?.value),
            reference_asset_ids: String(storyReferenceAssetIds?.value || '').split(',').map((item) => item.trim()).filter(Boolean).slice(0, 3),
        },
    };
}

function updateStoryboardDraftFromInputs() {
    if (!storyboardDraftList) return;
    storyboardDraft.forEach((scene, index) => {
        const card = storyboardDraftList.querySelector(`[data-story-draft-index="${index}"]`);
        if (!card) return;
        scene.caption = String(card.querySelector('[data-field="caption"]')?.value || '').trim();
        scene.narration = String(card.querySelector('[data-field="narration"]')?.value || '').trim();
        scene.visual_prompt = String(card.querySelector('[data-field="visual_prompt"]')?.value || '').trim();
        scene.duration = Number(card.querySelector('[data-field="duration"]')?.value || 0);
    });
}

function renderStoryboardDraft() {
    if (!storyboardDraftList) return;
    const hasDraft = storyboardDraft.length > 0;
    storyboardDraftList.hidden = !hasDraft;
    if (btnApplyStoryboard) btnApplyStoryboard.disabled = !hasDraft;
    if (!hasDraft) {
        storyboardDraftList.innerHTML = '';
        if (storyPlanStatus) storyPlanStatus.textContent = '待输入文案';
        return;
    }
    const total = storyboardDraft.reduce((sum, scene) => sum + (Number(scene.duration) || 0), 0);
    if (storyPlanStatus) storyPlanStatus.textContent = `${storyboardDraft.length} 镜 · 约 ${total.toFixed(1)} 秒`;
    storyboardDraftList.innerHTML = storyboardDraft.map((scene, index) => `
        <article class="storyboard-draft-card" data-story-draft-index="${index}">
            <div class="storyboard-draft-head">
                <strong>分镜 ${index + 1}</strong>
                <span>
                    <button class="btn btn-ghost btn-xs" data-story-action="up" data-story-index="${index}" ${index === 0 ? 'disabled' : ''}>↑</button>
                    <button class="btn btn-ghost btn-xs" data-story-action="down" data-story-index="${index}" ${index === storyboardDraft.length - 1 ? 'disabled' : ''}>↓</button>
                    <button class="btn btn-ghost btn-xs" data-story-action="remove" data-story-index="${index}">×</button>
                </span>
            </div>
            <div class="storyboard-draft-fields">
                <label>画面字幕<textarea data-field="caption">${_esc(scene.caption || '')}</textarea></label>
                <label>旁白<textarea data-field="narration">${_esc(scene.narration || '')}</textarea></label>
                <label>时长（秒）<input data-field="duration" type="number" min="1.5" max="20" step="0.1" value="${Number(scene.duration || 0).toFixed(1)}"></label>
            </div>
            <label style="margin-top:8px;">图片提示词<textarea data-field="visual_prompt">${_esc(scene.visual_prompt || '')}</textarea></label>
        </article>
    `).join('');
    storyboardDraftList.querySelectorAll('[data-story-action]').forEach((button) => {
        button.addEventListener('click', () => {
            updateStoryboardDraftFromInputs();
            const index = Number(button.dataset.storyIndex);
            if (button.dataset.storyAction === 'remove') storyboardDraft.splice(index, 1);
            if (button.dataset.storyAction === 'up' && index > 0) [storyboardDraft[index - 1], storyboardDraft[index]] = [storyboardDraft[index], storyboardDraft[index - 1]];
            if (button.dataset.storyAction === 'down' && index < storyboardDraft.length - 1) [storyboardDraft[index + 1], storyboardDraft[index]] = [storyboardDraft[index], storyboardDraft[index + 1]];
            renderStoryboardDraft();
        });
    });
}

async function planStoryboardFromCopy() {
    if (!currentProjectId) return;
    if (!String(storyCopy?.value || '').trim()) {
        showToast('请先输入文案', 'error');
        return;
    }
    if (btnPlanStoryboard) btnPlanStoryboard.disabled = true;
    if (storyPlanStatus) storyPlanStatus.textContent = '正在拆分文案…';
    try {
        const data = await apiPost(`/api/projects/${currentProjectId}/story-video/storyboard/plan`, { story_video: getStoryVideoPatch() });
        if (data?.error) throw new Error(data.error);
        storyVideoConfig = data.story_video || storyVideoConfig;
        storyboardDraft = Array.isArray(data?.storyboard?.scenes) ? data.storyboard.scenes : [];
        renderStoryboardDraft();
        showToast('分镜草案已生成，可逐镜修改后确认', 'success');
    } catch (e) {
        storyboardDraft = [];
        renderStoryboardDraft();
        showToast(e.message || '分镜生成失败', 'error');
    } finally {
        if (btnPlanStoryboard) btnPlanStoryboard.disabled = false;
    }
}

async function applyStoryboardDraft() {
    if (!currentProjectId || storyboardDraft.length === 0) return;
    updateStoryboardDraftFromInputs();
    if (storyboardDraft.some((scene) => !scene.caption || !scene.narration || !(Number(scene.duration) >= 1.5))) {
        showToast('请补全每个分镜的字幕、旁白和时长', 'error');
        return;
    }
    if (btnApplyStoryboard) btnApplyStoryboard.disabled = true;
    try {
        const data = await apiPost(`/api/projects/${currentProjectId}/story-video/storyboard/apply`, {
            story_video: getStoryVideoPatch(),
            scenes: storyboardDraft,
        });
        if (data?.error) throw new Error(data.error);
        showToast(`已写入 ${data.scene_count} 个分镜，并同步时间轴`, 'success');
        await loadProject(currentProjectId);
    } catch (e) {
        showToast(e.message || '写入分镜失败', 'error');
    } finally {
        if (btnApplyStoryboard) btnApplyStoryboard.disabled = storyboardDraft.length === 0;
    }
}

async function loadStoryImageProviders() {
    try {
        const data = await api('/api/story-video/image-providers', { silentMeta: true });
        storyImageProviders = Array.isArray(data?.providers) ? data.providers : [];
    } catch (e) {
        storyImageProviders = [];
    }
    if (storyImageProvider) {
        storyImageProvider.innerHTML = storyImageProviders.map((provider) =>
            `<option value="${_escAttr(provider.id)}">${_esc(provider.name)}</option>`
        ).join('') || '<option value="demo_placeholder">演示占位图（本地）</option>';
        toggleRemoteImageProviderFields();
    }
}

function toggleRemoteImageProviderFields() {
    if (storyRemoteProviderFields) {
        const provider = String(storyImageProvider?.value || '');
        storyRemoteProviderFields.hidden = !['remote_http', 'openai_images'].includes(provider);
        if (provider === 'openai_images') {
            if (storyImageEndpoint) { storyImageEndpoint.value = ''; storyImageEndpoint.placeholder = 'OpenAI 使用固定官方 endpoint'; storyImageEndpoint.disabled = true; }
            if (storyImageModel && !storyImageModel.value) storyImageModel.value = 'gpt-image-2';
        } else if (storyImageEndpoint) {
            storyImageEndpoint.disabled = false; storyImageEndpoint.placeholder = '图片服务 endpoint';
        }
    }
}

function renderStoryImageCandidates() {
    if (!storyImageCandidateList) return;
    const storyScenes = scenes.filter((scene) => scene.story_scene_id);
    if (btnGenerateStoryImages) btnGenerateStoryImages.disabled = storyScenes.length === 0;
    if (storyImageStatus) storyImageStatus.textContent = storyScenes.length ? `${storyScenes.length} 个分镜待配图` : '等待分镜确认';
    if (!storyScenes.length) {
        storyImageCandidateList.innerHTML = '';
        return;
    }
    storyImageCandidateList.innerHTML = storyScenes.map((scene, order) => {
        const candidates = Array.isArray(scene.image_candidates) ? scene.image_candidates : [];
        const selectedId = scene.image_selected_candidate || '';
        const candidateHtml = candidates.map((candidate) => `
            <button class="story-image-candidate${candidate.id === selectedId ? ' selected' : ''}" data-image-select="${_escAttr(scene.story_scene_id)}" data-candidate-id="${_escAttr(candidate.id)}" title="选择此图片">
                <img src="${_getImgUrl(candidate.path)}" alt="候选图">
                <span>${candidate.kind === 'upload' ? '上传' : candidate.kind === 'demo' ? '演示' : '候选'}</span>
            </button>
        `).join('') || '<span class="text-muted" style="font-size:12px;">暂无候选图</span>';
        return `
            <article class="story-image-scene">
                <div class="story-image-scene-head"><strong>${order + 1}. ${_esc((scene.caption || scene.script || '').replace(/\n/g, ' '))}</strong><span>${candidates.length} 张</span></div>
                <div class="story-image-candidates">${candidateHtml}</div>
                <button class="btn btn-ghost btn-xs story-image-edit" data-image-edit="${_escAttr(scene.story_scene_id)}" ${scene.image ? '' : 'disabled'}>裁剪与画面调整</button>
                <button class="btn btn-ghost btn-xs story-image-upload" data-image-upload="${_escAttr(scene.story_scene_id)}">上传/替换图片</button>
            </article>
        `;
    }).join('');
    storyImageCandidateList.querySelectorAll('[data-image-select]').forEach((button) => {
        button.addEventListener('click', () => selectStoryImageCandidate(button.dataset.imageSelect, button.dataset.candidateId));
    });
    storyImageCandidateList.querySelectorAll('[data-image-upload]').forEach((button) => {
        button.addEventListener('click', () => {
            storyImageUploadSceneId = button.dataset.imageUpload || '';
            storySceneImageUpload?.click();
        });
    });
    storyImageCandidateList.querySelectorAll('[data-image-edit]').forEach((button) => {
        button.addEventListener('click', () => openStoryImageEditor(button.dataset.imageEdit || ''));
    });
}

async function generateStoryImageCandidates() {
    if (!currentProjectId) return;
    const storyScenes = scenes.filter((scene) => scene.story_scene_id);
    if (!storyScenes.length) {
        showToast('请先确认分镜草案', 'error');
        return;
    }
    const provider = String(storyImageProvider?.value || 'demo_placeholder');
    const candidateCount = Number(storyImageCandidateCount?.value || 2);
    const providerConfig = provider === 'remote_http'
        ? { endpoint: String(storyImageEndpoint?.value || '').trim(), api_key: String(storyImageApiKey?.value || '').trim(), model: String(storyImageModel?.value || '').trim(), quality: String(storyImageQuality?.value || '') }
        : provider === 'openai_images'
            ? { api_key: String(storyImageApiKey?.value || '').trim(), model: String(storyImageModel?.value || 'gpt-image-2').trim(), quality: String(storyImageQuality?.value || '') }
            : {};
    if (provider === 'remote_http' && !providerConfig.endpoint) {
        showToast('请填写图片服务 endpoint', 'error');
        return;
    }
    if (btnGenerateStoryImages) btnGenerateStoryImages.disabled = true;
    if (storyImageStatus) storyImageStatus.textContent = '图片任务已提交…';
    try {
        const data = await apiPost(`/api/projects/${currentProjectId}/story-video/image-jobs`, {
            provider,
            provider_config: providerConfig,
            candidate_count: candidateCount,
            scene_ids: storyScenes.map((scene) => scene.story_scene_id),
        });
        if (data?.error) throw new Error(data.error);
        if (storyImageApiKey) storyImageApiKey.value = '';
        showToast('图片任务已提交', 'success');
        await pollStoryImageJob(data.job.id);
    } catch (e) {
        showToast(e.message || '图片任务提交失败', 'error');
        renderStoryImageCandidates();
    } finally {
        if (btnGenerateStoryImages) btnGenerateStoryImages.disabled = false;
    }
}

async function pollStoryImageJob(jobId) {
    for (let attempt = 0; attempt < 120; attempt += 1) {
        await new Promise((resolve) => setTimeout(resolve, 800));
        const data = await api(`/api/projects/${currentProjectId}/story-video/image-jobs/${jobId}`, { silentMeta: true });
        if (data?.error) throw new Error(data.error);
        const job = data.job || {};
        if (storyImageStatus) storyImageStatus.textContent = `生成中：${job.completed_scenes || 0}/${(job.scene_ids || []).length}`;
        if (['completed', 'completed_with_errors', 'failed'].includes(job.status)) {
            await loadProject(currentProjectId);
            if (job.status === 'completed') showToast('候选图已生成，请逐镜选择', 'success');
            if (job.status === 'completed_with_errors') showToast('部分图片生成失败，请查看任务或重试', 'error');
            if (job.status === 'failed') throw new Error(job.error || '图片任务失败');
            return;
        }
    }
    throw new Error('图片任务等待超时，请稍后刷新项目');
}

async function selectStoryImageCandidate(sceneId, candidateId) {
    if (!currentProjectId) return;
    try {
        const data = await apiPost(`/api/projects/${currentProjectId}/story-video/scenes/${encodeURIComponent(sceneId)}/image/select`, { candidate_id: candidateId });
        if (data?.error) throw new Error(data.error);
        await loadProject(currentProjectId);
        showToast('已选择图片并同步时间轴', 'success');
    } catch (e) {
        showToast(e.message || '选图失败', 'error');
    }
}

async function uploadStorySceneImage() {
    const file = storySceneImageUpload?.files?.[0];
    const sceneId = storyImageUploadSceneId;
    if (!file || !sceneId || !currentProjectId) return;
    const form = new FormData();
    form.append('image', file);
    try {
        const response = await fetch(`/api/projects/${currentProjectId}/story-video/scenes/${encodeURIComponent(sceneId)}/image/upload`, { method: 'POST', body: form });
        const data = await response.json();
        applyServerMeta(data);
        if (!response.ok) throw new Error(data.error || '上传失败');
        await loadProject(currentProjectId);
        showToast('图片已上传并选中', 'success');
    } catch (e) {
        showToast(e.message || '上传图片失败', 'error');
    } finally {
        storySceneImageUpload.value = '';
        storyImageUploadSceneId = '';
    }
}

function normalizeEditorTransform(value = {}) {
    const number = (key, fallback, min, max) => Math.min(max, Math.max(min, Number(value[key] ?? fallback) || fallback));
    return {
        scale: number('scale', 1, 0.5, 3), position_x: number('position_x', 0, -100, 100), position_y: number('position_y', 0, -100, 100),
        focus_x: number('focus_x', 50, 0, 100), focus_y: number('focus_y', 50, 0, 100),
        brightness: number('brightness', 0, -0.5, 0.5), contrast: number('contrast', 1, 0.5, 1.8), saturation: number('saturation', 1, 0, 2),
    };
}

function openStoryImageEditor(sceneId) {
    const scene = scenes.find((item) => item.story_scene_id === sceneId);
    if (!scene?.image) {
        showToast('请先选择或上传一张图片', 'error');
        return;
    }
    let transform = normalizeEditorTransform(scene.image_transform || {});
    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay story-image-editor-modal';
    overlay.innerHTML = `
        <div class="modal-box story-image-editor-box">
            <div class="modal-header"><h3>图片裁剪与画面调整</h3><button class="btn btn-ghost btn-xs" data-editor-close>×</button></div>
            <div class="modal-body">
                <p class="modal-hint">拖动滑块调整画面；点击预览中的位置可设置焦点，并自动将该位置移向画面中心。虚线框为抖音常用安全区域。</p>
                <div class="story-image-editor-layout">
                    <div class="story-image-editor-preview" data-editor-preview>
                        <img src="${_getImgUrl(scene.image)}" alt="编辑预览" data-editor-image>
                        <div class="story-safe-top"></div><div class="story-safe-bottom"></div><div class="story-focus-dot" data-editor-focus></div>
                    </div>
                    <div class="story-image-editor-controls">
                        <label>缩放 <output data-output="scale"></output><input data-transform="scale" type="range" min="0.5" max="3" step="0.01"></label>
                        <label>水平位置 <output data-output="position_x"></output><input data-transform="position_x" type="range" min="-100" max="100" step="1"></label>
                        <label>垂直位置 <output data-output="position_y"></output><input data-transform="position_y" type="range" min="-100" max="100" step="1"></label>
                        <label>亮度 <output data-output="brightness"></output><input data-transform="brightness" type="range" min="-0.5" max="0.5" step="0.01"></label>
                        <label>对比度 <output data-output="contrast"></output><input data-transform="contrast" type="range" min="0.5" max="1.8" step="0.01"></label>
                        <label>饱和度 <output data-output="saturation"></output><input data-transform="saturation" type="range" min="0" max="2" step="0.01"></label>
                        <button class="btn btn-ghost btn-sm" data-editor-reset>恢复默认</button>
                    </div>
                </div>
            </div>
            <div class="modal-footer"><button class="btn btn-ghost" data-editor-close>取消</button><button class="btn btn-primary" data-editor-save>保存画面调整</button></div>
        </div>
    `;
    document.body.appendChild(overlay);
    const render = () => {
        const image = overlay.querySelector('[data-editor-image]');
        image.style.transformOrigin = `${transform.focus_x}% ${transform.focus_y}%`;
        image.style.transform = `translate(${transform.position_x / 2}%, ${transform.position_y / 2}%) scale(${transform.scale})`;
        image.style.filter = `brightness(${1 + transform.brightness}) contrast(${transform.contrast}) saturate(${transform.saturation})`;
        overlay.querySelector('[data-editor-focus]').style.left = `${transform.focus_x}%`;
        overlay.querySelector('[data-editor-focus]').style.top = `${transform.focus_y}%`;
        overlay.querySelectorAll('[data-transform]').forEach((input) => { input.value = transform[input.dataset.transform]; });
        overlay.querySelectorAll('[data-output]').forEach((output) => { output.value = Number(transform[output.dataset.output]).toFixed(2); });
    };
    overlay.querySelectorAll('[data-transform]').forEach((input) => input.addEventListener('input', () => { transform[input.dataset.transform] = Number(input.value); render(); }));
    overlay.querySelector('[data-editor-preview]').addEventListener('click', (event) => {
        const rect = event.currentTarget.getBoundingClientRect();
        transform.focus_x = Math.max(0, Math.min(100, (event.clientX - rect.left) / rect.width * 100));
        transform.focus_y = Math.max(0, Math.min(100, (event.clientY - rect.top) / rect.height * 100));
        transform.position_x = (50 - transform.focus_x) * 2;
        transform.position_y = (50 - transform.focus_y) * 2;
        render();
    });
    overlay.querySelector('[data-editor-reset]').addEventListener('click', () => { transform = normalizeEditorTransform({}); render(); });
    overlay.querySelectorAll('[data-editor-close]').forEach((button) => button.addEventListener('click', () => overlay.remove()));
    overlay.querySelector('[data-editor-save]').addEventListener('click', async () => {
        try {
            const response = await fetch(`/api/projects/${currentProjectId}/story-video/scenes/${encodeURIComponent(sceneId)}/image-transform`, {
                method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ image_transform: transform }),
            });
            const data = await response.json();
            applyServerMeta(data);
            if (!response.ok) throw new Error(data.error || '保存失败');
            await loadProject(currentProjectId);
            overlay.remove();
            showToast('画面调整已保存，并会用于最终渲染', 'success');
        } catch (e) {
            showToast(e.message || '保存画面调整失败', 'error');
        }
    });
    render();
}

async function refreshStoryRenderOutputs() {
    if (!currentProjectId) return;
    try {
        const data = await api(`/api/projects/${currentProjectId}/story-video/render/status`, { silentMeta: true });
        if (data?.error) return;
        const outputs = data.outputs || {};
        const preferred = outputs.final?.exists ? outputs.final : outputs.preview?.exists ? outputs.preview : null;
        if (preferred?.exists) showStoryRenderOutput(preferred, outputs.final?.exists ? 'final' : 'preview');
        else if (storyRenderStatus && !(data.status?.running || data.status?.queued)) storyRenderStatus.textContent = '等待图片确认';
    } catch (e) {
        // Story render endpoints may be unavailable during an older deployment.
    }
    refreshStoryPublishPackage();
}

async function refreshStoryPublishPackage() {
    if (!currentProjectId || !storyPublishStatus) return;
    try {
        const data = await api(`/api/projects/${currentProjectId}/story-video/publish-package`, { silentMeta: true });
        if (data?.error) return;
        const publish = data.publish || {};
        const failed = Object.entries(publish.checks || {}).filter(([, passed]) => !passed).map(([key]) => key);
        storyPublishStatus.textContent = publish.ready ? '发布验收已通过，可生成发布包' : `发布验收未通过：${failed.join('、') || '请先完成 1080P 正式渲染'}`;
        if (btnBuildStoryPublishPackage) btnBuildStoryPublishPackage.disabled = !publish.ready;
        if (storyPublishCopy && publish.title) {
            const technical = publish.technical || {};
            const spec = technical.width ? `${technical.width}×${technical.height} · ${technical.fps || 0}fps · ${technical.video_codec || '-'}` : '等待正式成片技术检测';
            storyPublishCopy.textContent = `${spec}。建议标题：${publish.title}　${(publish.hashtags || []).join(' ')}`;
        }
    } catch (e) { /* Older deployments may not have the publishing endpoint. */ }
}

async function buildStoryPublishPackage() {
    if (!currentProjectId) return;
    try {
        if (btnBuildStoryPublishPackage) btnBuildStoryPublishPackage.disabled = true;
        if (storyPublishStatus) storyPublishStatus.textContent = '正在提取封面并打包…';
        const data = await apiPost(`/api/projects/${currentProjectId}/story-video/publish-package`, {});
        if (data?.error) throw new Error(data.error);
        const publish = data.publish || {};
        if (storyPublishStatus) storyPublishStatus.textContent = `发布包已就绪 · ${publish.duration_sec || 0} 秒`;
        if (storyPublishCopy) storyPublishCopy.textContent = `建议标题：${publish.title || ''}　${(publish.hashtags || []).join(' ')}`;
        if (storyPublishDownload) { storyPublishDownload.href = data.download_url; storyPublishDownload.style.display = ''; }
        showToast('发布包已生成：成片、封面和发布文案已打包', 'success');
    } catch (e) {
        showToast(e.message || '生成发布包失败', 'error');
        if (storyPublishStatus) storyPublishStatus.textContent = '发布包生成失败';
    } finally { refreshStoryPublishPackage(); }
}

function showStoryRenderOutput(output, mode) {
    if (!output?.url) return;
    if (videoPreview) {
        videoPreview.src = `${output.url}${output.url.includes('?') ? '&' : '?'}t=${Date.now()}`;
        videoPreview.style.display = '';
        const placeholder = previewArea?.querySelector('.preview-placeholder');
        if (placeholder) placeholder.style.display = 'none';
    }
    if (storyRenderDownload) {
        storyRenderDownload.href = `/api/projects/${currentProjectId}/story-video/render/${mode}/download`;
        storyRenderDownload.style.display = '';
        storyRenderDownload.textContent = `下载${mode === 'final' ? '1080P 正式版' : '720P 预览版'}`;
    }
    if (storyRenderStatus) storyRenderStatus.textContent = mode === 'final' ? '正式版已完成' : '预览版已完成';
}

async function startStoryVideoRender(mode) {
    if (!currentProjectId) return;
    const storyScenes = scenes.filter((scene) => scene.story_scene_id);
    const missing = storyScenes.filter((scene) => !scene.image);
    if (!storyScenes.length) {
        showToast('请先确认文案分镜', 'error');
        return;
    }
    if (missing.length) {
        showToast(`还有 ${missing.length} 个分镜未选择图片`, 'error');
        return;
    }
    [btnRenderStoryPreview, btnRenderStoryFinal].forEach((button) => { if (button) button.disabled = true; });
    if (storyRenderStatus) storyRenderStatus.textContent = mode === 'preview' ? '正在生成 720P 预览…' : '正在正式渲染…';
    if (storyRenderDownload) storyRenderDownload.style.display = 'none';
    try {
        const data = await apiPost(`/api/projects/${currentProjectId}/story-video/render`, {
            mode,
            include_voiceover: !!storyRenderVoiceover?.checked,
            include_captions: !!storyRenderCaptions?.checked,
        });
        if (data?.error) throw new Error(data.error);
        await pollStoryVideoRender(mode);
    } catch (e) {
        showToast(e.message || '渲染任务提交失败', 'error');
        if (storyRenderStatus) storyRenderStatus.textContent = '渲染未开始';
    } finally {
        [btnRenderStoryPreview, btnRenderStoryFinal].forEach((button) => { if (button) button.disabled = false; });
    }
}

async function pollStoryVideoRender(mode) {
    for (let attempt = 0; attempt < 900; attempt += 1) {
        await new Promise((resolve) => setTimeout(resolve, 1000));
        const data = await api(`/api/projects/${currentProjectId}/story-video/render/status`, { silentMeta: true });
        if (data?.error) throw new Error(data.error);
        const status = data.status || {};
        if (storyRenderStatus) storyRenderStatus.textContent = status.message || `渲染中 ${status.progress || 0}%`;
        if (status.error) {
            if (status.error === 'cancelled') throw new Error('渲染任务已取消');
            throw new Error(status.error);
        }
        if (status.done) {
            const output = data.outputs?.[mode];
            if (!output?.exists) throw new Error('渲染完成但找不到输出视频');
            showStoryRenderOutput(output, mode);
            showToast(mode === 'preview' ? '720P 预览已生成' : '1080P 正式版已生成', 'success');
            return;
        }
    }
    throw new Error('渲染等待超时，请稍后刷新项目');
}

// ============ Event Bindings ============
function bindEvents() {
    if (btnPlanStoryboard) btnPlanStoryboard.addEventListener('click', planStoryboardFromCopy);
    if (btnApplyStoryboard) btnApplyStoryboard.addEventListener('click', applyStoryboardDraft);
    if (btnGenerateStoryImages) btnGenerateStoryImages.addEventListener('click', generateStoryImageCandidates);
    if (storyImageProvider) storyImageProvider.addEventListener('change', toggleRemoteImageProviderFields);
    if (storySceneImageUpload) storySceneImageUpload.addEventListener('change', uploadStorySceneImage);
    if (btnRenderStoryPreview) btnRenderStoryPreview.addEventListener('click', () => startStoryVideoRender('preview'));
    if (btnRenderStoryFinal) btnRenderStoryFinal.addEventListener('click', () => startStoryVideoRender('final'));
    if (btnUploadStoryVoiceover) btnUploadStoryVoiceover.addEventListener('click', () => storyVoiceoverInput?.click());
    if (storyVoiceoverInput) storyVoiceoverInput.addEventListener('change', uploadStoryVoiceover);
    if (btnFitStoryVoiceover) btnFitStoryVoiceover.addEventListener('click', fitStoryVoiceover);
    [storyVoiceoverTrimStart, storyVoiceoverTrimEnd, storyVoiceoverOffset, storyVoiceoverVolume, storyVoiceoverFadeIn, storyVoiceoverFadeOut].forEach((input) => {
        if (!input) return;
        input.addEventListener('input', renderStoryVoiceoverLabels);
        input.addEventListener('change', () => updateStoryVoiceoverSettings().catch((error) => showToast(error.message || '保存配音设置失败', 'error')));
    });
    if (storyVoiceoverPlayer) {
        storyVoiceoverPlayer.addEventListener('play', () => {
            const start = Number(storyVoiceoverTrimStart?.value || 0);
            if (storyVoiceoverPlayer.currentTime < start) storyVoiceoverPlayer.currentTime = start;
        });
        storyVoiceoverPlayer.addEventListener('timeupdate', () => {
            const end = Number(storyVoiceoverPlayer.dataset.trimEnd || 0);
            if (end > 0 && storyVoiceoverPlayer.currentTime >= end) { storyVoiceoverPlayer.pause(); storyVoiceoverPlayer.currentTime = Number(storyVoiceoverTrimStart?.value || 0); }
        });
    }
    if (btnBuildStoryPublishPackage) btnBuildStoryPublishPackage.addEventListener('click', buildStoryPublishPackage);
    // Image upload
    imageUploadZone.addEventListener('click', () => imageInput.click());
    imageInput.addEventListener('change', handleImageUpload);
    imageUploadZone.addEventListener('dragover', e => { e.preventDefault(); imageUploadZone.classList.add('dragover'); });
    imageUploadZone.addEventListener('dragleave', () => imageUploadZone.classList.remove('dragover'));
    imageUploadZone.addEventListener('drop', e => {
        e.preventDefault();
        imageUploadZone.classList.remove('dragover');
        const files = e.dataTransfer.files;
        if (files.length) uploadImageFiles(files);
    });

    // BGM upload
    bgmUploadZone.addEventListener('click', () => bgmInput.click());
    bgmInput.addEventListener('change', handleBgmUpload);
    $('#btnRemoveBgm').addEventListener('click', () => {
        bgmInfo.style.display = 'none';
        bgmUploadZone.style.display = '';
        updateDuckingHint();
    });

    // BGM volume
    bgmVolume.addEventListener('input', () => {
        bgmVolumeLabel.textContent = bgmVolume.value + '%';
    });
    bgmVolume.addEventListener('change', () => {
        bgmVolumeLabel.textContent = bgmVolume.value + '%';
        saveProject().catch(() => {});
    });
    if (subtitleSafePreview) {
        subtitleSafePreview.addEventListener('change', updateSubtitleSafeOverlay);
    }
    ['enableSubtitles', 'subFontSize', 'subMarginSide', 'subMarginBottom'].forEach(id => {
        const el = document.getElementById(id);
        if (!el) return;
        el.addEventListener('input', updateSubtitlePreview);
        el.addEventListener('change', () => {
            updateSubtitlePreview();
            saveProject().catch(() => {});
        });
    });
    if (renderProfile) {
        renderProfile.addEventListener('change', () => {
            saveProject().catch(() => {});
        });
    }
    [ttsFallbackEnabled, ttsFallbackVoices, i2vFallbackToStatic, audioLufsTarget, audioTruePeakDb].forEach((el) => {
        if (!el) return;
        el.addEventListener('change', () => {
            saveProject().catch(() => {});
        });
    });
    [asrSourceAudio, asrAudioPath, asrMode, asrServiceUrl, asrCommand, asrHotwords, asrMaxChars, asrWriteSceneScripts].forEach((el) => {
        if (!el) return;
        el.addEventListener('change', () => {
            saveProject().catch(() => {});
        });
    });
    if (subtitleStyle) {
        subtitleStyle.addEventListener('change', () => {
            updateSubtitlePreview();
            saveProject().catch(() => {});
        });
    }
    if (subtitleFont) {
        subtitleFont.addEventListener('change', () => {
            updateSubtitlePreview();
            saveProject().catch(() => {});
        });
    }
    if (videoTitle) {
        videoTitle.addEventListener('input', () => {
            updateTitlePreview();
        });
        videoTitle.addEventListener('change', () => {
            saveProject().catch(() => {});
        });
    }
    if (videoTitleX) {
        videoTitleX.addEventListener('input', () => {
            if (videoTitleXLabel) videoTitleXLabel.value = videoTitleX.value;
            updateTitlePreview();
        });
        videoTitleX.addEventListener('change', () => {
            saveProject().catch(() => {});
        });
    }
    if (videoTitleFont) {
        videoTitleFont.addEventListener('change', () => {
            updateTitlePreview();
            saveProject().catch(() => {});
        });
    }
    if (videoTitleY) {
        videoTitleY.addEventListener('input', () => {
            if (videoTitleYLabel) videoTitleYLabel.value = videoTitleY.value;
            updateTitlePreview();
        });
        videoTitleY.addEventListener('change', () => {
            saveProject().catch(() => {});
        });
    }
    if (videoTitleFontSize) {
        videoTitleFontSize.addEventListener('input', () => {
            if (videoTitleFontSizeLabel) videoTitleFontSizeLabel.value = videoTitleFontSize.value;
            updateTitlePreview();
        });
        videoTitleFontSize.addEventListener('change', () => {
            saveProject().catch(() => {});
        });
    }
    if (videoTitleWidth) {
        videoTitleWidth.addEventListener('input', () => {
            if (videoTitleWidthLabel) videoTitleWidthLabel.value = videoTitleWidth.value;
            updateTitlePreview();
        });
        videoTitleWidth.addEventListener('change', () => {
            saveProject().catch(() => {});
        });
    }
    if (videoTitlePadding) {
        videoTitlePadding.addEventListener('input', () => {
            if (videoTitlePaddingLabel) videoTitlePaddingLabel.value = videoTitlePadding.value;
            updateTitlePreview();
        });
        videoTitlePadding.addEventListener('change', () => {
            saveProject().catch(() => {});
        });
    }
    bindNumericTitleInput(videoTitleXLabel, videoTitleX, 0, 100);
    bindNumericTitleInput(videoTitleYLabel, videoTitleY, 0, 30);
    bindNumericTitleInput(videoTitleFontSizeLabel, videoTitleFontSize, 20, 72);
    bindNumericTitleInput(videoTitleWidthLabel, videoTitleWidth, 30, 100);
    bindNumericTitleInput(videoTitlePaddingLabel, videoTitlePadding, 0, 32);
    if (creatorUsername) {
        creatorUsername.addEventListener('change', () => {
            saveProject().catch(() => {});
        });
    }
    if (titlePreviewOverlay) {
        titlePreviewOverlay.addEventListener('mousedown', beginTitleDrag);
    }
    document.addEventListener('mousemove', onTitleDrag);
    document.addEventListener('mouseup', endTitleDrag);

    // Scene management
    btnAddScene.addEventListener('click', addScene);
    btnGenerate.addEventListener('click', startGeneration);
    if (btnCancelGeneration) btnCancelGeneration.addEventListener('click', cancelCurrentGeneration);
    if (btnPauseQueue) btnPauseQueue.addEventListener('click', pauseGenerationQueue);
    if (btnResumeQueue) btnResumeQueue.addEventListener('click', resumeGenerationQueue);
    btnDownload.addEventListener('click', downloadVideo);
    if (partialRenderSelectedOnly) {
        partialRenderSelectedOnly.addEventListener('change', () => {
            renderRenderStrategyHint();
        });
    }
    if (partialRenderMode) {
        try {
            const cached = localStorage.getItem('partial_render_mode');
            if (cached) partialRenderMode.value = cached;
        } catch (e) {
            // Ignore storage errors.
        }
        renderRenderStrategyHint();
        partialRenderMode.addEventListener('change', () => {
            try {
                localStorage.setItem('partial_render_mode', partialRenderMode.value || 'auto');
            } catch (e) {
                // Ignore storage errors.
            }
            renderRenderStrategyHint();
        });
    }
    if (btnExportDraft) btnExportDraft.addEventListener('click', exportJianyingDraft);
    if (btnOpenDraftFolder) btnOpenDraftFolder.addEventListener('click', openDraftFolder);
    btnPreviewTts.addEventListener('click', previewTts);
    if (btnPreviewLeadTts) btnPreviewLeadTts.addEventListener('click', previewLeadTts);
    if (btnPreviewLeadTtsAB) btnPreviewLeadTtsAB.addEventListener('click', previewLeadTtsAB);
    if (btnPacingPreview) btnPacingPreview.addEventListener('click', previewPacingSuggestions);
    if (btnPacingApply) btnPacingApply.addEventListener('click', applyPacingSuggestions);
    if (btnTtsFitPreview) btnTtsFitPreview.addEventListener('click', previewTtsFitSuggestions);
    if (btnTtsFitApply) btnTtsFitApply.addEventListener('click', applyTtsFitSuggestions);
    if (btnDuckingPreview) btnDuckingPreview.addEventListener('click', previewDucking);
    if (btnDuckingApply) btnDuckingApply.addEventListener('click', applyDucking);
    if (btnApplyDouyinPreset) btnApplyDouyinPreset.addEventListener('click', applyDouyinPreset);
    if (btnApplyProjectPreset) btnApplyProjectPreset.addEventListener('click', applyProjectPreset);
    if (btnApplyShortVideoFx) btnApplyShortVideoFx.addEventListener('click', () => applyShortVideoFx('aggressive'));
    if (btnApplyLibraryBgm) btnApplyLibraryBgm.addEventListener('click', applyLibraryBgm);
    if (btnPreviewMixSample) btnPreviewMixSample.addEventListener('click', previewMixSample);
    if (btnApplyLibraryFont) btnApplyLibraryFont.addEventListener('click', applyLibrarySubtitleFont);
    if (btnClearProgressHistory) btnClearProgressHistory.addEventListener('click', clearProgressHistory);
    if (btnExportProgressSummary) btnExportProgressSummary.addEventListener('click', exportProgressSummary);
    if (btnExportProgressJson) btnExportProgressJson.addEventListener('click', exportProgressJson);
    if (progressHistoryFilter) {
        progressHistoryFilter.addEventListener('change', () => {
            progressHistoryFilterValue = progressHistoryFilter.value || 'all';
            renderProgressHistory();
        });
    }
    if (progressHistorySearch) {
        progressHistorySearch.addEventListener('input', () => {
            progressHistorySearchValue = (progressHistorySearch.value || '').trim().toLowerCase();
            renderProgressHistory();
        });
    }
    const handleSceneChipClick = (event) => {
        const applyBtn = event.target.closest('.partial-apply-missed-btn');
        if (applyBtn) {
            const raw = String(applyBtn.getAttribute('data-missed-indices') || '');
            const indices = raw
                .split(',')
                .map((v) => parseInt(v.trim(), 10))
                .filter((v) => !Number.isNaN(v));
            applyMissedIndicesToSelection(indices);
            return;
        }
        const switchFullBtn = event.target.closest('.partial-switch-full-btn');
        if (switchFullBtn) {
            if (partialRenderSelectedOnly) partialRenderSelectedOnly.checked = false;
            showToast('已切换为全量重渲模式', 'info');
            return;
        }
        const btn = event.target.closest('.partial-scene-chip');
        if (!btn) return;
        const idx = parseInt(btn.getAttribute('data-scene-index') || '', 10);
        if (Number.isNaN(idx)) return;
        jumpToSceneIndex(idx);
    };
    if (partialRenderSummary) partialRenderSummary.addEventListener('click', handleSceneChipClick);
    if (progressHistory) progressHistory.addEventListener('click', handleSceneChipClick);
    if (duckingEnabled) {
        duckingEnabled.addEventListener('change', () => {
            const options = $('#duckingOptions');
            if (options) options.style.opacity = duckingEnabled.checked ? '1' : '0.6';
        });
    }

    // Batch import
    const btnBatchImport = $('#btnBatchImport');
    const batchModal = $('#batchModal');
    const btnCloseBatch = $('#btnCloseBatch');
    const btnCancelBatch = $('#btnCancelBatch');
    const btnSubmitBatch = $('#btnSubmitBatch');

    btnBatchImport.addEventListener('click', () => { batchModal.style.display = ''; });
    btnCloseBatch.addEventListener('click', () => { batchModal.style.display = 'none'; });
    btnCancelBatch.addEventListener('click', () => { batchModal.style.display = 'none'; });
    batchModal.addEventListener('click', (e) => { if (e.target === batchModal) batchModal.style.display = 'none'; });
    btnSubmitBatch.addEventListener('click', handleBatchImport);
    if (btnCloseImportIssues) btnCloseImportIssues.addEventListener('click', clearBatchIssues);
    if (btnResolveSelectedIssues) btnResolveSelectedIssues.addEventListener('click', resolveSelectedIssues);
    if (btnReopenSelectedIssues) btnReopenSelectedIssues.addEventListener('click', reopenSelectedIssues);
    if (btnRefreshIssues) btnRefreshIssues.addEventListener('click', refreshIssueCenter);
    [issueFilterScene, issueFilterCode, issueFilterLevel, issueFilterStatus].forEach((el) => {
        if (!el) return;
        el.addEventListener('change', () => renderBatchIssues(getFilteredImportIssues()));
        el.addEventListener('input', () => {
            if (el === issueFilterCode || el === issueFilterScene) {
                renderBatchIssues(getFilteredImportIssues());
            }
        });
    });

    // Project selection
    projectSelect.addEventListener('change', async () => {
        if (projectSelect.value) {
            await loadProject(projectSelect.value);
        } else {
            await createNewProject();
        }
    });

    btnNewProject.addEventListener('click', createNewProject);
    if (btnUndo) btnUndo.addEventListener('click', undoHistory);
    if (btnRedo) btnRedo.addEventListener('click', redoHistory);
    if (btnSyncTimeline) btnSyncTimeline.addEventListener('click', () => syncTimelineNow(true));
    if (btnClosePreflight) btnClosePreflight.addEventListener('click', () => {
        if (preflightPanel) preflightPanel.style.display = 'none';
    });
    if (btnImportAsrSubtitles) btnImportAsrSubtitles.addEventListener('click', importAsrSubtitles);
    if (btnAsrHealthCheck) btnAsrHealthCheck.addEventListener('click', runAsrHealthCheck);
    if (btnAsrTestRun) btnAsrTestRun.addEventListener('click', runAsrQuickTest);
    if (btnApplyAsrSuggestions) btnApplyAsrSuggestions.addEventListener('click', applyAsrSuggestions);
    if (btnOpenSubtitleEditor) btnOpenSubtitleEditor.addEventListener('click', toggleSubtitleEditor);
    if (btnSubtitleEditorLoad) btnSubtitleEditorLoad.addEventListener('click', loadSubtitleEditorFromTimeline);
    if (btnSubtitleEditorMergeShort) btnSubtitleEditorMergeShort.addEventListener('click', mergeShortSubtitleLines);
    if (btnSubtitleEditorReflow) btnSubtitleEditorReflow.addEventListener('click', reflowSubtitleEditorText);
    if (btnSubtitleEditorSave) btnSubtitleEditorSave.addEventListener('click', saveSubtitleEditorToTimeline);
    if (btnSubtitleShiftBack) btnSubtitleShiftBack.addEventListener('click', () => shiftSubtitleTimings(-1));
    if (btnSubtitleShiftForward) btnSubtitleShiftForward.addEventListener('click', () => shiftSubtitleTimings(1));
    if (btnSubtitleFixOverlap) btnSubtitleFixOverlap.addEventListener('click', normalizeSubtitleTimings);
    if (btnSubtitleQcPreview) btnSubtitleQcPreview.addEventListener('click', previewSubtitleQc);
    if (btnSubtitleQcApplySave) btnSubtitleQcApplySave.addEventListener('click', applySubtitleQcAndSave);
    if (btnSubtitleQcUndo) btnSubtitleQcUndo.addEventListener('click', undoSubtitleQcFix);
    if (subtitleQcDiff) {
        subtitleQcDiff.addEventListener('click', (e) => {
            const toggle = e.target.closest('.subtitle-diff-toggle');
            if (toggle) {
                const key = String(toggle.getAttribute('data-key') || '');
                if (key) toggleSubtitleDiffConfirm(key);
                return;
            }
            const row = e.target.closest('.subtitle-diff-row');
            if (!row) return;
            const line = Number(row.getAttribute('data-line') || 0);
            if (line > 0) focusSubtitleEditorLine(line);
        });
    }
    if (subtitleEditorScope) subtitleEditorScope.addEventListener('change', updateSubtitleEditorSceneHint);
    if (subtitleEditorSpeakerFilter) subtitleEditorSpeakerFilter.addEventListener('change', applySubtitleEditorSpeakerFilter);
    if (subtitleEditorText) subtitleEditorText.addEventListener('input', updateSubtitleEditorStatsFromText);
    if (btnBatchI2VGenerate) btnBatchI2VGenerate.addEventListener('click', batchGenerateI2V);
    if (btnRetryFailedI2V) btnRetryFailedI2V.addEventListener('click', retryFailedI2V);
    if (btnTimelineBatchMinus) btnTimelineBatchMinus.addEventListener('click', () => applyTimelineBatchDuration(-0.5));
    if (btnTimelineBatchPlus) btnTimelineBatchPlus.addEventListener('click', () => applyTimelineBatchDuration(0.5));
    if (btnTimelineBoxSelect) btnTimelineBoxSelect.addEventListener('click', toggleTimelineBoxSelectMode);
    if (btnTimelineSelectChanged) btnTimelineSelectChanged.addEventListener('click', selectSuggestedChangedScenes);
    if (btnTimelineApplyTransition) btnTimelineApplyTransition.addEventListener('click', applyTimelineBatchTransition);
    if (btnTimelineApplyProps) btnTimelineApplyProps.addEventListener('click', applyTimelineBatchProperties);
    if (btnToggleABPreview) btnToggleABPreview.addEventListener('click', toggleABPreviewMode);
    if (btnDownloadPrevious) btnDownloadPrevious.addEventListener('click', downloadPreviousVideo);
    if (btnExportVersionCompare) btnExportVersionCompare.addEventListener('click', exportVersionCompare);
    bindABPreviewSyncEvents();
    if (timelineTrack) timelineTrack.addEventListener('mousedown', startTimelineBoxSelect);
    document.addEventListener('mousemove', onTimelineDrag);
    document.addEventListener('mousemove', onTimelineBoxSelectMove);
    document.addEventListener('mouseup', endTimelineDrag);
    document.addEventListener('mouseup', endTimelineBoxSelect);
    document.addEventListener('keydown', handleHistoryShortcuts);
}

async function applyLibraryBgm() {
    if (!currentProjectId) return;
    if (!bgmLibrarySelect || !bgmLibrarySelect.value) {
        alert('请先选择一首库内 BGM');
        return;
    }
    const songId = bgmLibrarySelect.value;
    const result = await apiPost(`/api/projects/${currentProjectId}/bgm/select`, {
        song_id: songId,
        bgm_volume: (parseInt(bgmVolume?.value || '15', 10) || 15) / 100,
    });
    if (result?.error) {
        alert(result.error);
        return;
    }
    if (result.bgm_path) {
        bgmName.textContent = result.bgm_path.split(/[\\/]/).pop();
        bgmInfo.style.display = 'flex';
        bgmUploadZone.style.display = 'none';
    }
    if (typeof result.bgm_volume === 'number' && bgmVolume && bgmVolumeLabel) {
        bgmVolume.value = String(Math.round(result.bgm_volume * 100));
        bgmVolumeLabel.textContent = `${bgmVolume.value}%`;
    }
    updateDuckingHint();
    showToast('已应用库内 BGM', 'success');
}

async function applyLibrarySubtitleFont() {
    if (!currentProjectId) return;
    if (!subtitleFontLibrarySelect || !subtitleFontLibrarySelect.value) {
        alert('请先选择一个库字体');
        return;
    }
    const fontId = subtitleFontLibrarySelect.value;
    const result = await apiPost(`/api/projects/${currentProjectId}/subtitle-font/select`, {
        font_id: fontId,
        apply_to_title: false,
    });
    if (result?.error) {
        alert(result.error);
        return;
    }
    if (subtitleFont) subtitleFont.value = fontId;
    updateSubtitlePreview();
    await saveProject().catch(() => {});
    showToast('库字体已应用到字幕', 'success');
}

function setSaveStatus(state, message = '') {
    saveState = state;
    if (!saveStatusBadge) return;
    saveStatusBadge.classList.remove('idle', 'saving', 'synced', 'error');
    saveStatusBadge.classList.add(state);
    if (message) {
        saveStatusBadge.textContent = message;
        return;
    }
    if (state === 'saving') saveStatusBadge.textContent = '保存中';
    else if (state === 'synced') saveStatusBadge.textContent = '已同步';
    else if (state === 'error') saveStatusBadge.textContent = '同步失败';
    else saveStatusBadge.textContent = '未保存';
}

function setHistoryState(history) {
    historyState = {
        undo_count: Number(history?.undo_count || 0),
        redo_count: Number(history?.redo_count || 0),
    };
    if (btnUndo) btnUndo.disabled = historyState.undo_count <= 0;
    if (btnRedo) btnRedo.disabled = historyState.redo_count <= 0;
    if (historyBadge) historyBadge.textContent = `U${historyState.undo_count} / R${historyState.redo_count}`;
}

async function refreshHistoryState() {
    if (!currentProjectId) {
        setHistoryState({ undo_count: 0, redo_count: 0 });
        return;
    }
    const data = await api(`/api/projects/${currentProjectId}/history`);
    if (data && data.history) setHistoryState(data.history);
}

function showToast(message, type = 'info', options = {}) {
    if (!toastStack || !message) return;
    const el = document.createElement('div');
    el.className = `toast-item ${type}`;
    el.textContent = message;
    if (typeof options.onClick === 'function') {
        el.classList.add('clickable');
        el.title = options.actionText || '点击定位';
        el.addEventListener('click', () => options.onClick());
    }
    toastStack.appendChild(el);
    requestAnimationFrame(() => el.classList.add('show'));
    setTimeout(() => {
        el.classList.remove('show');
        setTimeout(() => el.remove(), 220);
    }, 2200);
}

function formatOperationMessage(op) {
    if (!op || !op.action) return '';
    if (op.action === 'clip_created') return `已新增片段 ${op.clip_id || ''}`.trim();
    if (op.action === 'clip_updated') {
        const fields = (op.changed_fields || []).slice(0, 3).join(', ');
        return fields ? `已更新片段字段: ${fields}` : '片段已更新';
    }
    if (op.action === 'clip_deleted') return `已删除片段 ${op.clip_id || ''}`.trim();
    if (op.action === 'i2v_attached') return 'I2V 候选已挂到时间轴';
    if (op.action === 'timeline_synced_from_scenes') return `已同步 ${op.scene_count || 0} 个分镜到时间轴`;
    if (op.action === 'batch_imported') return `批量导入完成：${op.scene_count || 0} 个分镜，${op.issues_count || 0} 条提示`;
    if (op.action === 'import_issues_resolved') return `已处理 ${op.resolved_count || 0} 条导入问题`;
    if (op.action === 'import_issues_reopened') return `已恢复 ${op.reopened_count || 0} 条问题`;
    if (op.action === 'import_issue_suggestion_applied') return '已应用自动修复建议';
    if (op.action === 'preflight_fix_applied') return `已应用修复: ${op.fix_action || ''}`;
    return '';
}

function jumpToScene(sceneIndex) {
    if (!Number.isInteger(sceneIndex) || sceneIndex < 0 || sceneIndex >= scenes.length) return;
    activeSceneIndex = sceneIndex;
    setActiveSceneCard(sceneIndex);
    scrollActiveSceneIntoView();
    updateSubtitlePreview();
    flashTimelineSegment(sceneIndex);
}

function flashTimelineSegment(sceneIndex) {
    if (!Number.isInteger(sceneIndex) || sceneIndex < 0) return;
    const target = document.querySelector(`.timeline-segment[data-scene-index="${sceneIndex}"]`);
    if (!target) return;
    target.classList.remove('issue-focus');
    // Force reflow so repeated clicks can replay the animation.
    void target.offsetWidth;
    target.classList.add('issue-focus');
    setTimeout(() => target.classList.remove('issue-focus'), 760);
}

function clearBatchIssues() {
    selectedIssueIds = new Set();
    if (importIssueList) importIssueList.innerHTML = '';
    if (importIssuePanel) importIssuePanel.style.display = 'none';
}

function getUnresolvedImportIssues() {
    if (!Array.isArray(importIssues)) return [];
    return importIssues.filter((x) => !x?.resolved);
}

function getFilteredImportIssues() {
    if (!Array.isArray(importIssues)) return [];
    const status = issueFilterStatus ? String(issueFilterStatus.value || 'unresolved') : 'unresolved';
    const code = issueFilterCode ? String(issueFilterCode.value || '').trim().toLowerCase() : '';
    const level = issueFilterLevel ? String(issueFilterLevel.value || '').trim().toLowerCase() : '';
    let sceneFilter = null;
    if (issueFilterScene && String(issueFilterScene.value || '').trim()) {
        const parsed = parseInt(issueFilterScene.value, 10);
        if (!Number.isNaN(parsed)) sceneFilter = Math.max(0, parsed - 1);
    }
    return importIssues.filter((issue) => {
        const resolved = !!issue?.resolved;
        if (status === 'unresolved' && resolved) return false;
        if (status === 'resolved' && !resolved) return false;
        if (code && String(issue?.code || '').toLowerCase() !== code) return false;
        if (level && String(issue?.level || '').toLowerCase() !== level) return false;
        if (sceneFilter !== null) {
            const idx = Number.isInteger(issue?.scene_index) ? issue.scene_index : -9999;
            if (idx !== sceneFilter) return false;
        }
        return true;
    });
}

function renderBatchIssues(issues) {
    if (!importIssuePanel || !importIssueList) return;
    importIssueList.innerHTML = '';
    const safeIssues = Array.isArray(issues) ? issues : [];
    if (safeIssues.length === 0) {
        importIssuePanel.style.display = 'none';
        return null;
    }

    const levelRank = { error: 0, warning: 1, info: 2 };
    const normalized = safeIssues.map((issue, originalIndex) => {
        const level = String(issue?.level || 'warning').toLowerCase();
        const sceneIndex = Number.isInteger(issue?.scene_index) ? issue.scene_index : null;
        return {
            issue,
            originalIndex,
            level,
            sceneIndex,
            sceneSort: sceneIndex === null ? Number.MAX_SAFE_INTEGER : sceneIndex,
            levelSort: Number.isInteger(levelRank[level]) ? levelRank[level] : 99,
        };
    });
    normalized.sort((a, b) => {
        if (a.sceneSort !== b.sceneSort) return a.sceneSort - b.sceneSort;
        if (a.levelSort !== b.levelSort) return a.levelSort - b.levelSort;
        return a.originalIndex - b.originalIndex;
    });

    let firstSceneIndex = null;
    let currentGroup = null;
    let currentGroupKey = '';
    let issueNumber = 0;

    normalized.forEach((entry) => {
        issueNumber += 1;
        const sceneIndex = entry.sceneIndex;
        const groupKey = sceneIndex === null ? 'scene_unknown' : `scene_${sceneIndex}`;
        if (groupKey !== currentGroupKey) {
            currentGroupKey = groupKey;
            currentGroup = document.createElement('div');
            currentGroup.className = 'import-issue-group';

            const groupTitle = document.createElement('div');
            groupTitle.className = 'import-issue-group-title';
            groupTitle.textContent = sceneIndex === null ? '未定位分镜' : `分镜 #${sceneIndex + 1}`;
            currentGroup.appendChild(groupTitle);
            importIssueList.appendChild(currentGroup);
        }

        const item = document.createElement('div');
        item.className = `import-issue-item ${entry.level}`;
        const canJump = sceneIndex !== null && sceneIndex >= 0 && sceneIndex < scenes.length;
        if (canJump) {
            item.classList.add('clickable');
            item.title = '点击跳转到对应分镜';
            item.addEventListener('click', () => jumpToScene(sceneIndex));
            if (firstSceneIndex === null) firstSceneIndex = sceneIndex;
        }

        const title = document.createElement('div');
        title.className = 'import-issue-title';
        const levelText = entry.level === 'error' ? '错误' : (entry.level === 'warning' ? '警告' : '提示');
        title.textContent = `${levelText} #${issueNumber}`;

        const selector = document.createElement('input');
        selector.type = 'checkbox';
        selector.checked = selectedIssueIds.has(entry.issue?.id || '');
        selector.addEventListener('click', (evt) => evt.stopPropagation());
        selector.addEventListener('change', () => {
            const id = entry.issue?.id || '';
            if (!id) return;
            if (selector.checked) selectedIssueIds.add(id);
            else selectedIssueIds.delete(id);
        });
        title.prepend(selector);

        const message = document.createElement('div');
        message.className = 'import-issue-message';
        message.textContent = entry.issue?.message || entry.issue?.code || '导入阶段发现问题';

        const meta = document.createElement('div');
        meta.className = 'import-issue-meta';
        meta.textContent = entry.issue?.code ? `code: ${entry.issue.code}` : '';

        const actions = document.createElement('div');
        actions.className = 'import-issue-actions';
        const resolveBtn = document.createElement('button');
        resolveBtn.type = 'button';
        resolveBtn.className = 'btn btn-ghost btn-xs';
        resolveBtn.textContent = '标记已处理';
        resolveBtn.addEventListener('click', (evt) => {
            evt.stopPropagation();
            const issueId = entry.issue?.id || '';
            if (issueId) resolveImportIssue(issueId);
        });
        actions.appendChild(resolveBtn);

        if (entry.issue?.resolved) {
            const reopenBtn = document.createElement('button');
            reopenBtn.type = 'button';
            reopenBtn.className = 'btn btn-ghost btn-xs';
            reopenBtn.textContent = '恢复';
            reopenBtn.addEventListener('click', (evt) => {
                evt.stopPropagation();
                const issueId = entry.issue?.id || '';
                if (issueId) reopenImportIssue(issueId);
            });
            actions.appendChild(reopenBtn);
        }

        const scriptSuggestion = entry.issue?.suggestions?.default_script || '';
        if (entry.issue?.code === 'empty_script' && scriptSuggestion) {
            const fixScriptBtn = document.createElement('button');
            fixScriptBtn.type = 'button';
            fixScriptBtn.className = 'btn btn-ghost btn-xs';
            fixScriptBtn.textContent = '填充文案';
            fixScriptBtn.addEventListener('click', (evt) => {
                evt.stopPropagation();
                applyIssueSuggestion(entry.issue?.id, 'fill_script_template');
            });
            actions.appendChild(fixScriptBtn);
        }
        if (entry.issue?.code === 'image_unmatched') {
            const imageCandidates = entry.issue?.suggestions?.image_candidates || [];
            if (imageCandidates.length > 0) {
                const top = imageCandidates[0];
                const fixImageBtn = document.createElement('button');
                fixImageBtn.type = 'button';
                fixImageBtn.className = 'btn btn-ghost btn-xs';
                fixImageBtn.textContent = `换图: ${top.name}`;
                fixImageBtn.title = '使用最相似图片候选';
                fixImageBtn.addEventListener('click', (evt) => {
                    evt.stopPropagation();
                    applyIssueSuggestion(entry.issue?.id, 'apply_image_candidate', top.path);
                });
                actions.appendChild(fixImageBtn);
            }
        }

        item.appendChild(title);
        item.appendChild(message);
        if (meta.textContent) item.appendChild(meta);
        item.appendChild(actions);
        currentGroup.appendChild(item);
    });

    importIssuePanel.style.display = '';
    return firstSceneIndex;
}

async function resolveImportIssue(issueId) {
    if (!currentProjectId || !issueId) return;
    const result = await apiPost(`/api/projects/${currentProjectId}/import-issues/resolve`, { issue_id: issueId });
    if (result?.error) {
        showToast(result.error, 'error');
        return;
    }
    importIssues = Array.isArray(result?.issues) ? result.issues : importIssues;
    selectedIssueIds.delete(issueId);
    const filtered = getFilteredImportIssues();
    renderBatchIssues(filtered);
    if (getUnresolvedImportIssues().length === 0) {
        clearBatchIssues();
        showToast('导入问题已全部处理', 'success');
    }
}

async function reopenImportIssue(issueId) {
    if (!currentProjectId || !issueId) return;
    const result = await apiPost(`/api/projects/${currentProjectId}/import-issues/reopen`, { issue_id: issueId });
    if (result?.error) {
        showToast(result.error, 'error');
        return;
    }
    importIssues = Array.isArray(result?.issues) ? result.issues : importIssues;
    const filtered = getFilteredImportIssues();
    renderBatchIssues(filtered);
}

async function applyIssueSuggestion(issueId, action, candidatePath = '') {
    if (!currentProjectId || !issueId || !action) return;
    const payload = { issue_id: issueId, action };
    if (candidatePath) payload.candidate_path = candidatePath;
    const result = await apiPost(`/api/projects/${currentProjectId}/import-issues/apply`, payload);
    if (result?.error) {
        showToast(result.error, 'error');
        return;
    }
    if (Number.isInteger(result.scene_index) && result.scene) {
        scenes[result.scene_index] = normalizeScene(result.scene);
        renderScenes();
        updateTimeline();
    }
    if (result.timeline_sync) {
        await refreshRenderPlanSummary();
    }
    importIssues = Array.isArray(result?.issues) ? result.issues : importIssues;
    selectedIssueIds.delete(issueId);
    const filtered = getFilteredImportIssues();
    renderBatchIssues(filtered);
    if (Number.isInteger(result.scene_index)) jumpToScene(result.scene_index);
}

async function refreshIssueCenter() {
    if (!currentProjectId) return;
    const status = issueFilterStatus ? issueFilterStatus.value : 'unresolved';
    const params = new URLSearchParams();
    params.set('include_resolved', status === 'all' || status === 'resolved' ? '1' : '0');
    if (issueFilterCode && issueFilterCode.value.trim()) params.set('code', issueFilterCode.value.trim());
    if (issueFilterLevel && issueFilterLevel.value) params.set('level', issueFilterLevel.value);
    if (issueFilterScene && issueFilterScene.value.trim()) {
        const n = Math.max(1, parseInt(issueFilterScene.value, 10) || 1);
        params.set('scene_index', String(n - 1));
    }
    const result = await api(`/api/projects/${currentProjectId}/import-issues?${params.toString()}`);
    if (result?.error) return;
    const incoming = Array.isArray(result.issues) ? result.issues : [];
    if (status === 'all') {
        importIssues = incoming;
    } else {
        // Keep local full list if possible; merge by id.
        const map = new Map();
        (Array.isArray(importIssues) ? importIssues : []).forEach((x) => map.set(x?.id, x));
        incoming.forEach((x) => map.set(x?.id, x));
        importIssues = Array.from(map.values());
    }
    renderBatchIssues(status === 'all' ? incoming : getFilteredImportIssues());
}

async function resolveSelectedIssues() {
    if (!currentProjectId || selectedIssueIds.size === 0) return;
    const result = await apiPost(`/api/projects/${currentProjectId}/import-issues/resolve`, {
        issue_ids: Array.from(selectedIssueIds),
    });
    if (result?.error) {
        showToast(result.error, 'error');
        return;
    }
    importIssues = Array.isArray(result?.issues) ? result.issues : importIssues;
    selectedIssueIds = new Set();
    renderBatchIssues(getFilteredImportIssues());
}

async function reopenSelectedIssues() {
    if (!currentProjectId || selectedIssueIds.size === 0) return;
    const result = await apiPost(`/api/projects/${currentProjectId}/import-issues/reopen`, {
        issue_ids: Array.from(selectedIssueIds),
    });
    if (result?.error) {
        showToast(result.error, 'error');
        return;
    }
    importIssues = Array.isArray(result?.issues) ? result.issues : importIssues;
    selectedIssueIds = new Set();
    renderBatchIssues(getFilteredImportIssues());
}

function handleHistoryShortcuts(e) {
    const target = e.target;
    const tag = (target && target.tagName ? target.tagName.toLowerCase() : '');
    const isInputLike = tag === 'input' || tag === 'textarea' || (target && target.isContentEditable);
    if (isInputLike) return;
    const ctrl = e.ctrlKey || e.metaKey;
    if (!ctrl) return;

    const key = (e.key || '').toLowerCase();
    if (key === 'z' && !e.shiftKey) {
        e.preventDefault();
        undoHistory();
        return;
    }
    if ((key === 'z' && e.shiftKey) || key === 'y') {
        e.preventDefault();
        redoHistory();
    }
}

function applyServerMeta(data) {
    if (!data || typeof data !== 'object') return;
    if (data.history) setHistoryState(data.history);
    const opMsg = formatOperationMessage(data.operation);
    if (opMsg) {
        const idx = Number.isInteger(data.operation?.source_scene_index) ? data.operation.source_scene_index : null;
        if (idx !== null) {
            showToast(opMsg, 'success', {
                actionText: '点击跳转到对应分镜',
                onClick: () => jumpToScene(idx),
            });
        } else {
            showToast(opMsg, 'success');
        }
    }
}

async function undoHistory() {
    if (!currentProjectId || historyState.undo_count <= 0) return;
    const result = await apiPost(`/api/projects/${currentProjectId}/history/undo`, {});
    if (result?.error) {
        showToast(result.error, 'error');
        return;
    }
    await loadProject(currentProjectId);
    scrollActiveSceneIntoView();
    showToast('已撤销', 'info');
}

async function redoHistory() {
    if (!currentProjectId || historyState.redo_count <= 0) return;
    const result = await apiPost(`/api/projects/${currentProjectId}/history/redo`, {});
    if (result?.error) {
        showToast(result.error, 'error');
        return;
    }
    await loadProject(currentProjectId);
    scrollActiveSceneIntoView();
    showToast('已重做', 'info');
}

// ============ Image Upload ============
async function handleImageUpload(e) {
    const files = e.target.files;
    if (files.length) await uploadImageFiles(files);
    imageInput.value = '';
}

async function uploadImageFiles(files) {
    if (!currentProjectId) return;

    const formData = new FormData();
    for (const f of files) {
        formData.append('images', f);
    }

    const result = await fetch(`/api/projects/${currentProjectId}/images`, {
        method: 'POST',
        body: formData,
    }).then(r => r.json());

    if (result.paths) {
        result.paths.forEach(path => {
            const name = path.split(/[\\/]/).pop();
            uploadedImages.push({
                path,
                name,
                url: `/api/image-file?path=${encodeURIComponent(path)}`,
            });
        });
        renderImageList();
        updateSceneImageOptions();
    }
}

function renderImageList() {
    imageList.innerHTML = '';
    uploadedImages.forEach((img, i) => {
        const div = document.createElement('div');
        div.className = 'image-item';
        div.innerHTML = `
            <img src="${img.url}" alt="${img.name}">
            <span class="image-name">${img.name}</span>
        `;
        imageList.appendChild(div);
    });
}

// ============ BGM Upload ============
async function handleBgmUpload(e) {
    const file = e.target.files[0];
    if (!file || !currentProjectId) return;

    const formData = new FormData();
    formData.append('bgm', file);

    const result = await fetch(`/api/projects/${currentProjectId}/bgm`, {
        method: 'POST',
        body: formData,
    }).then(r => r.json());

    if (result.path) {
        bgmName.textContent = file.name;
        bgmInfo.style.display = 'flex';
        bgmUploadZone.style.display = 'none';
        updateDuckingHint();
    }
    bgmInput.value = '';
}

// ============ Scene Management ============
function addScene() {
    scenes.push(normalizeScene({
        image: '',
        script: '',
        duration: 5,
        ken_burns: 'zoom_in_center',
        transition: 'fade',
        transition_duration: 0.8,
    }));
    resetPacingResults();
    resetDuckingResults();
    renderScenes();
    updateTimeline();
    updateSubtitlePreview();
    scheduleProjectSave(120);
}

function removeScene(index) {
    scenes.splice(index, 1);
    if (activeSceneIndex >= scenes.length) activeSceneIndex = scenes.length - 1;
    resetPacingResults();
    resetDuckingResults();
    renderScenes();
    updateTimeline();
    updateSubtitlePreview();
    scheduleProjectSave(120);
}

function moveScene(index, direction) {
    const newIndex = index + direction;
    if (newIndex < 0 || newIndex >= scenes.length) return;
    [scenes[index], scenes[newIndex]] = [scenes[newIndex], scenes[index]];
    activeSceneIndex = newIndex;
    resetPacingResults();
    resetDuckingResults();
    renderScenes();
    updateTimeline();
    updateSubtitlePreview();
    scheduleProjectSave(120);
}

function getSceneDisplayOrder() {
    const count = scenes.length;
    const fallback = Array.from({ length: count }, (_, i) => i);
    if (!renderPlanCache || !Array.isArray(renderPlanCache.scenes) || renderPlanCache.scenes.length === 0) {
        return fallback;
    }
    const used = new Set();
    const order = [];
    renderPlanCache.scenes.forEach((s, i) => {
        const idx = Number.isInteger(s.source_scene_index) ? s.source_scene_index : i;
        if (idx >= 0 && idx < count && !used.has(idx)) {
            used.add(idx);
            order.push(idx);
        }
    });
    for (let i = 0; i < count; i++) {
        if (!used.has(i)) order.push(i);
    }
    return order;
}

function setActiveSceneCard(sceneIndex) {
    $$('.scene-card').forEach(c => c.classList.remove('active'));
    const target = document.querySelector(`.scene-card[data-scene-index="${sceneIndex}"]`);
    if (target) target.classList.add('active');
    highlightActiveTimelineSegment();
}

function jumpToSceneIndex(sceneIndex) {
    const idx = Number(sceneIndex);
    if (!Number.isInteger(idx) || idx < 0 || idx >= scenes.length) {
        showToast(`无法定位分镜 ${idx + 1}`, 'warn');
        return;
    }
    activeSceneIndex = idx;
    selectedTimelineScenes = new Set([idx]);
    renderScenes();
    setTimeout(() => {
        scrollActiveSceneIntoView();
        highlightActiveTimelineSegment();
        updateSubtitlePreview();
    }, 30);
}

function applyMissedIndicesToSelection(indices = []) {
    const valid = (indices || [])
        .map((idx) => Number(idx))
        .filter((idx) => Number.isInteger(idx) && idx >= 0 && idx < scenes.length);
    if (valid.length === 0) {
        showToast('没有可补选的分镜', 'info');
        return;
    }
    valid.forEach((idx) => selectedTimelineScenes.add(idx));
    if (!Number.isInteger(activeSceneIndex) || activeSceneIndex < 0 || !scenes[activeSceneIndex]) {
        activeSceneIndex = valid[0];
    }
    updateTimeline();
    updateTimelineSelectionBadge();
    showToast(`已补选 ${valid.length} 个未命中分镜`, 'success');
}

function applySceneIndicesSelection(indices = [], mode = 'replace') {
    const valid = (indices || [])
        .map((idx) => Number(idx))
        .filter((idx) => Number.isInteger(idx) && idx >= 0 && idx < scenes.length);
    if (valid.length === 0) return false;
    if (mode === 'replace') {
        selectedTimelineScenes = new Set(valid);
    } else {
        valid.forEach((idx) => selectedTimelineScenes.add(idx));
    }
    if (!Number.isInteger(activeSceneIndex) || activeSceneIndex < 0 || !scenes[activeSceneIndex]) {
        activeSceneIndex = valid[0];
    }
    updateTimeline();
    updateTimelineSelectionBadge();
    return true;
}

async function fetchPartialRenderSuggestion(forceRefresh = false) {
    if (!currentProjectId) return null;
    if (!forceRefresh && partialRenderSuggestionCache) return partialRenderSuggestionCache;
    try {
        const data = await api(`/api/projects/${currentProjectId}/partial-render/suggest`);
        if (data && !data.error) {
            partialRenderSuggestionCache = data;
            return data;
        }
    } catch (e) {
        // Keep null when suggestion API unavailable.
    }
    return null;
}

function renderRenderStrategyHint() {
    if (!renderStrategyHint) return;
    const total = Math.max(1, Number(scenes.length || 1));
    const mode = partialRenderMode ? String(partialRenderMode.value || 'auto') : 'auto';
    const partialChecked = !!(partialRenderSelectedOnly && partialRenderSelectedOnly.checked);
    const manualSelected = Array.from(selectedTimelineScenes).filter((idx) => Number.isInteger(idx) && idx >= 0 && idx < scenes.length).length;
    const changedCount = changedSceneSuggestionSet.size;
    const hasBaseline = !!partialRenderSuggestionCache?.has_baseline;

    let effective = 'full';
    let targetCount = total;
    let reason = '全量渲染';

    if (!partialChecked || mode === 'force_full') {
        effective = 'full';
        targetCount = total;
        reason = mode === 'force_full' ? '策略强制全量' : '未启用局部重渲';
    } else if (mode === 'force_partial') {
        const count = manualSelected > 0 ? manualSelected : changedCount;
        if (count > 0) {
            effective = 'partial';
            targetCount = count;
            reason = manualSelected > 0 ? '按手动选择分镜局部重渲' : '按变更分镜局部重渲';
        } else {
            effective = 'full';
            targetCount = total;
            reason = hasBaseline ? '无可局部分镜，回退全量' : '基线未建立，回退全量';
        }
    } else {
        const count = manualSelected > 0 ? manualSelected : changedCount;
        if (count > 0) {
            const ratio = count / total;
            if (manualSelected === 0 && ratio > AUTO_PARTIAL_MAX_RATIO) {
                effective = 'full';
                targetCount = total;
                reason = `变更占比 ${(ratio * 100).toFixed(0)}% 过高，自动全量`;
            } else {
                effective = 'partial';
                targetCount = count;
                reason = manualSelected > 0 ? '按手动选择分镜局部重渲' : '按自动识别变更局部重渲';
            }
        } else {
            effective = 'full';
            targetCount = total;
            reason = hasBaseline ? '未检测到变更，自动全量' : '基线未建立，自动全量';
        }
    }

    const reuse = Math.max(0, total - targetCount);
    renderStrategyHint.classList.remove('partial', 'full');
    renderStrategyHint.classList.add(effective === 'partial' ? 'partial' : 'full');
    renderStrategyHint.textContent = `重渲预估：${effective === 'partial' ? '局部' : '全量'}（${targetCount}/${total}）${reuse > 0 ? `，预计复用 ${reuse}` : ''} · ${reason}`;
}

function renderPartialSuggestionHint() {
    const changed = Array.from(changedSceneSuggestionSet).filter((idx) => Number.isInteger(idx)).sort((a, b) => a - b);
    if (timelineChangedHint) {
        if (!partialRenderSuggestionCache || !partialRenderSuggestionCache.has_baseline) {
            timelineChangedHint.textContent = '变更 基线未建立';
            timelineChangedHint.classList.remove('active');
        } else {
            timelineChangedHint.textContent = `变更 ${changed.length}/${Number(partialRenderSuggestionCache.total_scene_count || scenes.length || 0)}`;
            timelineChangedHint.classList.toggle('active', changed.length > 0);
        }
    }
    if (btnTimelineSelectChanged) {
        btnTimelineSelectChanged.disabled = !(changed.length > 0);
    }
}

async function refreshPartialRenderSuggestionUI(forceRefresh = false) {
    const suggest = await fetchPartialRenderSuggestion(forceRefresh);
    const changed = Array.isArray(suggest?.changed_scene_indices) ? suggest.changed_scene_indices : [];
    changedSceneSuggestionSet = new Set(
        changed
            .map((idx) => Number(idx))
            .filter((idx) => Number.isInteger(idx) && idx >= 0 && idx < scenes.length)
    );
    renderPartialSuggestionHint();
    renderRenderStrategyHint();
    updateTimeline();
}

function selectSuggestedChangedScenes() {
    const changed = Array.from(changedSceneSuggestionSet).sort((a, b) => a - b);
    if (changed.length === 0) {
        showToast('当前没有可选中的变更分镜', 'info');
        return;
    }
    applySceneIndicesSelection(changed, 'replace');
    showToast(`已选中 ${changed.length} 个变更分镜`, 'success');
}

function scrollActiveSceneIntoView() {
    const target = document.querySelector(`.scene-card[data-scene-index="${activeSceneIndex}"]`);
    if (!target) return;
    target.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function highlightActiveTimelineSegment() {
    const segments = $$('.timeline-segment');
    segments.forEach(s => s.classList.remove('active'));
    const target = document.querySelector(`.timeline-segment[data-scene-index="${activeSceneIndex}"]`);
    if (!target) return;
    target.classList.add('active');
    if (timelineTrack && typeof target.scrollIntoView === 'function') {
        target.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
    }
}

function moveSceneByDisplayPosition(displayIndex, direction) {
    const order = getSceneDisplayOrder();
    const newDisplayIndex = displayIndex + direction;
    if (newDisplayIndex < 0 || newDisplayIndex >= order.length) return;
    const a = order[displayIndex];
    const b = order[newDisplayIndex];
    [scenes[a], scenes[b]] = [scenes[b], scenes[a]];
    activeSceneIndex = b;
    resetPacingResults();
    resetDuckingResults();
    renderScenes();
    updateTimeline();
    updateSubtitlePreview();
    scheduleProjectSave(120);
}

function renderScenes() {
    if (scenes.length === 0) {
        sceneListEl.innerHTML = `
            <div class="empty-state">
                <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1"><rect x="2" y="2" width="20" height="20" rx="2.18" ry="2.18"/><line x1="7" y1="2" x2="7" y2="22"/><line x1="17" y1="2" x2="17" y2="22"/><line x1="2" y1="12" x2="22" y2="12"/></svg>
                <p>还没有分镜</p>
                <p class="text-muted">点击上方「添加分镜」开始编辑</p>
            </div>
        `;
        sceneCountEl.textContent = '0';
        totalDurationEl.textContent = '0.0';
        updateSubtitlePreview();
        return;
    }

    sceneListEl.innerHTML = '';

    const displayOrder = getSceneDisplayOrder();
    displayOrder.forEach((sceneIndex, displayIndex) => {
        let scene = scenes[sceneIndex];
        scene = normalizeScene(scene);
        scenes[sceneIndex] = scene;
        const card = document.createElement('div');
        const isExpanded = (sceneIndex === activeSceneIndex);
        card.className = 'scene-card' + (isExpanded ? ' active expanded' : '');
        card.dataset.sceneIndex = sceneIndex;

        const imgUrl = _getImgUrl(scene.image);
        const imgName = scene.image ? scene.image.split(/[\\/]/).pop() : '';
        const scriptSnippet = (scene.script || '').substring(0, 50) + ((scene.script || '').length > 50 ? '...' : '');

        let imgOptions = '<option value="">选择图片...</option>';
        uploadedImages.forEach(img => {
            const sel = (scene.image === img.path) ? ' selected' : '';
            imgOptions += `<option value="${_escAttr(img.path)}"${sel}>${_esc(img.name)}</option>`;
        });
        if (scene.image && !uploadedImages.find(x => x.path === scene.image)) {
            imgOptions += `<option value="${_escAttr(scene.image)}" selected>${_esc(imgName)}</option>`;
        }

        const kbOptions = [
            ['zoom_in_center', '中心放大'], ['zoom_out_center', '中心缩小'],
            ['pan_left_to_right', '左到右平移'], ['pan_right_to_left', '右到左平移'],
            ['pan_up_to_down', '上到下平移'], ['zoom_in_top_left', '左上放大'], ['static', '静止'],
        ].map(([v, l]) => `<option value="${v}"${scene.ken_burns === v ? ' selected' : ''}>${l}</option>`).join('');

        const trOptions = [
            ['fade', '淡入淡出'], ['slideup', '上滑'], ['slidedown', '下滑'], ['slideleft', '左滑'],
            ['circleopen', '圆形展开'], ['radial', '径向擦除'], ['wipeup', '向上擦除'],
            ['dissolve', '溶解'], ['smoothup', '平滑上移'],
        ].map(([v, l]) => `<option value="${v}"${scene.transition === v ? ' selected' : ''}>${l}</option>`).join('');

        const visualMode = scene.visual_mode || 'static';
        const routeReason = scene.i2v_route_reason || '';
        const providerHint = scene.i2v_provider_hint || 'local_mvp';
        const sceneType = scene.i2v_scene_type || 'general';
        const motionOptions = I2V_MOTION_PRESETS
            .map(([value, label]) => `<option value="${value}"${scene.i2v_motion_preset === value ? ' selected' : ''}>${label}</option>`)
            .join('');
        const selectedCandidate = getSceneSelectedCandidate(scene);
        ensureComparePair(scene);
        const candidatePreview = selectedCandidate
            ? `
                <video
                    class="scene-i2v-preview"
                    src="${getVideoFileUrl(selectedCandidate.path)}"
                    controls
                    autoplay
                    loop
                    playsinline
                    muted
                    preload="metadata"
                ></video>
            `
            : '';
        const rankedCandidates = [...(scene.i2v_candidates || [])].sort((a, b) => {
            if (a.id === scene.i2v_selected) return -1;
            if (b.id === scene.i2v_selected) return 1;
            return getCandidateScore(b) - getCandidateScore(a);
        });
        const candidateItems = rankedCandidates
            .map((candidate) => {
                const isSelected = candidate.id === scene.i2v_selected;
                const score = getCandidateScore(candidate);
                const thumb = `
                    <video
                        src="${getVideoFileUrl(candidate.path)}"
                        autoplay
                        loop
                        muted
                        playsinline
                        preload="metadata"
                    ></video>
                `;
                return `
                    <button
                        type="button"
                        class="i2v-candidate${isSelected ? ' selected' : ''}"
                        data-candidate-id="${_escAttr(candidate.id)}"
                    >
                        <span class="i2v-candidate-thumb">${thumb}</span>
                        <span class="i2v-candidate-meta">
                            <strong>${isSelected ? '已选中' : '候选'}</strong>
                            <span>${_esc(candidate.motion_variant || candidate.motion_preset || 'dynamic')}</span>
                            <span>${_esc(candidate.provider_label || candidate.provider_hint || 'local_mvp')}</span>
                            <span class="i2v-candidate-score">${getCandidateScoreStars(score)} ${score ? `${score}/5` : '未评分'}</span>
                        </span>
                    </button>
                `;
            })
            .join('');
        const compareOpen = !!scene.i2v_compare_open && (scene.i2v_candidates || []).length >= 2;
        const compareCandidates = rankedCandidates;
        const compareOptions = compareCandidates
            .map((candidate) => {
                const score = getCandidateScore(candidate);
                return `<option value="${_escAttr(candidate.id)}">${_esc(candidate.motion_variant || candidate.motion_preset || candidate.id)}${score ? ` · ${score}/5` : ''}</option>`;
            })
            .join('');
        const compareLeft = getSceneCandidateById(scene, scene.i2v_compare_left) || compareCandidates[0] || null;
        const compareRight = getSceneCandidateById(scene, scene.i2v_compare_right) || compareCandidates[1] || compareLeft;
        const buildComparePane = (candidate, side) => {
            if (!candidate) return '<div class="text-muted">暂无候选</div>';
            const score = getCandidateScore(candidate);
            const optionValue = candidate.id || '';
            return `
                <div class="i2v-compare-pane" data-compare-side="${side}">
                    <div class="i2v-compare-head">
                        <select class="select-field i2v-compare-select" data-compare-side="${side}">
                            ${compareOptions.replace(`value="${_escAttr(optionValue)}"`, `value="${_escAttr(optionValue)}" selected`)}
                        </select>
                        <button type="button" class="btn btn-ghost btn-xs btn-i2v-compare-apply" data-candidate-id="${_escAttr(candidate.id)}">采用此候选</button>
                    </div>
                    <video class="i2v-compare-video" src="${getVideoFileUrl(candidate.path)}" controls autoplay loop muted playsinline preload="metadata"></video>
                    <div class="i2v-compare-meta">
                        <span>${_esc(candidate.motion_variant || candidate.motion_preset || 'dynamic')}</span>
                        <span>${_esc(candidate.provider_label || candidate.provider_hint || 'local_mvp')}</span>
                    </div>
                    <div class="i2v-score-row">
                        <span class="i2v-score-label">${getCandidateScoreStars(score)} ${score ? `${score}/5` : '未评分'}</span>
                        <div class="i2v-score-actions">
                            <button type="button" class="i2v-score-btn${score === 3 ? ' active' : ''}" data-candidate-id="${_escAttr(candidate.id)}" data-score="3">3</button>
                            <button type="button" class="i2v-score-btn${score === 4 ? ' active' : ''}" data-candidate-id="${_escAttr(candidate.id)}" data-score="4">4</button>
                            <button type="button" class="i2v-score-btn${score === 5 ? ' active' : ''}" data-candidate-id="${_escAttr(candidate.id)}" data-score="5">5</button>
                        </div>
                    </div>
                </div>
            `;
        };
        const compareSection = (scene.i2v_candidates || []).length >= 2
            ? `
                <div class="scene-i2v-compare ${compareOpen ? 'open' : ''}">
                    <div class="scene-i2v-compare-grid">
                        ${buildComparePane(compareLeft, 'left')}
                        ${buildComparePane(compareRight, 'right')}
                    </div>
                </div>
            `
            : '';

        card.innerHTML = `
            <div class="scene-compact">
                <div class="scene-thumb">
                    ${imgUrl ? `<img src="${imgUrl}" alt="">` : '<div class="no-img">无图</div>'}
                </div>
                <div class="scene-info">
                    <div class="scene-info-top">
                        <span class="scene-number">#${displayIndex + 1}</span>
                        <span class="scene-time-badge">${scene.duration || 5}s</span>
                    </div>
                    <div class="scene-info-script">${_esc(scriptSnippet) || '<span class="text-muted">无脚本</span>'}</div>
                </div>
                <div class="scene-actions">
                    <button class="btn btn-ghost btn-xs btn-move-up" title="上移">↑</button>
                    <button class="btn btn-ghost btn-xs btn-move-down" title="下移">↓</button>
                    <button class="btn btn-ghost btn-xs btn-delete-scene" title="删除">×</button>
                </div>
            </div>
            <div class="scene-editor">
                <div class="editor-row">
                    <div class="editor-preview">
                        ${imgUrl ? `<img src="${imgUrl}" alt="">` : '<div class="no-img-lg">选择图片</div>'}
                    </div>
                    <div class="editor-fields">
                        <div class="form-group">
                            <label>图片</label>
                            <select class="select-field scene-image-selector">${imgOptions}</select>
                        </div>
                        <div class="form-group">
                            <div style="display:flex; justify-content: space-between; align-items: center; margin-bottom: 5px;">
                                <label>解说脚本</label>
                                <label style="font-size: 12px; display:flex; align-items: center; gap: 5px; cursor: pointer;">
                                    <input type="checkbox" class="is-multi-role" ${(scene.dialogues && scene.dialogues.length > 0) ? 'checked' : ''}>
                                    多角色配音
                                </label>
                            </div>
                            <!-- 单一角色模式 -->
                            <textarea class="scene-script" rows="3" placeholder="输入这一幕的解说词..." style="${(scene.dialogues && scene.dialogues.length > 0) ? 'display:none;' : ''}">${_esc(scene.script || '')}</textarea>
                            
                            <!-- 多角色模式 -->
                            <div class="multi-role-container" style="${(scene.dialogues && scene.dialogues.length > 0) ? 'display:flex;' : 'display:none;'} flex-direction: column; gap: 8px;">
                                <div class="dialogue-list">
                                   ${(scene.dialogues || []).map((diag, dIdx) => _renderDialogueLine(diag, dIdx)).join('')}
                                </div>
                                <button type="button" class="btn btn-ghost btn-sm btn-add-dialogue" style="width: 100%;">+ 添加一段台词</button>
                            </div>
                        </div>
                        <div class="scene-i2v-panel">
                            <div class="scene-i2v-row">
                                <div class="form-group" style="flex:1;">
                                    <label>画面模式</label>
                                    <select class="select-field scene-visual-mode">
                                        <option value="static"${visualMode === 'static' ? ' selected' : ''}>静态图</option>
                                        <option value="i2v"${visualMode === 'i2v' ? ' selected' : ''}>AI 动态镜头</option>
                                    </select>
                                </div>
                                <div class="form-group" style="flex:1;">
                                    <label>运动预设</label>
                                    <select class="select-field scene-i2v-motion">${motionOptions}</select>
                                </div>
                            </div>
                            <div class="text-muted" style="font-size:12px; margin:-4px 0 8px 0;">
                                自动路由：${_esc(sceneType)} / ${_esc(providerHint)}${routeReason ? ` · ${_esc(routeReason)}` : ''}
                            </div>
                            <div class="form-group">
                                <label>动效提示词</label>
                                <textarea class="scene-i2v-prompt" rows="2" placeholder="例如：背景粒子漂浮，镜头轻微推进">${_esc(scene.i2v_prompt || '')}</textarea>
                            </div>
                            <div class="scene-i2v-actions">
                                <button type="button" class="btn btn-ghost btn-sm btn-i2v-route">自动匹配</button>
                                <button type="button" class="btn btn-ghost btn-sm btn-i2v-generate">生成动态镜头</button>
                                <button type="button" class="btn btn-ghost btn-sm btn-i2v-regenerate">重新生成</button>
                                <button type="button" class="btn btn-ghost btn-sm btn-i2v-compare-toggle">${compareOpen ? '收起对比' : '候选对比'}</button>
                                <button type="button" class="btn btn-ghost btn-sm btn-i2v-auto-pick">评分选优</button>
                                <span class="scene-i2v-status">${_esc(scene.i2v_status || 'idle')}</span>
                            </div>
                            ${candidatePreview ? `<div class="scene-i2v-selected">${candidatePreview}</div>` : ''}
                            ${candidateItems ? `<div class="scene-i2v-candidates">${candidateItems}</div>` : '<div class="text-muted" style="font-size:12px;">还没有动态候选，生成后可在这里预览和选择</div>'}
                            ${compareSection}
                        </div>
                    </div>
                </div>
                <div class="scene-controls">
                    <div class="control-group">
                        <label>时长 (秒)</label>
                        <input type="number" class="scene-duration input-field" value="${scene.duration || 5}" min="1" max="60" step="0.5">
                    </div>
                    <div class="control-group">
                        <label>动效</label>
                        <select class="scene-ken-burns select-field">${kbOptions}</select>
                    </div>
                    <div class="control-group">
                        <label>转场</label>
                        <select class="scene-transition select-field">${trOptions}</select>
                    </div>
                    <div class="control-group">
                        <label>转场时长</label>
                        <input type="number" class="scene-trans-dur input-field" value="${scene.transition_duration || 0.8}" min="0.2" max="3" step="0.1">
                    </div>
                </div>
            </div>
        `;

        // Click compact row to toggle expand.
        card.querySelector('.scene-compact').addEventListener('click', (e) => {
            if (e.target.closest('button')) return;
            const wasActive = (activeSceneIndex === sceneIndex);
            activeSceneIndex = wasActive ? -1 : sceneIndex;
            $$('.scene-card').forEach(c => c.classList.remove('active', 'expanded'));
            if (!wasActive) {
                card.classList.add('active', 'expanded');
                setTimeout(() => card.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 50);
            }
            updateTimeline();
            updateSubtitlePreview();
        });

        // Move / Delete (stopPropagation to prevent expand toggle)
        card.querySelector('.btn-move-up').addEventListener('click', (e) => { e.stopPropagation(); moveSceneByDisplayPosition(displayIndex, -1); });
        card.querySelector('.btn-move-down').addEventListener('click', (e) => { e.stopPropagation(); moveSceneByDisplayPosition(displayIndex, 1); });
        card.querySelector('.btn-delete-scene').addEventListener('click', (e) => { e.stopPropagation(); removeScene(sceneIndex); });

        // Image selector ? update both thumbnails
        const imgSelect = card.querySelector('.scene-image-selector');
        imgSelect.addEventListener('change', () => {
            scenes[sceneIndex].image = imgSelect.value;
            scenes[sceneIndex].fallback_image = imgSelect.value;
            const newUrl = _getImgUrl(imgSelect.value);
            card.querySelector('.scene-thumb').innerHTML = newUrl ? `<img src="${newUrl}" alt="">` : '<div class="no-img">无图</div>';
        card.querySelector('.editor-preview').innerHTML = newUrl ? `<img src="${newUrl}" alt="">` : '<div class="no-img-lg">选择图片</div>';
            scheduleProjectSave();
        });

        const visualModeSelect = card.querySelector('.scene-visual-mode');
        const motionPresetSelect = card.querySelector('.scene-i2v-motion');
        const i2vPromptInput = card.querySelector('.scene-i2v-prompt');
        const btnI2vGenerate = card.querySelector('.btn-i2v-generate');
        const btnI2vRegenerate = card.querySelector('.btn-i2v-regenerate');
        const btnI2vRoute = card.querySelector('.btn-i2v-route');
        const btnI2vCompareToggle = card.querySelector('.btn-i2v-compare-toggle');
        const btnI2vAutoPick = card.querySelector('.btn-i2v-auto-pick');

        visualModeSelect.addEventListener('change', () => {
            scenes[sceneIndex].visual_mode = visualModeSelect.value;
            if (visualModeSelect.value !== 'i2v') {
                scenes[sceneIndex].i2v_status = scenes[sceneIndex].i2v_candidates?.length ? 'done' : 'idle';
            }
            renderScenes();
            scheduleProjectSave();
        });

        motionPresetSelect.addEventListener('change', () => {
            scenes[sceneIndex].i2v_motion_preset = motionPresetSelect.value;
            scheduleProjectSave();
        });

        i2vPromptInput.addEventListener('input', (e) => {
            scenes[sceneIndex].i2v_prompt = e.target.value;
            scheduleProjectSave(700);
        });

        btnI2vGenerate.addEventListener('click', () => generateSceneI2V(sceneIndex));
        btnI2vRegenerate.addEventListener('click', () => regenerateSceneI2V(sceneIndex));
        if (btnI2vRoute) btnI2vRoute.addEventListener('click', () => autoRouteSceneI2V(sceneIndex));
        if (btnI2vAutoPick) btnI2vAutoPick.addEventListener('click', () => autoPickSceneI2V(sceneIndex));
        if (btnI2vCompareToggle) {
            btnI2vCompareToggle.addEventListener('click', () => {
                scenes[sceneIndex].i2v_compare_open = !scenes[sceneIndex].i2v_compare_open;
                ensureComparePair(scenes[sceneIndex]);
                renderScenes();
                scheduleProjectSave(120);
            });
        }

        card.querySelectorAll('.i2v-candidate').forEach((btn) => {
            btn.addEventListener('click', () => {
                const candidateId = btn.dataset.candidateId;
                if (candidateId) {
                    selectSceneI2V(sceneIndex, candidateId);
                }
            });
        });
        card.querySelectorAll('.i2v-compare-select').forEach((selectEl) => {
            selectEl.addEventListener('change', () => {
                const side = selectEl.dataset.compareSide;
                const value = selectEl.value || '';
                if (side === 'left') scenes[sceneIndex].i2v_compare_left = value;
                if (side === 'right') scenes[sceneIndex].i2v_compare_right = value;
                ensureComparePair(scenes[sceneIndex]);
                renderScenes();
                scheduleProjectSave(120);
            });
        });
        card.querySelectorAll('.btn-i2v-compare-apply').forEach((btn) => {
            btn.addEventListener('click', () => {
                const candidateId = btn.dataset.candidateId;
                if (candidateId) selectSceneI2V(sceneIndex, candidateId);
            });
        });
        card.querySelectorAll('.i2v-score-btn').forEach((btn) => {
            btn.addEventListener('click', () => {
                const candidateId = btn.dataset.candidateId;
                const score = Number(btn.dataset.score || 0);
                if (!candidateId || !Number.isFinite(score) || score <= 0) return;
                const candidate = getSceneCandidateById(scenes[sceneIndex], candidateId);
                if (!candidate) return;
                candidate.score = Math.max(1, Math.min(5, Math.round(score)));
                renderScenes();
                scheduleProjectSave(120);
            });
        });

        // Script ? update compact preview
        card.querySelector('.scene-script').addEventListener('input', (e) => {
            scenes[sceneIndex].script = e.target.value;
            const sn = e.target.value.substring(0, 50) + (e.target.value.length > 50 ? '...' : '');
            card.querySelector('.scene-info-script').textContent = sn || '无脚本';
            scheduleProjectSave(700);
        });

        // ------------------ Multi-role Handlers ------------------
        card.querySelector('.is-multi-role').addEventListener('change', (e) => {
            const isMulti = e.target.checked;
            if (isMulti) {
                scenes[sceneIndex].dialogues = [];
                if (scenes[sceneIndex].script) {
                    scenes[sceneIndex].dialogues.push({ desc: '', text: scenes[sceneIndex].script, voice: $('#ttsVoice').value, rate: $('#ttsRate').value, volume: '+0%', pitch: '+0Hz' });
                } else {
                    scenes[sceneIndex].dialogues.push({ desc: '', text: '', voice: $('#ttsVoice').value, rate: $('#ttsRate').value, volume: '+0%', pitch: '+0Hz' });
                }
            } else {
                if (scenes[sceneIndex].dialogues) {
                    scenes[sceneIndex].script = scenes[sceneIndex].dialogues.map(d => d.text).join(' ');
                    scenes[sceneIndex].dialogues = null;
                }
            }
            renderScenes(); // Re-render this card to show/hide sections
            scheduleProjectSave();
        });

        if (scenes[sceneIndex].dialogues && scenes[sceneIndex].dialogues.length > 0) {
            const diagList = card.querySelector('.dialogue-list');
            diagList.addEventListener('input', (e) => {
                if (e.target.classList.contains('diag-text')) {
                    const idx = parseInt(e.target.closest('.dialogue-line').dataset.index);
                    scenes[sceneIndex].dialogues[idx].text = e.target.value;
                    const fullText = scenes[sceneIndex].dialogues.map(d => d.text).join(' ');
                    const sn = fullText.substring(0, 50) + (fullText.length > 50 ? '...' : '');
                    card.querySelector('.scene-info-script').textContent = sn || '无脚本';
                    scheduleProjectSave(700);
                }
                if (e.target.classList.contains('diag-desc')) {
                    const idx = parseInt(e.target.closest('.dialogue-line').dataset.index);
                    scenes[sceneIndex].dialogues[idx].desc = e.target.value;
                    scheduleProjectSave(700);
                }
            });
            diagList.addEventListener('change', (e) => {
                if (e.target.classList.contains('diag-voice')) {
                    const idx = parseInt(e.target.closest('.dialogue-line').dataset.index);
                    scenes[sceneIndex].dialogues[idx].voice = e.target.value;
                    scheduleProjectSave();
                }
                if (e.target.classList.contains('diag-rate')) {
                    const idx = parseInt(e.target.closest('.dialogue-line').dataset.index);
                    scenes[sceneIndex].dialogues[idx].rate = e.target.value;
                    scheduleProjectSave();
                }
                if (e.target.classList.contains('diag-volume')) {
                    const idx = parseInt(e.target.closest('.dialogue-line').dataset.index);
                    scenes[sceneIndex].dialogues[idx].volume = e.target.value;
                    scheduleProjectSave();
                }
                if (e.target.classList.contains('diag-pitch')) {
                    const idx = parseInt(e.target.closest('.dialogue-line').dataset.index);
                    scenes[sceneIndex].dialogues[idx].pitch = e.target.value;
                    scheduleProjectSave();
                }
            });
            diagList.addEventListener('click', (e) => {
                const btn = e.target.closest('.btn-remove-diag');
                if (btn) {
                    const idx = parseInt(btn.closest('.dialogue-line').dataset.index);
                    scenes[sceneIndex].dialogues.splice(idx, 1);
                    renderScenes();
                    scheduleProjectSave();
                }
            });
            
            card.querySelector('.btn-add-dialogue').addEventListener('click', () => {
                scenes[sceneIndex].dialogues.push({ desc: '', text: '', voice: $('#ttsVoice').value, rate: $('#ttsRate').value, volume: '+0%', pitch: '+0Hz' });
                renderScenes();
                scheduleProjectSave();
            });
        }
        // -------------------------------------------------------------

        // Controls
        card.querySelector('.scene-duration').addEventListener('change', (e) => {
            const desired = parseFloat(e.target.value) || 5;
            applySceneDuration(sceneIndex, desired, { ripple: !!(timelineRippleMode && timelineRippleMode.checked) });
            updateTimeline();
            scheduleProjectSave();
        });
        card.querySelector('.scene-ken-burns').addEventListener('change', (e) => { scenes[sceneIndex].ken_burns = e.target.value; scheduleProjectSave(); });
        card.querySelector('.scene-transition').addEventListener('change', (e) => { scenes[sceneIndex].transition = e.target.value; scheduleProjectSave(); });
        card.querySelector('.scene-trans-dur').addEventListener('change', (e) => {
            scenes[sceneIndex].transition_duration = parseFloat(e.target.value) || 0.8;
            updateTimeline();
            scheduleProjectSave();
        });

        sceneListEl.appendChild(card);
    });

    sceneCountEl.textContent = scenes.length;
    updateTimeline();
    updateSubtitlePreview();
}

async function generateSceneI2V(index) {
    if (!currentProjectId || !scenes[index]) return;
    const scene = scenes[index];
    if (!scene.image) {
        alert('请先选择图片再生成 I2V');
        return;
    }
    scene.i2v_status = 'generating';
    renderScenes();
    try {
        const result = await apiPost(`/api/projects/${currentProjectId}/scenes/${index}/i2v/generate`, {
            prompt: scene.i2v_prompt || '',
            motion_preset: scene.i2v_motion_preset || 'slow_push',
            auto_route: scene.i2v_auto_route !== false,
            candidate_count: 3,
        });
        if (result.error) throw new Error(result.error);
        scenes[index] = normalizeScene(result.scene || scene);
        renderScenes();
        scheduleProjectSave(120);
    } catch (e) {
        scenes[index].visual_mode = 'static';
        scenes[index].i2v_status = 'failed';
        renderScenes();
        alert(e.message);
    }
}

async function regenerateSceneI2V(index) {
    if (!currentProjectId || !scenes[index]) return;
    const scene = scenes[index];
    scene.i2v_status = 'generating';
    renderScenes();
    try {
        const result = await apiPost(`/api/projects/${currentProjectId}/scenes/${index}/i2v/regenerate`, {
            prompt: scene.i2v_prompt || '',
            motion_preset: scene.i2v_motion_preset || 'slow_push',
            auto_route: scene.i2v_auto_route !== false,
            candidate_count: 3,
        });
        if (result.error) throw new Error(result.error);
        scenes[index] = normalizeScene(result.scene || scene);
        renderScenes();
        scheduleProjectSave(120);
    } catch (e) {
        scenes[index].i2v_status = 'failed';
        renderScenes();
        alert(e.message);
    }
}

async function selectSceneI2V(index, candidateId) {
    if (!currentProjectId || !scenes[index]) return;
    try {
        const result = await apiPost(`/api/projects/${currentProjectId}/scenes/${index}/i2v/select`, {
            candidate_id: candidateId,
        });
        if (result.error) throw new Error(result.error);
        scenes[index] = normalizeScene(result.scene || scenes[index]);
        renderScenes();
        scheduleProjectSave(120);
    } catch (e) {
        alert(e.message);
    }
}

async function autoPickSceneI2V(index) {
    if (!scenes[index]) return;
    const candidates = scenes[index].i2v_candidates || [];
    if (candidates.length === 0) {
        showToast('当前分镜暂无候选可选优', 'info');
        return;
    }
    const best = [...candidates].sort((a, b) => {
        const scoreDiff = getCandidateScore(b) - getCandidateScore(a);
        if (scoreDiff !== 0) return scoreDiff;
        return String(a.id || '').localeCompare(String(b.id || ''));
    })[0];
    if (!best || !best.id) {
        showToast('未找到可用候选', 'warn');
        return;
    }
    await selectSceneI2V(index, best.id);
    showToast(`已按评分选优：${getCandidateScore(best) || 0}/5`, 'success');
}

async function autoRouteSceneI2V(index) {
    if (!currentProjectId || !scenes[index]) return;
    try {
        const scene = scenes[index];
        const result = await apiPost(`/api/projects/${currentProjectId}/scenes/${index}/i2v/route`, {
            prompt: scene.i2v_prompt || '',
            auto_route: true,
            force: true,
        });
        if (result.error) throw new Error(result.error);
        scenes[index] = normalizeScene(result.scene || scene);
        renderScenes();
        scheduleProjectSave(120);
        const route = result.route || {};
        showToast(`已自动匹配：${route.motion_preset || 'slow_push'} / ${route.provider_hint || 'local_mvp'}`, 'success');
    } catch (e) {
        showToast(e.message || '自动匹配失败', 'error');
    }
}

async function batchGenerateI2V() {
    if (!currentProjectId) return;
    const targets = scenes
        .map((s, i) => ({ scene: s, index: i }))
        .filter((x) => (x.scene?.visual_mode || 'static') === 'i2v');
    if (targets.length === 0) {
        showToast('没有可批量生成的 I2V 分镜', 'info');
        return;
    }
    btnBatchI2VGenerate && (btnBatchI2VGenerate.disabled = true);
    let success = 0;
    const logs = [{ stage: 'prepare', message: `准备批量生成 ${targets.length} 个 I2V 分镜` }];
    for (const item of targets) {
        const idx = item.index + 1;
        const provider = item.scene?.i2v_provider_hint || 'local_mvp';
        const motion = item.scene?.i2v_motion_preset || 'slow_push';
        logs.push({ stage: 'compose', message: `正在生成分镜 ${idx}/${scenes.length} · ${provider}/${motion}` });
        showLocalProgressBoard({
            message: `批量 I2V 生成中 ${success}/${targets.length}`,
            progress: Math.round((success / Math.max(1, targets.length)) * 100),
            stages: [
                { label: '准备', state: 'done' },
                { label: 'I2V 批量', state: 'active' },
                { label: '完成', state: 'pending' },
            ],
            queues: [
                { label: 'I2V 补全', done: success, total: targets.length, active: `分镜 ${idx}`, state: 'active' },
            ],
            logs,
        });
        try {
            await generateSceneI2V(item.index);
            success += 1;
            logs.push({ stage: 'done', message: `分镜 ${idx} 已完成` });
        } catch (e) {
            logs.push({ stage: 'compose', message: `分镜 ${idx} 失败：${e.message || '未知错误'}` });
        }
    }
    btnBatchI2VGenerate && (btnBatchI2VGenerate.disabled = false);
    showLocalProgressBoard({
        message: `批量 I2V 已结束 ${success}/${targets.length}`,
        progress: 100,
        stages: [
            { label: '准备', state: 'done' },
            { label: 'I2V 批量', state: 'done' },
            { label: '完成', state: 'done' },
        ],
        queues: [
            { label: 'I2V 补全', done: success, total: targets.length, active: '', state: success === targets.length ? 'done' : 'error' },
        ],
        logs,
    });
    snapshotProgressHistory('批量 I2V', {
        message: `批量 I2V 已结束 ${success}/${targets.length}`,
        stages: [
            { label: '准备', state: 'done' },
            { label: 'I2V 批量', state: 'done' },
            { label: '完成', state: 'done' },
        ],
        queues: [
            { label: 'I2V 补全', done: success, total: targets.length, active: '', state: success === targets.length ? 'done' : 'error' },
        ],
        logs,
    }, success === targets.length ? 'done' : 'error');
    showToast(`I2V 批量完成：${success}/${targets.length}`, success === targets.length ? 'success' : 'warn');
}

async function retryFailedI2V() {
    if (!currentProjectId) return;
    const targets = scenes
        .map((s, i) => ({ scene: s, index: i }))
        .filter((x) => (x.scene?.i2v_status || '') === 'failed');
    if (targets.length === 0) {
        showToast('没有失败的 I2V 分镜', 'info');
        return;
    }
    btnRetryFailedI2V && (btnRetryFailedI2V.disabled = true);
    let success = 0;
    const logs = [{ stage: 'prepare', message: `准备重试 ${targets.length} 个失败的 I2V 分镜` }];
    for (const item of targets) {
        const idx = item.index + 1;
        logs.push({ stage: 'compose', message: `正在重试分镜 ${idx}/${scenes.length}` });
        showLocalProgressBoard({
            message: `I2V 重试中 ${success}/${targets.length}`,
            progress: Math.round((success / Math.max(1, targets.length)) * 100),
            stages: [
                { label: '准备', state: 'done' },
                { label: 'I2V 重试', state: 'active' },
                { label: '完成', state: 'pending' },
            ],
            queues: [
                { label: 'I2V 重试', done: success, total: targets.length, active: `分镜 ${idx}`, state: 'active' },
            ],
            logs,
        });
        try {
            await regenerateSceneI2V(item.index);
            success += 1;
            logs.push({ stage: 'done', message: `分镜 ${idx} 重试成功` });
        } catch (e) {
            logs.push({ stage: 'compose', message: `分镜 ${idx} 重试失败：${e.message || '未知错误'}` });
        }
    }
    btnRetryFailedI2V && (btnRetryFailedI2V.disabled = false);
    showLocalProgressBoard({
        message: `I2V 重试结束 ${success}/${targets.length}`,
        progress: 100,
        stages: [
            { label: '准备', state: 'done' },
            { label: 'I2V 重试', state: 'done' },
            { label: '完成', state: 'done' },
        ],
        queues: [
            { label: 'I2V 重试', done: success, total: targets.length, active: '', state: success === targets.length ? 'done' : 'error' },
        ],
        logs,
    });
    snapshotProgressHistory('I2V 重试', {
        message: `I2V 重试结束 ${success}/${targets.length}`,
        stages: [
            { label: '准备', state: 'done' },
            { label: 'I2V 重试', state: 'done' },
            { label: '完成', state: 'done' },
        ],
        queues: [
            { label: 'I2V 重试', done: success, total: targets.length, active: '', state: success === targets.length ? 'done' : 'error' },
        ],
        logs,
    }, success === targets.length ? 'done' : 'error');
    showToast(`I2V 重试完成：${success}/${targets.length}`, success === targets.length ? 'success' : 'warn');
}

// Get image URL (works for both uploaded and batch-imported images)
function _getImgUrl(path) {
    if (!path) return '';
    const found = uploadedImages.find(x => x.path === path);
    return found ? found.url : `/api/image-file?path=${encodeURIComponent(path)}`;
}

// HTML escape helper for text content
function _esc(str) {
    const d = document.createElement('div');
    d.textContent = str || '';
    return d.innerHTML;
}

// HTML escape helper for attribute values (preserves backslashes, escapes quotes)
function _escAttr(str) {
    return (str || '').replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function _renderDialogueLine(diag, idx) {
    const voiceOpts = [
        ['xiaoxiao', 'xiaoxiao(濂?'],
        ['xiaoyi', 'xiaoyi(濂?'],
        ['yunjian', 'yunjian'],
        ['yunxi', 'yunxi'],
        ['yunxia', 'yunxia'],
        ['yunyang', 'yunyang'],
        ['xiaobei', 'xiaobei(濂?'],
        ['xiaoni', 'xiaoni(濂?'],
        ['hiugaai', 'hiugaai(濂?'],
        ['hiumaan', 'hiumaan(濂?'],
        ['wanlung', 'wanlung'],
        ['hsiaochen', 'hsiaochen(濂?'],
        ['hsiaoyu', 'hsiaoyu(濂?'],
        ['yunjhe', 'yunjhe'],
    ].map(([v, l]) => `<option value="${v}" ${diag.voice === v ? 'selected' : ''}>${l}</option>`).join('');
    
    const rateOpts = [
        ['-20%', '-20%'], ['-10%', '-10%'], ['+0%', '0%'], ['+10%', '+10%'], ['+20%', '+20%']
    ].map(([v, l]) => `<option value="${v}" ${diag.rate === v ? 'selected' : ''}>${l}</option>`).join('');

    const volOpts = [
        ['-20%', '-20%'], ['-10%', '-10%'], ['+0%', '0%'], ['+10%', '+10%'], ['+20%', '+20%']
    ].map(([v, l]) => `<option value="${v}" ${diag.volume === v ? 'selected' : ''}>${l}</option>`).join('');

    const pitchOpts = [
        ['-10Hz', '-10Hz'], ['-5Hz', '-5Hz'], ['+0Hz', '0Hz'], ['+5Hz', '+5Hz'], ['+10Hz', '+10Hz']
    ].map(([v, l]) => `<option value="${v}" ${diag.pitch === v ? 'selected' : ''}>${l}</option>`).join('');

    return `
        <div class="dialogue-line" data-index="${idx}" style="display:flex; gap:5px; align-items:flex-start; background:rgba(255,255,255,0.03); padding:8px; border-radius:6px; border: 1px solid var(--border-light);">
            <div style="display:flex; flex-direction:column; gap:4px; flex:1;">
                <input type="text" class="diag-desc input-field" value="${_escAttr(diag.desc || '')}" placeholder="角色名（如：旁白）" style="padding: 4px; font-size: 12px; height: 26px; border-bottom: 1px dashed var(--border-light); background: transparent; color: var(--accent-light);">
                <textarea class="diag-text input-field" rows="1" style="min-height: 28px; padding: 6px; font-size: 13px;" placeholder="台词...">${_esc(diag.text || '')}</textarea>
            </div>
            <div style="display:flex; flex-direction:column; gap:4px; width: 95px;">
                <select class="diag-voice select-field" style="padding:4px; font-size:11px; height: 26px;" title="角色配音">${voiceOpts}</select>
                <div style="display:flex; gap:2px;">
                    <select class="diag-rate select-field" style="padding:4px 2px; font-size:10px; height: 24px; flex:1;" title="语速">${rateOpts}</select>
                    <select class="diag-volume select-field" style="padding:4px 2px; font-size:10px; height: 24px; flex:1;" title="闊抽噺">${volOpts}</select>
                    <select class="diag-pitch select-field" style="padding:4px 2px; font-size:10px; height: 24px; flex:1;" title="闊宠皟">${pitchOpts}</select>
                </div>
            </div>
            <button class="btn btn-ghost btn-xs btn-remove-diag" title="删除当前段落" style="padding: 2px; align-self: center;">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
            </button>
        </div>
    `;
}

function updateSceneImageOptions() {
    $$('.scene-image-selector').forEach((sel, i) => {
        const currentValue = sel.value;
        sel.innerHTML = '<option value="">选择图片...</option>';
        uploadedImages.forEach(img => {
            const opt = document.createElement('option');
            opt.value = img.path;
            opt.textContent = img.name;
            if (img.path === currentValue) opt.selected = true;
            sel.appendChild(opt);
        });
    });
}

// ============ Timeline ============
function updateTimeline() {
    const timelineScenes = (renderPlanCache && Array.isArray(renderPlanCache.scenes) && renderPlanCache.scenes.length > 0)
        ? renderPlanCache.scenes
        : scenes;
    let totalDur = calculateEffectiveDuration(timelineScenes);
    totalDurationEl.textContent = totalDur.toFixed(1);

    timelineTrack.innerHTML = '';
    if (totalDur === 0) return;

    timelineScenes.forEach((s, i) => {
        const seg = document.createElement('div');
        const sceneIndex = Number.isInteger(s.source_scene_index) ? s.source_scene_index : i;
        seg.className = 'timeline-segment'
            + (sceneIndex === activeSceneIndex ? ' active' : '')
            + (changedSceneSuggestionSet.has(sceneIndex) ? ' changed' : '')
            + (selectedTimelineScenes.has(sceneIndex) ? ' selected' : '');
        seg.dataset.sceneIndex = String(sceneIndex);
        const pct = ((s.duration || 5) / totalDur * 100);
        seg.style.width = pct + '%';
        seg.textContent = sceneIndex + 1;
        seg.title = `Scene #${sceneIndex + 1}: ${(s.duration || 5).toFixed(1)}s${changedSceneSuggestionSet.has(sceneIndex) ? ' · 已变更' : ''}`;
        seg.addEventListener('click', (evt) => {
            if (evt.ctrlKey || evt.metaKey) {
                if (selectedTimelineScenes.has(sceneIndex)) selectedTimelineScenes.delete(sceneIndex);
                else selectedTimelineScenes.add(sceneIndex);
            } else {
                selectedTimelineScenes = new Set([sceneIndex]);
                activeSceneIndex = sceneIndex;
                setActiveSceneCard(sceneIndex);
                updateSubtitlePreview();
            }
            updateTimelineSelectionBadge();
            updateTimeline();
        });
        const handle = document.createElement('span');
        handle.className = 'resize-handle';
        handle.addEventListener('mousedown', (e) => {
            e.preventDefault();
            e.stopPropagation();
            beginTimelineDrag(sceneIndex, e.clientX, totalDur);
        });
        seg.appendChild(handle);
        timelineTrack.appendChild(seg);
    });
    sceneCountEl.textContent = String(
        (renderPlanCache && Array.isArray(renderPlanCache.scenes))
            ? (renderPlanCache.scene_count ?? renderPlanCache.scenes.length)
            : scenes.length
    );
    updateTimelineSelectionBadge();
    highlightActiveTimelineSegment();
    renderRenderStrategyHint();
    updateSubtitleEditorSceneHint();
}

function beginTimelineDrag(sceneIndex, startX, totalDurationAtStart) {
    if (!Number.isInteger(sceneIndex) || !scenes[sceneIndex] || !timelineTrack) return;
    timelineDragState = {
        sceneIndex,
        startX,
        startDuration: Number(scenes[sceneIndex].duration || 5),
        totalDurationAtStart: Math.max(1, Number(totalDurationAtStart || calculateEffectiveDuration(scenes))),
        ripple: !!(timelineRippleMode && timelineRippleMode.checked),
        hadOverflow: false,
    };
}

function _clampSceneDuration(sec) {
    return Math.max(1.0, Math.min(20.0, Math.round(Number(sec || 5) * 2) / 2));
}

function applySceneDuration(sceneIndex, targetDuration, options = {}) {
    if (!Number.isInteger(sceneIndex) || !scenes[sceneIndex]) return { changed: false, overflow: false };
    renderPlanCache = null;
    const ripple = !!options.ripple;
    const nextDuration = _clampSceneDuration(targetDuration);
    const current = Number(scenes[sceneIndex].duration || 5);
    const delta = nextDuration - current;
    if (Math.abs(delta) < 1e-6) return { changed: false, overflow: false };
    scenes[sceneIndex].duration = nextDuration;
    if (!ripple) return { changed: true, overflow: false };

    let remaining = delta;
    for (let idx = sceneIndex + 1; idx < scenes.length; idx += 1) {
        const clip = scenes[idx];
        if (!clip) continue;
        const cur = Number(clip.duration || 5);
        if (remaining > 0) {
            const reducible = Math.max(0, cur - 1.0);
            const take = Math.min(reducible, remaining);
            if (take > 0) {
                clip.duration = _clampSceneDuration(cur - take);
                remaining -= take;
            }
        } else if (remaining < 0) {
            const increasable = Math.max(0, 20.0 - cur);
            const add = Math.min(increasable, -remaining);
            if (add > 0) {
                clip.duration = _clampSceneDuration(cur + add);
                remaining += add;
            }
        }
        if (Math.abs(remaining) < 1e-6) break;
    }
    return { changed: true, overflow: Math.abs(remaining) > 1e-6 };
}

function onTimelineDrag(e) {
    if (!timelineDragState || !timelineTrack) return;
    const trackRect = timelineTrack.getBoundingClientRect();
    const deltaX = Number(e.clientX || 0) - Number(timelineDragState.startX || 0);
    const secPerPx = timelineDragState.totalDurationAtStart / Math.max(1, trackRect.width || 1);
    const rawDuration = timelineDragState.startDuration + deltaX * secPerPx;
    const snapped = _clampSceneDuration(rawDuration);
    const idx = timelineDragState.sceneIndex;
    if (!scenes[idx]) return;
    if (Math.abs(Number(scenes[idx].duration || 0) - snapped) < 1e-6) return;
    const result = applySceneDuration(idx, snapped, { ripple: timelineDragState.ripple });
    if (result.overflow) timelineDragState.hadOverflow = true;
    renderScenes();
    updateTimeline();
    updateSubtitlePreview();
}

function endTimelineDrag() {
    if (!timelineDragState) return;
    if (timelineDragState.hadOverflow) {
        showToast('波纹补偿已到边界，部分时长无法继续平衡', 'warn');
    }
    timelineDragState = null;
    scheduleProjectSave(120);
}

function updateTimelineSelectionBadge() {
    if (timelineSelectionCount) timelineSelectionCount.textContent = String(selectedTimelineScenes.size);
}

function applyTimelineBatchDuration(delta) {
    const targets = Array.from(selectedTimelineScenes).filter((idx) => Number.isInteger(idx) && scenes[idx]);
    if (targets.length === 0) {
        showToast('请先在时间轴上 Ctrl+点击选择分镜', 'info');
        return;
    }
    renderPlanCache = null;
    const useRipple = !!(timelineRippleMode && timelineRippleMode.checked);
    const ordered = targets.sort((a, b) => a - b);
    let hasOverflow = false;
    ordered.forEach((idx) => {
        const cur = Number(scenes[idx].duration || 5);
        const next = _clampSceneDuration(cur + delta);
        const result = applySceneDuration(idx, next, { ripple: useRipple });
        hasOverflow = hasOverflow || !!result.overflow;
    });
    renderScenes();
    updateTimeline();
    updateSubtitlePreview();
    scheduleProjectSave(120);
    if (hasOverflow) showToast('波纹补偿已到边界，部分分镜未完全抵消', 'warn');
}

function applyTimelineBatchTransition() {
    const targets = Array.from(selectedTimelineScenes).filter((idx) => Number.isInteger(idx) && scenes[idx]);
    if (targets.length === 0) {
        showToast('请先在时间轴上 Ctrl+点击选择分镜', 'info');
        return;
    }
    const transition = timelineBatchTransition ? String(timelineBatchTransition.value || '').trim() : '';
    if (!transition) {
        showToast('请先选择要批量应用的转场类型', 'info');
        return;
    }
    const transitionDur = timelineBatchTransitionDur
        ? Math.max(0.2, Math.min(3.0, Number(timelineBatchTransitionDur.value || 0.8)))
        : 0.8;
    renderPlanCache = null;
    targets.forEach((idx) => {
        scenes[idx].transition = transition;
        scenes[idx].transition_duration = transitionDur;
    });
    renderScenes();
    updateTimeline();
    scheduleProjectSave(120);
    showToast(`已批量应用转场：${transition}（${transitionDur.toFixed(1)}s）`, 'success');
}

function toggleTimelineBoxSelectMode() {
    timelineBoxSelectEnabled = !timelineBoxSelectEnabled;
    if (btnTimelineBoxSelect) {
        btnTimelineBoxSelect.classList.toggle('btn-accent', timelineBoxSelectEnabled);
        btnTimelineBoxSelect.textContent = timelineBoxSelectEnabled ? '框选中' : '框选';
    }
    showToast(timelineBoxSelectEnabled ? '框选已开启，拖动时间轴可多选' : '框选已关闭', 'info');
}

function startTimelineBoxSelect(e) {
    if (!timelineBoxSelectEnabled || !timelineTrack) return;
    if (e.button !== 0) return;
    if (e.target && e.target.closest('.timeline-segment')) return;
    const rect = timelineTrack.getBoundingClientRect();
    const startX = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
    const lasso = document.createElement('div');
    lasso.className = 'timeline-lasso';
    lasso.style.left = `${startX}px`;
    lasso.style.width = '0px';
    timelineTrack.appendChild(lasso);
    timelineBoxSelectState = { startX, currentX: startX, lasso, append: !!(e.ctrlKey || e.metaKey) };
    e.preventDefault();
}

function onTimelineBoxSelectMove(e) {
    if (!timelineBoxSelectState || !timelineTrack) return;
    const rect = timelineTrack.getBoundingClientRect();
    const currentX = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
    timelineBoxSelectState.currentX = currentX;
    const left = Math.min(timelineBoxSelectState.startX, currentX);
    const width = Math.abs(currentX - timelineBoxSelectState.startX);
    if (timelineBoxSelectState.lasso) {
        timelineBoxSelectState.lasso.style.left = `${left}px`;
        timelineBoxSelectState.lasso.style.width = `${width}px`;
    }
}

function endTimelineBoxSelect() {
    if (!timelineBoxSelectState || !timelineTrack) return;
    const left = Math.min(timelineBoxSelectState.startX, timelineBoxSelectState.currentX);
    const right = Math.max(timelineBoxSelectState.startX, timelineBoxSelectState.currentX);
    const selected = [];
    timelineTrack.querySelectorAll('.timeline-segment').forEach((seg) => {
        const segLeft = seg.offsetLeft;
        const segRight = segLeft + seg.offsetWidth;
        if (segRight >= left && segLeft <= right) {
            const idx = parseInt(seg.dataset.sceneIndex || '', 10);
            if (!Number.isNaN(idx)) selected.push(idx);
        }
    });
    if (!timelineBoxSelectState.append) selectedTimelineScenes = new Set();
    selected.forEach((idx) => selectedTimelineScenes.add(idx));
    if (timelineBoxSelectState.lasso && timelineBoxSelectState.lasso.parentNode) {
        timelineBoxSelectState.lasso.parentNode.removeChild(timelineBoxSelectState.lasso);
    }
    timelineBoxSelectState = null;
    updateTimelineSelectionBadge();
    updateTimeline();
}

function applyTimelineBatchProperties() {
    const targets = Array.from(selectedTimelineScenes).filter((idx) => Number.isInteger(idx) && scenes[idx]);
    if (targets.length === 0) {
        showToast('请先选择分镜', 'info');
        return;
    }
    const durationSet = timelineBatchDurationSet ? Number(timelineBatchDurationSet.value || 0) : 0;
    const motion = timelineBatchMotion ? String(timelineBatchMotion.value || '').trim() : '';
    const subStyle = timelineBatchSubtitleStyle ? String(timelineBatchSubtitleStyle.value || '').trim() : '';
    const transition = timelineBatchTransition ? String(timelineBatchTransition.value || '').trim() : '';
    const transitionDur = timelineBatchTransitionDur
        ? Math.max(0.2, Math.min(3.0, Number(timelineBatchTransitionDur.value || 0.8)))
        : 0.8;
    let changed = 0;
    targets.forEach((idx) => {
        const scene = scenes[idx];
        if (!scene) return;
        if (Number.isFinite(durationSet) && durationSet > 0) {
            scene.duration = _clampSceneDuration(durationSet);
            changed += 1;
        }
        if (transition) {
            scene.transition = transition;
            scene.transition_duration = transitionDur;
            changed += 1;
        }
        if (motion) {
            scene.i2v_motion_preset = motion;
            changed += 1;
        }
        if (subStyle) {
            scene.subtitle_style_override = subStyle;
            changed += 1;
        }
    });
    if (!changed) {
        showToast('请至少设置一个批量属性', 'info');
        return;
    }
    if (subStyle && subtitleStyle) subtitleStyle.value = subStyle;
    renderPlanCache = null;
    renderScenes();
    updateTimeline();
    updateSubtitlePreview();
    scheduleProjectSave(120);
    showToast(`已批量更新 ${targets.length} 个分镜属性`, 'success');
}

// ============ Auto Pacing ============
function getPacingPayload() {
    const mode = pacingMode ? pacingMode.value : 'balanced';
    if (mode === 'conservative') {
        return {
            pacing: {
                mode: 'conservative',
                speech_factor: 1.12,
                min_scene_sec: 2.2,
                max_scene_sec: 14.0,
            },
        };
    }
    if (mode === 'aggressive') {
        return {
            pacing: {
                mode: 'aggressive',
                speech_factor: 0.95,
                min_scene_sec: 1.4,
                max_scene_sec: 9.0,
            },
        };
    }
    return {
        pacing: {
            mode: 'balanced',
            speech_factor: 1.05,
            min_scene_sec: 1.8,
            max_scene_sec: 12.0,
        },
    };
}

function getPacingPayloadByMode(mode) {
    if (mode === 'conservative') {
        return {
            pacing: {
                mode: 'conservative',
                speech_factor: 1.12,
                min_scene_sec: 2.2,
                max_scene_sec: 14.0,
            },
        };
    }
    if (mode === 'aggressive') {
        return {
            pacing: {
                mode: 'aggressive',
                speech_factor: 0.95,
                min_scene_sec: 1.4,
                max_scene_sec: 9.0,
            },
        };
    }
    return {
        pacing: {
            mode: 'balanced',
            speech_factor: 1.05,
            min_scene_sec: 1.8,
            max_scene_sec: 12.0,
        },
    };
}

function getTtsFitPayload() {
    return {
        voice: $('#ttsVoice')?.value || 'xiaoxiao',
        rate: $('#ttsRate')?.value || '+0%',
        volume: $('#ttsVolume')?.value || '+0%',
        pitch: $('#ttsPitch')?.value || '+0Hz',
        lead_in_sec: 0.25,
        tail_sec: 0.35,
        min_scene_sec: 1.8,
        max_scene_sec: 12.0,
        transition_guard_sec: 0.25,
    };
}

function resetPacingResults() {
    lastPacingRecommendations = [];
    lastTtsFitConfig = null;
    if (!pacingResults) return;
    pacingResults.innerHTML = '<p class="text-muted">暂无时长建议</p>';
}

function renderPacingResults(recommendations, totalDuration) {
    if (!pacingResults) return;
    if (!recommendations || recommendations.length === 0) {
        pacingResults.innerHTML = '<p class="text-muted">暂无时长建议</p>';
        return;
    }

    const rows = recommendations.map(rec => {
        const delta = (rec.recommended_duration - rec.current_duration).toFixed(2);
        const sign = delta >= 0 ? '+' : '';
        const probeHint = Number(rec.tts_duration_sec || 0) > 0
            ? `<span class="delta" style="opacity:.75;">语音 ${Number(rec.tts_duration_sec).toFixed(2)}s</span>`
            : '';
        return `
            <label class="pacing-row">
                <input type="checkbox" class="pacing-check" data-scene-index="${rec.scene_index}" checked>
                <span class="idx">#${rec.scene_index + 1}</span>
                <span>${rec.current_duration.toFixed(2)}s -> ${rec.recommended_duration.toFixed(2)}s</span>
                <span class="delta">${sign}${delta}s</span>
                ${probeHint}
            </label>
        `;
    }).join('');

    pacingResults.innerHTML = `
        <div class="pacing-total">预计总时长: ${Number(totalDuration || 0).toFixed(2)}s</div>
        ${rows}
    `;
}

async function previewPacingSuggestions() {
    if (!currentProjectId) return;
    if (!scenes || scenes.length === 0) {
        alert('请先添加至少一个分镜');
        return;
    }

    if (btnPacingPreview) {
        btnPacingPreview.disabled = true;
        btnPacingPreview.textContent = '计算中...';
    }
    try {
        const result = await apiPost(`/api/projects/${currentProjectId}/pacing/preview`, getPacingPayload());
        if (result.error) {
            alert(result.error);
            return;
        }
        lastPacingRecommendations = result.scene_recommendations || [];
        renderPacingResults(lastPacingRecommendations, result.estimated_total_duration);
    } catch (e) {
        alert('预览失败: ' + e.message);
    } finally {
        if (btnPacingPreview) {
            btnPacingPreview.disabled = false;
            btnPacingPreview.textContent = '预览建议';
        }
    }
}

async function applyPacingSuggestions() {
    if (!currentProjectId) return;
    if (!scenes || scenes.length === 0) {
        alert('请先添加至少一个分镜');
        return;
    }

    const checked = Array.from(document.querySelectorAll('.pacing-check:checked'))
        .map(el => parseInt(el.getAttribute('data-scene-index')))
        .filter(v => !Number.isNaN(v));

    if (btnPacingApply) {
        btnPacingApply.disabled = true;
        btnPacingApply.textContent = '应用中...';
    }
    try {
        const payload = {
            ...getPacingPayload(),
            apply_indices: checked,
        };
        if (lastPacingRecommendations.length > 0) {
            payload.scene_recommendations = lastPacingRecommendations;
        }
        const result = await apiPost(`/api/projects/${currentProjectId}/pacing/apply`, payload);
        if (result.error) {
            alert(result.error);
            return;
        }

        scenes = result.scenes || scenes;
        renderScenes();
        updateTimeline();
        alert(`已应用时长建议，当前预计总时长 ${Number(result.estimated_total_duration || 0).toFixed(2)}s`);
    } catch (e) {
        alert('应用失败: ' + e.message);
    } finally {
        if (btnPacingApply) {
            btnPacingApply.disabled = false;
            btnPacingApply.textContent = '应用勾选';
        }
    }
}

async function previewTtsFitSuggestions() {
    if (!currentProjectId) return;
    if (!scenes || scenes.length === 0) {
        alert('请先添加至少一个分镜');
        return;
    }

    if (btnTtsFitPreview) {
        btnTtsFitPreview.disabled = true;
        btnTtsFitPreview.textContent = '校准中...';
    }
    try {
        const payload = getTtsFitPayload();
        const result = await apiPost(`/api/projects/${currentProjectId}/tts-fit/preview`, payload);
        if (result.error) {
            alert(result.error);
            return;
        }
        lastPacingRecommendations = result.scene_recommendations || [];
        lastTtsFitConfig = result.fit_config || payload;
        renderPacingResults(lastPacingRecommendations, result.estimated_total_duration);
        showToast('已按当前 TTS 设置生成时长建议', 'success');
    } catch (e) {
        alert('配音校准失败: ' + e.message);
    } finally {
        if (btnTtsFitPreview) {
            btnTtsFitPreview.disabled = false;
            btnTtsFitPreview.textContent = '按配音校准';
        }
    }
}

async function applyTtsFitSuggestions() {
    if (!currentProjectId) return;
    if (!scenes || scenes.length === 0) {
        alert('请先添加至少一个分镜');
        return;
    }

    const checked = Array.from(document.querySelectorAll('.pacing-check:checked'))
        .map(el => parseInt(el.getAttribute('data-scene-index')))
        .filter(v => !Number.isNaN(v));

    if (btnTtsFitApply) {
        btnTtsFitApply.disabled = true;
        btnTtsFitApply.textContent = '应用中...';
    }
    try {
        const payload = {
            ...getTtsFitPayload(),
            fit_config: lastTtsFitConfig || getTtsFitPayload(),
            apply_indices: checked,
        };
        if (lastPacingRecommendations.length > 0) {
            payload.scene_recommendations = lastPacingRecommendations;
        }
        const result = await apiPost(`/api/projects/${currentProjectId}/tts-fit/apply`, payload);
        if (result.error) {
            alert(result.error);
            return;
        }

        scenes = (result.scenes || scenes).map(normalizeScene);
        renderScenes();
        updateTimeline();
        updateSubtitlePreview();
        scheduleProjectSave(120);
        showToast(`已应用配音校准，当前预计总时长 ${Number(result.estimated_total_duration || 0).toFixed(2)}s`, 'success');
    } catch (e) {
        alert('应用配音校准失败: ' + e.message);
    } finally {
        if (btnTtsFitApply) {
            btnTtsFitApply.disabled = false;
            btnTtsFitApply.textContent = '应用配音校准';
        }
    }
}

// ============ Ducking ============
function getDuckingPayload() {
    return {
        ducking: {
            enabled: !!(duckingEnabled && duckingEnabled.checked),
            ducking_db: duckingDb ? parseFloat(duckingDb.value || '-12') : -12,
            threshold_db: duckingThreshold ? parseFloat(duckingThreshold.value || '-28') : -28,
            attack_ms: duckingAttack ? parseInt(duckingAttack.value || '120') : 120,
            release_ms: duckingRelease ? parseInt(duckingRelease.value || '250') : 250,
            ratio: duckingRatio ? parseFloat(duckingRatio.value || '6') : 6,
        },
    };
}

function applyDuckingConfigToUI(cfg) {
    const conf = cfg || {};
    if (duckingEnabled) duckingEnabled.checked = !!conf.enabled;
    if (duckingDb) duckingDb.value = conf.ducking_db ?? -12;
    if (duckingThreshold) duckingThreshold.value = conf.threshold_db ?? -28;
    if (duckingAttack) duckingAttack.value = conf.attack_ms ?? 120;
    if (duckingRelease) duckingRelease.value = conf.release_ms ?? 250;
    if (duckingRatio) duckingRatio.value = conf.ratio ?? 6;
    const options = $('#duckingOptions');
    if (options && duckingEnabled) options.style.opacity = duckingEnabled.checked ? '1' : '0.6';
}

function resetDuckingResults() {
    lastDuckingPreview = null;
    if (!duckingResults) return;
    duckingResults.innerHTML = '<p class="text-muted">暂无 ducking 预览</p>';
}

function renderDuckingResults(data) {
    if (!duckingResults) return;
    const segments = data.speech_segments || [];
    const cfg = data.ducking_config || {};
    if (segments.length === 0) {
        duckingResults.innerHTML = `<p class="text-muted">未检测到语音段（或当前分镜无旁白）</p>`;
        return;
    }
    const maxEnd = segments.reduce((m, s) => Math.max(m, Number(s.end_ms || 0)), 0);
    const totalMs = Math.max(1, maxEnd);
    const timeline = segments.map(s => {
        const start = Number(s.start_ms || 0);
        const end = Number(s.end_ms || 0);
        const left = Math.max(0, Math.min(100, (start / totalMs) * 100));
        const width = Math.max(0.5, Math.min(100 - left, ((end - start) / totalMs) * 100));
        return `<div class="ducking-timeline-seg" style="left:${left.toFixed(2)}%; width:${width.toFixed(2)}%;"></div>`;
    }).join('');

    const top = `
        <div class="pacing-total">段数: ${segments.length} | Ducking: ${cfg.ducking_db}dB | Attack: ${cfg.attack_ms}ms | Release: ${cfg.release_ms}ms</div>
        <div class="ducking-legend"><span>0s</span><span>语音触发区（BGM 降低）</span><span>${(totalMs / 1000).toFixed(2)}s</span></div>
        <div class="ducking-timeline">${timeline}</div>
    `;
    const rows = segments.slice(0, 12).map(s => `
        <div class="ducking-segment">
            <span class="idx">#${(s.scene_index ?? 0) + 1}</span>
            <span>${(s.start_ms / 1000).toFixed(2)}s - ${(s.end_ms / 1000).toFixed(2)}s</span>
        </div>
    `).join('');
    const more = segments.length > 12 ? `<p class="text-muted" style="margin-top:6px;">仅展示前 12 段</p>` : '';
    duckingResults.innerHTML = top + rows + more;
}

async function previewDucking() {
    if (!currentProjectId) return;
    if (!scenes || scenes.length === 0) {
        alert('请先添加至少一个分镜');
        return;
    }
    if (btnDuckingPreview) {
        btnDuckingPreview.disabled = true;
        btnDuckingPreview.textContent = '预览中...';
    }
    try {
        const result = await apiPost(`/api/projects/${currentProjectId}/ducking/preview`, {
            ...getDuckingPayload(),
            scenes: scenes,
        });
        if (result.error) {
            alert(result.error);
            return;
        }
        lastDuckingPreview = result;
        renderDuckingResults(result);
    } catch (e) {
        alert('Ducking 预览失败: ' + e.message);
    } finally {
        if (btnDuckingPreview) {
            btnDuckingPreview.disabled = false;
            btnDuckingPreview.textContent = '预览';
        }
    }
}

function renderProgressStages(stages = []) {
    if (!progressStages) return;
    if (!Array.isArray(stages) || stages.length === 0) {
        progressStages.innerHTML = '';
        return;
    }
    progressStages.innerHTML = stages.map((stage) => {
        const label = stage?.label || stage?.key || '阶段';
        const state = stage?.state || 'pending';
        return `<div class="progress-stage state-${state}">${label}</div>`;
    }).join('');
}

function renderProgressQueues(queues = []) {
    if (!progressQueues) return;
    if (!Array.isArray(queues) || queues.length === 0) {
        progressQueues.innerHTML = '';
        return;
    }
    progressQueues.innerHTML = queues.map((item) => {
        const label = item?.label || item?.key || '队列';
        const total = Number(item?.total || 0);
        const done = Number(item?.done || 0);
        const active = item?.active || '';
        const state = item?.state || 'pending';
        return `
            <div class="progress-queue state-${state}">
                <div class="progress-queue-head">
                    <span class="progress-queue-title">${label}</span>
                    <span class="progress-queue-count">${done}/${total}</span>
                </div>
                <div class="progress-queue-active">${active || (state === 'done' ? '已完成' : '等待中')}</div>
            </div>
        `;
    }).join('');
}

function renderSceneIndexChips(indices = [], label = '') {
    if (!Array.isArray(indices) || indices.length === 0) return '';
    const chips = indices
        .map((idx) => Number(idx))
        .filter((idx) => Number.isInteger(idx) && idx >= 0)
        .map((idx) => `<button type="button" class="partial-scene-chip" data-scene-index="${idx}" title="定位到分镜 ${idx + 1}">#${idx + 1}</button>`)
        .join('');
    if (!chips) return '';
    return `<div class="partial-render-chip-row"><span class="partial-render-chip-label">${label}</span>${chips}</div>`;
}

function renderPartialRenderSummary(summary = null) {
    if (!partialRenderSummary) return;
    if (!summary || !summary.partial_render_enabled) {
        partialRenderSummary.style.display = 'none';
        partialRenderSummary.innerHTML = '';
        return;
    }
    const hit = Number(summary.forced_hit_count || 0);
    const requested = Array.isArray(summary.forced_scene_indices) ? summary.forced_scene_indices.length : 0;
    const rendered = Number(summary.rendered_count || 0);
    const reused = Number(summary.cache_reused_count || 0);
    const saved = Number(summary.estimated_saved_renders || 0);
    const modeRaw = String(summary.partial_render_mode || '').trim();
    const fallbackRaw = String(summary.partial_render_fallback_reason || '').trim();
    const modeLabelMap = {
        auto: '自动',
        force_partial: '强制局部',
        force_full: '强制全量',
    };
    const fallbackLabelMap = {
        forced_full_mode: '按策略强制全量',
        force_partial_no_changed_scenes: '强制局部但未检测到变更分镜',
        force_partial_no_selected_scenes: '强制局部但未选择分镜',
        auto_no_selected_scenes: '自动模式下没有可局部重渲分镜',
    };
    const modeLabel = modeRaw ? (modeLabelMap[modeRaw] || modeRaw) : '';
    const fallbackLabel = fallbackRaw ? (fallbackLabelMap[fallbackRaw] || fallbackRaw) : '';
    const missed = Array.isArray(summary.forced_missed_indices) ? summary.forced_missed_indices : [];
    const matched = Array.isArray(summary.forced_matched_indices) ? summary.forced_matched_indices : [];
    const applyBtn = missed.length > 0
        ? `<button type="button" class="partial-apply-missed-btn" data-missed-indices="${missed.join(',')}">一键补选未命中</button>`
        : '';
    const switchFullBtn = `<button type="button" class="partial-switch-full-btn">改为全量重渲</button>`;
    partialRenderSummary.style.display = '';
    partialRenderSummary.innerHTML = `
        <div>局部重渲摘要：命中 ${hit}/${requested}，新渲染 ${rendered}，复用缓存 ${reused}${saved > 0 ? `，预计节省 ${saved}` : ''}${modeLabel ? `，策略 ${modeLabel}` : ''}${fallbackLabel ? `，回退 ${fallbackLabel}` : ''}</div>
        ${renderSceneIndexChips(summary.forced_scene_indices || [], '请求')}
        ${renderSceneIndexChips(matched, '命中')}
        ${renderSceneIndexChips(missed, '未命中')}
        ${applyBtn}
        ${switchFullBtn}
    `;
}

function renderProgressLogs(logs = []) {
    if (!progressLogs) return;
    if (!Array.isArray(logs) || logs.length === 0) {
        progressLogs.innerHTML = '';
        return;
    }
    const labelMap = {
        prepare: '准备',
        tts: '配音',
        subtitles: '字幕',
        compose: '合成',
        quality: '质检',
        done: '完成',
    };
    const rows = logs.slice(-10).reverse().map((item) => {
        const stage = labelMap[item?.stage] || item?.stage || '阶段';
        const message = item?.message || '';
        return `
            <div class="progress-log">
                <span class="progress-log-stage">${stage}</span>
                <span class="progress-log-message">${message}</span>
            </div>
        `;
    }).join('');
    progressLogs.innerHTML = rows;
}

function showLocalProgressBoard({ message = '', progress = 0, stages = [], queues = [], logs = [], partial_render_summary = null } = {}) {
    if (progressSection) progressSection.style.display = '';
    if (progressBar) progressBar.style.width = `${Math.max(0, Math.min(100, Number(progress || 0)))}%`;
    if (progressMessage) progressMessage.textContent = message || '';
    renderProgressStages(stages);
    renderProgressQueues(queues);
    renderPartialRenderSummary(partial_render_summary);
    renderProgressLogs(logs);
}

function renderProgressHistory() {
    if (!progressHistory) return;
    const sourceItems = Array.isArray(progressHistoryItems) ? progressHistoryItems : [];
    const filteredItems = sourceItems.filter((item) => {
        const title = String(item?.title || '');
        const state = String(item?.state || 'done');
        const searchBlob = [
            item?.title || '',
            item?.message || '',
            ...(Array.isArray(item?.queues) ? item.queues.map((queue) => `${queue?.label || ''} ${queue?.active || ''}`) : []),
            ...(Array.isArray(item?.logs) ? item.logs.map((log) => `${log?.stage || ''} ${log?.message || ''}`) : []),
        ].join(' ').toLowerCase();
        switch (progressHistoryFilterValue) {
            case 'error':
                if (state !== 'error') return false;
                break;
            case 'full':
                if (!title.includes('整片生成')) return false;
                break;
            case 'i2v':
                if (!title.toLowerCase().includes('i2v')) return false;
                break;
            case 'all':
            default:
                break;
        }
        if (progressHistorySearchValue && !searchBlob.includes(progressHistorySearchValue)) {
            return false;
        }
        return true;
    });
    if (progressHistoryFilter) {
        progressHistoryFilter.value = progressHistoryFilterValue;
    }
    if (progressHistorySearch) {
        progressHistorySearch.value = progressHistorySearchValue;
    }
    if (filteredItems.length === 0) {
        progressHistory.innerHTML = '<div class="progress-history-empty">没有匹配的任务历史</div>';
        return;
    }
    progressHistory.innerHTML = filteredItems.map((item, idx) => {
        const title = item?.title || '任务';
        const message = item?.message || '';
        const time = item?.time || '';
        const state = item?.state || 'done';
        const partialSummary = item?.partial_render_summary || null;
        const missed = Array.isArray(partialSummary?.forced_missed_indices) ? partialSummary.forced_missed_indices : [];
        const historyApplyBtn = missed.length > 0
            ? `<button type="button" class="partial-apply-missed-btn" data-missed-indices="${missed.join(',')}">一键补选未命中</button>`
            : '';
        const partialSummaryLine = partialSummary
            ? `
                <div class="progress-message" style="margin-top:4px;">
                    局部重渲：命中 ${Number(partialSummary?.forced_hit_count || 0)}，新渲染 ${Number(partialSummary?.rendered_count || 0)}，复用缓存 ${Number(partialSummary?.cache_reused_count || 0)}
                </div>
                ${renderSceneIndexChips(partialSummary?.forced_scene_indices || [], '请求')}
                ${renderSceneIndexChips(partialSummary?.forced_matched_indices || [], '命中')}
                ${renderSceneIndexChips(missed, '未命中')}
                ${historyApplyBtn}
            `
            : '';
        const stages = (item?.stages || []).map((stage) => {
            const label = stage?.label || stage?.key || '阶段';
            const st = stage?.state || 'pending';
            return `<div class="progress-stage state-${st}">${label}</div>`;
        }).join('');
        const queues = (item?.queues || []).map((queue) => `
            <div class="progress-queue state-${queue?.state || 'pending'}">
                <div class="progress-queue-head">
                    <span class="progress-queue-title">${queue?.label || queue?.key || '队列'}</span>
                    <span class="progress-queue-count">${Number(queue?.done || 0)}/${Number(queue?.total || 0)}</span>
                </div>
                <div class="progress-queue-active">${queue?.active || ((queue?.state || 'pending') === 'done' ? '已完成' : '等待中')}</div>
            </div>
        `).join('');
        const logs = (item?.logs || []).slice(-6).reverse().map((log) => `
            <div class="progress-log">
                <span class="progress-log-stage">${log?.stage || '阶段'}</span>
                <span class="progress-log-message">${log?.message || ''}</span>
            </div>
        `).join('');
        return `
            <details class="progress-history-card state-${state}" ${idx === 0 ? 'open' : ''}>
                <summary>
                    <span class="progress-history-main">${title}</span>
                    <span class="progress-history-meta">${time}</span>
                </summary>
                <div class="progress-history-body">
                    <p class="progress-message" style="margin-top:10px;">${message}</p>
                    ${partialSummaryLine || ''}
                    <div class="progress-stages">${stages}</div>
                    <div class="progress-queues">${queues}</div>
                    <div class="progress-logs">${logs}</div>
                </div>
            </details>
        `;
    }).join('');
}

function snapshotProgressHistory(title, payload = {}, state = 'done') {
    const stamp = new Date().toLocaleTimeString('zh-CN', { hour12: false });
    progressHistoryItems.unshift({
        title,
        time: stamp,
        state,
        message: payload?.message || '',
        partial_render_summary: payload?.partial_render_summary || null,
        stages: Array.isArray(payload?.stages) ? payload.stages : [],
        queues: Array.isArray(payload?.queues) ? payload.queues : [],
        logs: Array.isArray(payload?.logs) ? payload.logs : [],
    });
    if (progressHistoryItems.length > 6) {
        progressHistoryItems = progressHistoryItems.slice(0, 6);
    }
    renderProgressHistory();
    persistProgressHistory().catch(() => {});
}

function clearProgressHistory() {
    progressHistoryItems = [];
    renderProgressHistory();
    persistProgressHistory().catch(() => {});
    showToast('任务历史已清空', 'success');
}

function exportProgressSummary() {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, '0');
    const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
    const lines = [];
    lines.push(`# 任务执行摘要`);
    lines.push('');
    lines.push(`- 项目ID：${currentProjectId || 'unknown'}`);
    lines.push(`- 导出时间：${now.toLocaleString('zh-CN', { hour12: false })}`);
    lines.push(`- 历史条数：${progressHistoryItems.length}`);
    lines.push('');

    if (progressMessage?.textContent) {
        lines.push(`## 当前任务`);
        lines.push('');
        lines.push(`- 当前消息：${progressMessage.textContent}`);
        lines.push(`- 当前进度：${progressBar?.style?.width || '0%'}`);
        lines.push('');
    }

    progressHistoryItems.forEach((item, idx) => {
        lines.push(`## ${idx + 1}. ${item.title}`);
        lines.push('');
        lines.push(`- 时间：${item.time || ''}`);
        lines.push(`- 状态：${item.state || ''}`);
        lines.push(`- 摘要：${item.message || ''}`);
        if (item.partial_render_summary) {
            const missed = Array.isArray(item.partial_render_summary.forced_missed_indices) ? item.partial_render_summary.forced_missed_indices : [];
            lines.push(
                `- 局部重渲：命中 ${Number(item.partial_render_summary.forced_hit_count || 0)}，新渲染 ${Number(item.partial_render_summary.rendered_count || 0)}，复用缓存 ${Number(item.partial_render_summary.cache_reused_count || 0)}${missed.length > 0 ? `，未命中 ${missed.join(', ')}` : ''}`
            );
        }
        lines.push('');
        lines.push(`### 阶段`);
        lines.push('');
        (item.stages || []).forEach((stage) => {
            lines.push(`- ${stage.label || stage.key}: ${stage.state || 'pending'}`);
        });
        lines.push('');
        lines.push(`### 队列`);
        lines.push('');
        (item.queues || []).forEach((queue) => {
            lines.push(`- ${queue.label || queue.key}: ${Number(queue.done || 0)}/${Number(queue.total || 0)}${queue.active ? `，当前 ${queue.active}` : ''}，状态 ${queue.state || 'pending'}`);
        });
        lines.push('');
        lines.push(`### 日志`);
        lines.push('');
        (item.logs || []).forEach((log) => {
            lines.push(`- [${log.stage || 'stage'}] ${log.message || ''}`);
        });
        lines.push('');
    });

    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `progress_summary_${stamp}.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast('执行摘要已导出', 'success');
}

function exportProgressJson() {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, '0');
    const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
    const payload = {
        project_id: currentProjectId || 'unknown',
        exported_at: now.toISOString(),
        current_task: {
            message: progressMessage?.textContent || '',
            progress: progressBar?.style?.width || '0%',
        },
        execution_history: progressHistoryItems,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `progress_summary_${stamp}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast('JSON 摘要已导出', 'success');
}

async function exportVersionCompare() {
    if (!currentProjectId) return;
    if (!versionCompareCache) {
        await refreshVersionCompareSummary();
    }
    if (!versionCompareCache) {
        showToast('暂无可导出的版本对比数据', 'info');
        return;
    }
    const now = new Date();
    const pad = (n) => String(n).padStart(2, '0');
    const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
    const delta = versionCompareCache.delta || {};
    const cur = versionCompareCache.current || {};
    const prev = versionCompareCache.previous || {};
    const mCur = cur.metrics || {};
    const mPrev = prev.metrics || {};
    const fmtPct = (v) => `${(Number(v || 0) * 100).toFixed(2)}%`;
    const fmtDeltaPct = (v) => `${Number(v || 0) >= 0 ? '+' : ''}${(Number(v || 0) * 100).toFixed(2)}%`;
    const lines = [
        '# 版本对比报告',
        '',
        `- 项目ID：${currentProjectId}`,
        `- 导出时间：${now.toLocaleString('zh-CN', { hour12: false })}`,
        '',
        '## 总览',
        '',
        `- 质检分：${Number(cur.score || 0)}（${Number(delta.score || 0) >= 0 ? '+' : ''}${Number(delta.score || 0)}）`,
        `- 时长：${Number(mCur.duration_sec || 0).toFixed(2)}s（${Number(delta.duration_sec || 0) >= 0 ? '+' : ''}${Number(delta.duration_sec || 0).toFixed(2)}s）`,
        `- 通过状态：${cur.passed ? '通过' : '未通过'}（相对上一版${Number(delta.passed || 0) === 0 ? '持平' : (Number(delta.passed || 0) > 0 ? '提升' : '下降')}）`,
        '',
        '## 关键指标',
        '',
        `- 字幕覆盖：${fmtPct(mCur.subtitle_coverage_ratio)}（${fmtDeltaPct(delta.subtitle_coverage_ratio)}）`,
        `- 黑帧占比：${fmtPct(mCur.black_frame_ratio)}（${fmtDeltaPct(delta.black_frame_ratio)}）`,
        `- 静音占比：${fmtPct(mCur.silence_ratio)}（${fmtDeltaPct(delta.silence_ratio)}）`,
        '',
        '## 上一版基线',
        '',
        `- 质检分：${Number(prev.score || 0)}`,
        `- 时长：${Number(mPrev.duration_sec || 0).toFixed(2)}s`,
        `- 通过状态：${prev.passed ? '通过' : '未通过'}`,
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `version_compare_${stamp}.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast('版本对比报告已导出', 'success');
}

async function persistProgressHistory() {
    if (!currentProjectId) return;
    await fetch(`/api/projects/${currentProjectId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            execution_history: progressHistoryItems.slice(0, 6),
        }),
    });
}

async function applyDucking() {
    if (!currentProjectId) return;
    if (btnDuckingApply) {
        btnDuckingApply.disabled = true;
        btnDuckingApply.textContent = '应用中...';
    }
    try {
        const result = await apiPost(`/api/projects/${currentProjectId}/ducking/apply`, getDuckingPayload());
        if (result.error) {
            alert(result.error);
            return;
        }
        applyDuckingConfigToUI(result.ducking_config || {});
        alert('Ducking 配置已保存');
    } catch (e) {
        alert('Ducking 应用失败: ' + e.message);
    } finally {
        if (btnDuckingApply) {
            btnDuckingApply.disabled = false;
            btnDuckingApply.textContent = '应用';
        }
    }
}

async function applyProjectPreset() {
    if (!currentProjectId) return;
    const presetId = projectPresetSelect ? String(projectPresetSelect.value || '').trim() : '';
    if (!presetId) {
        showToast('请先选择一个预设', 'info');
        return;
    }
    try {
        const res = await apiPost(`/api/projects/${currentProjectId}/presets/apply`, { preset_id: presetId });
        if (res?.error) throw new Error(res.error);
        await loadProject(currentProjectId);
        showToast(`已应用预设：${res?.preset?.name || presetId}`, 'success');
    } catch (e) {
        showToast(e.message || '应用预设失败', 'error');
    }
}

async function applyDouyinPreset() {
    if (!currentProjectId) return;
    if (!scenes || scenes.length === 0) {
        alert('请先导入分镜后再应用抖音风预设');
        return;
    }

    const originLabel = btnApplyDouyinPreset ? btnApplyDouyinPreset.textContent : '';
    if (btnApplyDouyinPreset) {
        btnApplyDouyinPreset.disabled = true;
        btnApplyDouyinPreset.textContent = '应用中...';
    }
    try {
        const styleRes = await apiPost(`/api/projects/${currentProjectId}/style-pack/apply`, {
            pack_id: 'douyin_impact',
        });
        if (styleRes.error) {
            alert(styleRes.error);
            return;
        }

        const pacingRes = await apiPost(
            `/api/projects/${currentProjectId}/pacing/apply`,
            getPacingPayloadByMode('aggressive')
        );
        if (pacingRes && !pacingRes.error && Array.isArray(pacingRes.scenes)) {
            scenes = pacingRes.scenes.map(normalizeScene);
        }

        const duckRes = await apiPost(`/api/projects/${currentProjectId}/ducking/apply`, {
            ducking: {
                enabled: true,
                ducking_db: -16,
                threshold_db: -30,
                attack_ms: 80,
                release_ms: 220,
                ratio: 7,
            },
        });
        if (duckRes && !duckRes.error) {
            applyDuckingConfigToUI(duckRes.ducking_config || {});
        }

        if (pacingMode) pacingMode.value = 'aggressive';
        if (subtitleStyle) subtitleStyle.value = 'impact';
        if (subtitleFont) subtitleFont.value = 'deng';
        if (renderProfile) renderProfile.value = 'draft';
        if (bgmVolume) {
            bgmVolume.value = '12';
            if (bgmVolumeLabel) bgmVolumeLabel.textContent = '12%';
        }

        await loadProject(currentProjectId);
        showToast('抖音风预设已应用：快节奏 + 冲击字幕 + 人声优先', 'success');
    } catch (e) {
        alert('应用抖音风预设失败: ' + e.message);
    } finally {
        if (btnApplyDouyinPreset) {
            btnApplyDouyinPreset.disabled = false;
            btnApplyDouyinPreset.textContent = originLabel || '一键应用抖音风（节奏+字幕+音频）';
        }
    }
}

async function applyShortVideoFx(intensity = 'aggressive') {
    if (!currentProjectId) return;
    if (!scenes || scenes.length === 0) {
        alert('请先导入分镜后再应用转场与镜头运动');
        return;
    }

    const originLabel = btnApplyShortVideoFx ? btnApplyShortVideoFx.textContent : '';
    if (btnApplyShortVideoFx) {
        btnApplyShortVideoFx.disabled = true;
        btnApplyShortVideoFx.textContent = '应用中...';
    }
    try {
        const res = await apiPost(`/api/projects/${currentProjectId}/effects/short-video/apply`, {
            intensity,
        });
        if (res.error) {
            alert(res.error);
            return;
        }
        if (Array.isArray(res.scenes)) {
            scenes = res.scenes.map(normalizeScene);
        }
        renderScenes();
        updateTimeline();
        await loadProject(currentProjectId);
        showToast('已应用高冲击转场包与智能镜头运动', 'success');
    } catch (e) {
        alert('应用转场与镜头运动失败: ' + e.message);
    } finally {
        if (btnApplyShortVideoFx) {
            btnApplyShortVideoFx.disabled = false;
            btnApplyShortVideoFx.textContent = originLabel || '一键应用转场包 + 镜头运动';
        }
    }
}

function updateDuckingHint() {
    if (!duckingHint) return;
    const hasBgm = bgmInfo && bgmInfo.style.display !== 'none';
    duckingHint.textContent = hasBgm
        ? '提示：检测到 BGM，Ducking 将在旁白时自动压低背景音乐。'
        : '提示：仅在已上传 BGM 时 Ducking 才会生效。';
}

function updateSubtitleSafeOverlay() {
    if (!subtitleSafeOverlay) return;
    const enabled = !subtitleSafePreview || !!subtitleSafePreview.checked;
    subtitleSafeOverlay.style.display = enabled ? '' : 'none';
}

function getSceneSubtitlePreviewText() {
    const pickIndex = (activeSceneIndex >= 0 && scenes[activeSceneIndex]) ? activeSceneIndex : 0;
    const scene = scenes[pickIndex];
    if (!scene) return '字幕预览';
    if (scene.dialogues && scene.dialogues.length > 0) {
        const joined = scene.dialogues
            .map(d => (d && d.text ? String(d.text).trim() : ''))
            .filter(Boolean)
            .join(' ');
        if (joined) return joined;
    }
    const script = (scene.script || '').trim();
    return script || '字幕预览';
}

function normalizeScene(scene = {}) {
    return {
        image: '',
        script: '',
        duration: 5,
        ken_burns: 'zoom_in_center',
        transition: 'fade',
        transition_duration: 0.8,
        visual_mode: 'static',
        fallback_image: scene.image || '',
        i2v_status: 'idle',
        i2v_prompt: '',
        i2v_auto_route: true,
        i2v_provider_hint: 'local_mvp',
        i2v_scene_type: 'general',
        i2v_route_reason: '',
        i2v_motion_preset: 'slow_push',
        i2v_candidates: [],
        i2v_selected: '',
        i2v_compare_open: false,
        i2v_compare_left: '',
        i2v_compare_right: '',
        image_transform: normalizeEditorTransform(scene.image_transform || {}),
        ...scene,
    };
}

function getSceneSelectedCandidate(scene) {
    const candidates = scene.i2v_candidates || [];
    return candidates.find(item => item.id === scene.i2v_selected) || null;
}

function getSceneCandidateById(scene, candidateId) {
    if (!scene || !candidateId) return null;
    const candidates = scene.i2v_candidates || [];
    return candidates.find(item => item.id === candidateId) || null;
}

function getCandidateScore(candidate) {
    const score = Number(candidate?.score ?? candidate?.user_score ?? 0);
    if (!Number.isFinite(score)) return 0;
    return Math.max(0, Math.min(5, Math.round(score)));
}

function getCandidateScoreStars(score) {
    const clamped = Math.max(0, Math.min(5, Number(score) || 0));
    return '★'.repeat(clamped) + '☆'.repeat(5 - clamped);
}

function ensureComparePair(scene) {
    if (!scene) return;
    const candidates = scene.i2v_candidates || [];
    if (candidates.length === 0) {
        scene.i2v_compare_left = '';
        scene.i2v_compare_right = '';
        return;
    }
    if (candidates.length === 1) {
        const only = candidates[0].id || '';
        scene.i2v_compare_left = only;
        scene.i2v_compare_right = only;
        return;
    }
    const sortedIds = [...candidates]
        .sort((a, b) => getCandidateScore(b) - getCandidateScore(a))
        .map(item => item.id);
    const fallbackLeft = sortedIds[0] || candidates[0].id;
    const fallbackRight = sortedIds[1] || candidates[1].id || fallbackLeft;
    const exists = (id) => candidates.some(item => item.id === id);
    if (!scene.i2v_compare_left || !exists(scene.i2v_compare_left)) {
        scene.i2v_compare_left = fallbackLeft;
    }
    if (!scene.i2v_compare_right || !exists(scene.i2v_compare_right)) {
        scene.i2v_compare_right = fallbackRight;
    }
    if (scene.i2v_compare_left === scene.i2v_compare_right && candidates.length > 1) {
        const next = sortedIds.find(id => id && id !== scene.i2v_compare_left) || fallbackRight;
        scene.i2v_compare_right = next;
    }
}

function getVideoFileUrl(path) {
    return `/api/video-file?path=${encodeURIComponent(path)}`;
}

function getPreviewFontFamily(fontKey) {
    switch ((fontKey || 'yahei').toLowerCase()) {
        case 'deng':
            return '"DengXian", "Microsoft YaHei", sans-serif';
        case 'hei':
            return '"SimHei", "Microsoft YaHei", sans-serif';
        case 'song':
            return '"SimSun", serif';
        case 'yahei':
        default:
            return '"Microsoft YaHei", sans-serif';
    }
}

function updateSubtitlePreview() {
    if (!subtitlePreviewOverlay) return;

    const enableSubtitles = document.getElementById('enableSubtitles');
    if (enableSubtitles && !enableSubtitles.checked) {
        subtitlePreviewOverlay.style.display = 'none';
        return;
    }

    const text = getSceneSubtitlePreviewText();
    const subFontSizeEl = document.getElementById('subFontSize');
    const subMarginSideEl = document.getElementById('subMarginSide');
    const subMarginBottomEl = document.getElementById('subMarginBottom');
    const fontSize = subFontSizeEl ? parseInt(subFontSizeEl.value || '56', 10) : 56;
    const side = subMarginSideEl ? parseInt(subMarginSideEl.value || '40', 10) : 40;
    const bottom = subMarginBottomEl ? parseInt(subMarginBottomEl.value || '180', 10) : 180;
    const previewWidth = previewArea ? previewArea.clientWidth : 0;
    const previewScale = previewWidth > 0 ? (previewWidth / 1080) : 0.26;
    const scaledSide = Math.max(0, Math.round(side * previewScale));
    const subtitleWidth = previewWidth > 0 ? Math.max(40, previewWidth - scaledSide * 2) : null;

    subtitlePreviewOverlay.textContent = text;
    subtitlePreviewOverlay.style.display = 'block';
    subtitlePreviewOverlay.style.left = `${scaledSide}px`;
    subtitlePreviewOverlay.style.right = `${scaledSide}px`;
    subtitlePreviewOverlay.style.transform = 'none';
    subtitlePreviewOverlay.style.width = subtitleWidth ? `${subtitleWidth}px` : `calc(100% - ${side * 2}px)`;
    subtitlePreviewOverlay.style.maxWidth = subtitlePreviewOverlay.style.width;
    subtitlePreviewOverlay.style.bottom = `${Math.max(12, Math.round(bottom * previewScale))}px`;
    subtitlePreviewOverlay.style.fontSize = `${Math.max(12, Math.round(fontSize * previewScale))}px`;
    subtitlePreviewOverlay.style.fontFamily = getPreviewFontFamily(subtitleFont ? subtitleFont.value : 'yahei');
    subtitlePreviewOverlay.classList.remove('style-lively', 'style-simple');
    if (subtitleStyle) {
        if (subtitleStyle.value === 'lively') subtitlePreviewOverlay.classList.add('style-lively');
        if (subtitleStyle.value === 'simple') subtitlePreviewOverlay.classList.add('style-simple');
    }
}

function updateTitlePreview() {
    if (!titlePreviewOverlay) return;
    const text = videoTitle ? videoTitle.value.trim() : '';
    const xPct = videoTitleX ? parseInt(videoTitleX.value || '50') : 50;
    const yPct = videoTitleY ? parseInt(videoTitleY.value || '8') : 8;
    const fontSize = videoTitleFontSize ? parseInt(videoTitleFontSize.value || '44') : 44;
    const widthPct = videoTitleWidth ? parseInt(videoTitleWidth.value || '92') : 92;
    const padding = videoTitlePadding ? parseInt(videoTitlePadding.value || '14') : 14;

    if (videoTitleXLabel) videoTitleXLabel.value = xPct;
    if (videoTitleYLabel) videoTitleYLabel.value = yPct;
    if (videoTitleFontSizeLabel) videoTitleFontSizeLabel.value = fontSize;
    if (videoTitleWidthLabel) videoTitleWidthLabel.value = widthPct;
    if (videoTitlePaddingLabel) videoTitlePaddingLabel.value = padding;

    if (!text) {
        titlePreviewOverlay.style.display = 'none';
        return;
    }

    titlePreviewOverlay.textContent = text;
    titlePreviewOverlay.style.display = 'block';
    titlePreviewOverlay.style.left = `${xPct}%`;
    titlePreviewOverlay.style.top = `${yPct}%`;
    titlePreviewOverlay.style.transform = 'translateX(-50%)';
    titlePreviewOverlay.style.width = `${widthPct}%`;
    titlePreviewOverlay.style.maxWidth = `${widthPct}%`;
    const previewWidth = previewArea ? previewArea.clientWidth : 0;
    const previewScale = previewWidth > 0 ? (previewWidth / 1080) : 0.26;
    titlePreviewOverlay.style.fontSize = `${Math.max(10, Math.round(fontSize * previewScale))}px`;
    titlePreviewOverlay.style.fontFamily = getPreviewFontFamily(videoTitleFont ? videoTitleFont.value : 'yahei');
    titlePreviewOverlay.style.padding = `${Math.max(2, Math.round(padding * previewScale * 0.9))}px ${Math.max(4, Math.round(padding * previewScale * 1.3))}px`;
}

function bindNumericTitleInput(inputEl, sliderEl, min, max) {
    if (!inputEl || !sliderEl) return;
    inputEl.addEventListener('input', () => {
        const value = Number.parseInt(inputEl.value || `${sliderEl.value}`, 10);
        if (Number.isNaN(value)) return;
        const clamped = Math.max(min, Math.min(max, value));
        sliderEl.value = String(clamped);
        inputEl.value = String(clamped);
        updateTitlePreview();
    });
    inputEl.addEventListener('change', () => {
        saveProject().catch(() => {});
    });
}

function beginTitleDrag(e) {
    if (!titlePreviewOverlay || titlePreviewOverlay.style.display === 'none') return;
    titleDragState = { active: true };
    e.preventDefault();
}

function onTitleDrag(e) {
    if (!titleDragState || !titleDragState.active || !previewArea || !videoTitleX || !videoTitleY) return;
    const rect = previewArea.getBoundingClientRect();
    if (!rect.width || !rect.height) return;

    const x = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
    const y = Math.max(0, Math.min(rect.height, e.clientY - rect.top));
    const xPct = Math.round((x / rect.width) * 100);
    const yPct = Math.round((y / rect.height) * 100);

    videoTitleX.value = String(xPct);
    videoTitleY.value = String(yPct);
    updateTitlePreview();
}

function endTitleDrag() {
    if (!titleDragState || !titleDragState.active) return;
    titleDragState = null;
    saveProject().catch(() => {});
}

function resetQualityReport() {
    if (!qualityReport) return;
    qualityReport.innerHTML = '<p class=\"text-muted\">生成后自动输出质检结果</p>';
}

function renderQualityReport(data) {
    if (!qualityReport) return;
    const metrics = data.metrics || {};
    const checks = data.checks || {};
    const ok = data.passed ? '通过' : '未通过';
    qualityReport.innerHTML = `
        <div class=\"pacing-total\">质检结论：${ok}</div>
        <div class=\"quality-row\"><span>时长</span><span>${Number(metrics.duration_sec || 0).toFixed(2)}s</span></div>
        <div class=\"quality-row\"><span>黑帧占比</span><span>${(Number(metrics.black_frame_ratio || 0) * 100).toFixed(2)}%</span></div>
        <div class=\"quality-row\"><span>静音占比</span><span>${(Number(metrics.silence_ratio || 0) * 100).toFixed(2)}%</span></div>
        <div class=\"quality-row\"><span>字幕覆盖率</span><span>${(Number(metrics.subtitle_coverage_ratio || 0) * 100).toFixed(2)}%</span></div>
        <div class=\"quality-row\"><span>时长检查</span><span>${checks.duration_ok ? 'OK' : 'FAIL'}</span></div>
        <div class=\"quality-row\"><span>黑帧检查</span><span>${checks.black_frame_ok ? 'OK' : 'FAIL'}</span></div>
        <div class=\"quality-row\"><span>静音检查</span><span>${checks.silence_ok ? 'OK' : 'FAIL'}</span></div>
        <div class=\"quality-row\"><span>字幕覆盖检查</span><span>${checks.subtitle_coverage_ok ? 'OK' : 'FAIL'}</span></div>
    `;
}

function renderPreflightPanel(preflight) {
    if (!preflightPanel || !preflightIssueList || !preflightFixActions) return;
    const errs = Array.isArray(preflight?.errors) ? preflight.errors : [];
    const warns = Array.isArray(preflight?.warnings) ? preflight.warnings : [];
    const fixActions = Array.isArray(preflight?.fix_actions) ? preflight.fix_actions : [];
    if (preflightSummary) {
        preflightSummary.textContent = `错误 ${errs.length}，警告 ${warns.length}`;
    }
    preflightIssueList.innerHTML = '';
    [...errs.map((x) => ({ ...x, _level: 'error' })), ...warns.map((x) => ({ ...x, _level: 'warning' }))].forEach((item) => {
        const el = document.createElement('div');
        el.className = `preflight-issue-item ${item._level}`;
        const sceneText = Number.isInteger(item.scene_index) ? `分镜 #${item.scene_index + 1} · ` : '';
        const codeText = item.code ? `[${item.code}] ` : '';
        el.textContent = `${sceneText}${codeText}${item.message || ''}`;
        preflightIssueList.appendChild(el);
    });
    preflightFixActions.innerHTML = '';
    fixActions.forEach((fix) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'btn btn-ghost btn-xs';
        btn.textContent = fix.label || fix.action;
        btn.addEventListener('click', () => applyPreflightFix(fix.action));
        preflightFixActions.appendChild(btn);
    });
    preflightPanel.style.display = '';
}

async function applyPreflightFix(action) {
    if (!currentProjectId || !action) return;
    const result = await apiPost(`/api/projects/${currentProjectId}/preflight/fix`, { action });
    if (result?.error) {
        showToast(result.error, 'error');
        return;
    }
    if (Array.isArray(result?.preflight?.errors) && result.preflight.errors.length > 0) {
        renderPreflightPanel(result.preflight);
    } else if (preflightPanel) {
        preflightPanel.style.display = 'none';
    }
    await loadProject(currentProjectId);
}

async function fetchQualityReport() {
    if (!currentProjectId) return;
    try {
        const data = await api(`/api/projects/${currentProjectId}/quality-report`);
        if (data && !data.error) {
            renderQualityReport(data);
        }
    } catch (e) {
        // Keep silent; report may not exist yet.
    }
}

function renderVersionCompareSummary(currentReport, previousReport) {
    if (!versionCompareSummary) return;
    if (!currentReport || !previousReport) {
        versionCompareSummary.style.display = 'none';
        versionCompareSummary.innerHTML = '';
        versionCompareCache = null;
        if (btnExportVersionCompare) btnExportVersionCompare.style.display = 'none';
        return;
    }
    const curScore = extractQualityScore(currentReport);
    const prevScore = extractQualityScore(previousReport);
    const curDur = Number(currentReport?.metrics?.duration_sec ?? 0);
    const prevDur = Number(previousReport?.metrics?.duration_sec ?? 0);
    const curBlack = Number(currentReport?.metrics?.black_frame_ratio ?? 0);
    const prevBlack = Number(previousReport?.metrics?.black_frame_ratio ?? 0);
    const curSilence = Number(currentReport?.metrics?.silence_ratio ?? 0);
    const prevSilence = Number(previousReport?.metrics?.silence_ratio ?? 0);
    const curSub = Number(currentReport?.metrics?.subtitle_coverage_ratio ?? 0);
    const prevSub = Number(previousReport?.metrics?.subtitle_coverage_ratio ?? 0);
    const curPassed = !!currentReport?.passed;
    const prevPassed = !!previousReport?.passed;
    const scoreDelta = curScore - prevScore;
    const durDelta = curDur - prevDur;
    const scoreCls = scoreDelta >= 0 ? 'up' : 'down';
    const durCls = durDelta <= 0 ? 'up' : 'down';
    const scoreText = `${scoreDelta >= 0 ? '+' : ''}${scoreDelta.toFixed(0)}`;
    const durText = `${durDelta >= 0 ? '+' : ''}${durDelta.toFixed(2)}s`;
    const blackDelta = curBlack - prevBlack;
    const silenceDelta = curSilence - prevSilence;
    const subDelta = curSub - prevSub;
    const passDeltaText = curPassed === prevPassed ? '持平' : (curPassed ? '提升' : '下降');
    const blackCls = blackDelta <= 0 ? 'up' : 'down';
    const silenceCls = silenceDelta <= 0 ? 'up' : 'down';
    const subCls = subDelta >= 0 ? 'up' : 'down';
    const passCls = curPassed ? 'up' : 'down';
    const fmtPct = (v) => `${(Number(v || 0) * 100).toFixed(2)}%`;
    const riskHints = [];
    if (blackDelta > 0.02) riskHints.push(`黑帧风险上升 +${(blackDelta * 100).toFixed(2)}%`);
    if (silenceDelta > 0.03) riskHints.push(`静音风险上升 +${(silenceDelta * 100).toFixed(2)}%`);
    if (subDelta < -0.03) riskHints.push(`字幕覆盖下降 ${(subDelta * 100).toFixed(2)}%`);
    const riskHintHtml = riskHints.length
        ? `<div class="down" style="margin-top:6px;">差异标注：${riskHints.join('；')}</div>`
        : `<div class="up" style="margin-top:6px;">差异标注：未发现高风险片段</div>`;
    versionCompareCache = {
        generated_at: new Date().toISOString(),
        current: currentReport,
        previous: previousReport,
        delta: {
            score: scoreDelta,
            duration_sec: durDelta,
            black_frame_ratio: blackDelta,
            silence_ratio: silenceDelta,
            subtitle_coverage_ratio: subDelta,
            passed: (curPassed ? 1 : 0) - (prevPassed ? 1 : 0),
        },
    };
    versionCompareSummary.style.display = '';
    if (btnExportVersionCompare) btnExportVersionCompare.style.display = '';
    versionCompareSummary.innerHTML = `
        <div>版本对比：质检分 <span class="${scoreCls}">${curScore.toFixed(0)}（${scoreText}）</span>，时长 <span class="${durCls}">${curDur.toFixed(2)}s（${durText}）</span></div>
        <div class="version-compare-grid">
            <div class="version-compare-item"><span>通过状态</span><span class="${passCls}">${curPassed ? '通过' : '未通过'}（${passDeltaText}）</span></div>
            <div class="version-compare-item"><span>字幕覆盖</span><span class="${subCls}">${fmtPct(curSub)}（${subDelta >= 0 ? '+' : ''}${(subDelta * 100).toFixed(2)}%）</span></div>
            <div class="version-compare-item"><span>黑帧占比</span><span class="${blackCls}">${fmtPct(curBlack)}（${blackDelta >= 0 ? '+' : ''}${(blackDelta * 100).toFixed(2)}%）</span></div>
            <div class="version-compare-item"><span>静音占比</span><span class="${silenceCls}">${fmtPct(curSilence)}（${silenceDelta >= 0 ? '+' : ''}${(silenceDelta * 100).toFixed(2)}%）</span></div>
        </div>
        ${riskHintHtml}
    `;
}

function extractQualityScore(report) {
    if (!report || typeof report !== 'object') return 0;
    const direct = Number(report?.score?.score ?? report?.quality_score?.score ?? report?.score ?? 0);
    if (Number.isFinite(direct) && direct > 0) return Math.max(0, Math.min(100, direct));
    const checks = report?.checks || {};
    let score = 100;
    if (checks.duration_ok === false) score -= 10;
    if (checks.black_frame_ok === false) score -= 8;
    if (checks.silence_ok === false) score -= 8;
    if (checks.subtitle_coverage_ok === false) score -= 6;
    return Math.max(0, Math.min(100, score));
}

async function refreshVersionCompareSummary() {
    if (!currentProjectId || !versionCompareSummary) return;
    try {
        const res = await fetch(`/api/projects/${currentProjectId}/quality-compare?t=${Date.now()}`);
        if (!res.ok) {
            renderVersionCompareSummary(null, null);
            return;
        }
        const data = await res.json();
        if (!data || data.error || !data.current || !data.previous) {
            renderVersionCompareSummary(null, null);
            return;
        }
        const currentReport = {
            passed: !!data.current.passed,
            score: { score: Number(data.current.score || 0) },
            metrics: data.current.metrics || {},
        };
        const previousReport = {
            passed: !!data.previous.passed,
            score: { score: Number(data.previous.score || 0) },
            metrics: data.previous.metrics || {},
        };
        renderVersionCompareSummary(currentReport, previousReport);
    } catch (e) {
        renderVersionCompareSummary(null, null);
    }
}

// ============ TTS Preview ============
function getSceneNarrationText(scene) {
    if (!scene || typeof scene !== 'object') return '';
    if (Array.isArray(scene.dialogues) && scene.dialogues.length > 0) {
        return scene.dialogues
            .map((d) => (d && typeof d.text === 'string' ? d.text.trim() : ''))
            .filter(Boolean)
            .join(' ');
    }
    return typeof scene.script === 'string' ? scene.script.trim() : '';
}

function pickLeadingSentences(text, maxCount) {
    if (!text || !text.trim()) return [];
    const chunks = text
        .replace(/\r/g, '\n')
        .split(/\n+/)
        .map((line) => line.trim())
        .filter(Boolean)
        .flatMap((line) => line.match(/[^。！？!?；;，,]+[。！？!?；;，,]?/g) || []);
    const cleaned = chunks
        .map((chunk) => chunk.trim())
        .filter(Boolean);
    return cleaned.slice(0, Math.max(1, maxCount || 3));
}

function buildLeadPreviewText(maxCount = 3) {
    const targetCount = Number.isFinite(maxCount) ? Math.min(Math.max(maxCount, 1), 8) : 3;
    const leadingSentences = [];
    for (let i = 0; i < scenes.length && leadingSentences.length < targetCount; i++) {
        const text = getSceneNarrationText(scenes[i]);
        if (!text) continue;
        const picked = pickLeadingSentences(text, targetCount - leadingSentences.length);
        leadingSentences.push(...picked);
    }
    if (leadingSentences.length === 0) return '';
    return leadingSentences.join(' ');
}

async function previewLeadTts() {
    const sentenceLimit = ttsPreviewSentenceCount ? parseInt(ttsPreviewSentenceCount.value || '3', 10) : 3;
    const targetCount = Number.isFinite(sentenceLimit) ? Math.min(Math.max(sentenceLimit, 1), 8) : 3;
    const previewText = buildLeadPreviewText(targetCount);
    if (!previewText) {
        alert('当前没有可试听的文案，请先填写分镜脚本');
        return;
    }
    if (btnPreviewLeadTts) {
        btnPreviewLeadTts.disabled = true;
        btnPreviewLeadTts.textContent = '合成中...';
    }

    try {
        const payload = {
            text: previewText,
            voice: $('#ttsVoice').value,
            rate: $('#ttsRate').value,
            volume: $('#ttsVolume').value,
            pitch: $('#ttsPitch').value,
        };
        const result = await apiPost('/api/tts-preview', payload);
        if (result?.error) {
            alert(result.error);
            return;
        }
        const audio = new Audio(result.audio_url);
        await audio.play();
    } catch (e) {
        alert('试听失败: ' + e.message);
    } finally {
        if (btnPreviewLeadTts) {
            btnPreviewLeadTts.disabled = false;
            btnPreviewLeadTts.textContent = '预听前几句';
        }
    }
}

async function previewLeadTtsAB() {
    const sentenceLimit = ttsPreviewSentenceCount ? parseInt(ttsPreviewSentenceCount.value || '3', 10) : 3;
    const targetCount = Number.isFinite(sentenceLimit) ? Math.min(Math.max(sentenceLimit, 1), 8) : 3;
    const previewText = buildLeadPreviewText(targetCount);
    if (!previewText) {
        alert('当前没有可试听的文案，请先填写分镜脚本');
        return;
    }
    const voiceA = $('#ttsVoice') ? $('#ttsVoice').value : '';
    const voiceB = ttsPreviewVoiceB ? String(ttsPreviewVoiceB.value || '').trim() : '';
    if (!voiceB) {
        showToast('请先选择音色 B', 'info');
        return;
    }
    if (String(voiceA || '').trim() === voiceB) {
        showToast('音色 A 和 B 不能相同', 'info');
        return;
    }

    if (btnPreviewLeadTtsAB) {
        btnPreviewLeadTtsAB.disabled = true;
        btnPreviewLeadTtsAB.textContent = 'A/B 合成中...';
    }
    try {
        const payload = {
            text: previewText,
            voice_a: voiceA,
            voice_b: voiceB,
            rate: $('#ttsRate').value,
            volume: $('#ttsVolume').value,
            pitch: $('#ttsPitch').value,
        };
        const result = await apiPost('/api/tts-preview-ab', payload);
        if (result?.error) {
            alert(result.error);
            return;
        }
        const audioA = new Audio(result.audio_url_a);
        const audioB = new Audio(result.audio_url_b);
        showToast('正在播放 A 音色', 'info');
        await audioA.play();
        await new Promise((resolve) => {
            audioA.onended = () => resolve();
            setTimeout(() => resolve(), 12000);
        });
        showToast('正在播放 B 音色', 'info');
        await audioB.play();
    } catch (e) {
        alert('A/B 试听失败: ' + e.message);
    } finally {
        if (btnPreviewLeadTtsAB) {
            btnPreviewLeadTtsAB.disabled = false;
            btnPreviewLeadTtsAB.textContent = '前几句 A/B';
        }
    }
}

async function previewMixSample() {
    if (!currentProjectId) return;
    if (!scenes || scenes.length === 0) {
        alert('请先添加至少一个分镜');
        return;
    }
    if (btnPreviewMixSample) {
        btnPreviewMixSample.disabled = true;
        btnPreviewMixSample.textContent = '试听中...';
    }
    try {
        const payload = {
            duration_sec: 5,
            scenes: scenes,
            voice: $('#ttsVoice').value,
            rate: $('#ttsRate').value,
            volume: $('#ttsVolume').value,
            pitch: $('#ttsPitch').value,
            bgm_volume: parseInt(bgmVolume.value || '15', 10) / 100,
            ducking: getDuckingPayload().ducking,
        };
        const result = await apiPost(`/api/projects/${currentProjectId}/mix-preview`, payload);
        if (result?.error) {
            alert(result.error);
            return;
        }
        const audio = new Audio(result.audio_url);
        await audio.play();
    } catch (e) {
        alert('混音试听失败: ' + e.message);
    } finally {
        if (btnPreviewMixSample) {
            btnPreviewMixSample.disabled = false;
            btnPreviewMixSample.textContent = '试听 5 秒混音';
        }
    }
}

async function previewTts() {
    if (activeSceneIndex < 0 || activeSceneIndex >= scenes.length) {
        alert('请先选择一个分镜');
        return;
    }
    const scene = scenes[activeSceneIndex];
    if (!scene.script.trim()) {
        alert('当前分镜没有解说脚本');
        return;
    }

    btnPreviewTts.disabled = true;
    btnPreviewTts.textContent = '合成中...';

    try {
        const payload = {
            text: scene.script,
            voice: $('#ttsVoice').value,
            rate: $('#ttsRate').value,
            volume: $('#ttsVolume').value,
            pitch: $('#ttsPitch').value,
        };
        if (scene.dialogues && scene.dialogues.length > 0) {
            payload.dialogues = scene.dialogues;
        }
        const result = await apiPost('/api/tts-preview', payload);

        if (result.error) {
            alert(result.error);
            return;
        }

        // Play audio
        const audio = new Audio(result.audio_url);
        audio.play();

        // Update duration if TTS is longer
        const ttsDurSec = result.duration_ms / 1000;
        if (ttsDurSec > scene.duration) {
            scene.duration = Math.ceil(ttsDurSec * 10) / 10 + 0.5;
            renderScenes();
        }
    } catch (e) {
        alert('预听失败: ' + e.message);
    } finally {
        btnPreviewTts.disabled = false;
        btnPreviewTts.textContent = '预听当前分镜';
    }
}

// ============ Video Generation ============
function setABPreviewMode(enabled) {
    isABPreviewMode = !!enabled;
    if (videoPreview) videoPreview.style.display = isABPreviewMode ? 'none' : '';
    if (abPreviewWrap) abPreviewWrap.style.display = isABPreviewMode ? '' : 'none';
    if (btnToggleABPreview) btnToggleABPreview.textContent = isABPreviewMode ? '返回单预览' : '对比上一版';
}

function bindABPreviewSyncEvents() {
    if (abSyncBound || !videoPreviewCurrent || !videoPreviewPrevious) return;
    abSyncBound = true;
    const withLock = (fn) => {
        if (abSyncLock) return;
        abSyncLock = true;
        try {
            fn();
        } finally {
            setTimeout(() => { abSyncLock = false; }, 0);
        }
    };
    const syncTime = (from, to) => {
        const cur = Number(from.currentTime || 0);
        if (!Number.isFinite(cur)) return;
        if (Math.abs((to.currentTime || 0) - cur) > 0.12) {
            to.currentTime = cur;
        }
    };
    videoPreviewCurrent.addEventListener('play', () => withLock(() => { if (videoPreviewPrevious.paused) videoPreviewPrevious.play().catch(() => {}); }));
    videoPreviewPrevious.addEventListener('play', () => withLock(() => { if (videoPreviewCurrent.paused) videoPreviewCurrent.play().catch(() => {}); }));
    videoPreviewCurrent.addEventListener('pause', () => withLock(() => { if (!videoPreviewPrevious.paused) videoPreviewPrevious.pause(); }));
    videoPreviewPrevious.addEventListener('pause', () => withLock(() => { if (!videoPreviewCurrent.paused) videoPreviewCurrent.pause(); }));
    videoPreviewCurrent.addEventListener('seeking', () => withLock(() => syncTime(videoPreviewCurrent, videoPreviewPrevious)));
    videoPreviewPrevious.addEventListener('seeking', () => withLock(() => syncTime(videoPreviewPrevious, videoPreviewCurrent)));
    videoPreviewCurrent.addEventListener('timeupdate', () => {
        if (!isABPreviewMode) return;
        withLock(() => syncTime(videoPreviewCurrent, videoPreviewPrevious));
    });
    videoPreviewPrevious.addEventListener('timeupdate', () => {
        if (!isABPreviewMode) return;
        withLock(() => syncTime(videoPreviewPrevious, videoPreviewCurrent));
    });
}

async function refreshABPreviewAvailability() {
    if (!currentProjectId || !btnToggleABPreview) return false;
    try {
        const res = await fetch(`/api/projects/${currentProjectId}/download?variant=previous&t=${Date.now()}`, { method: 'HEAD' });
        const hasPrevious = res.ok;
        btnToggleABPreview.style.display = hasPrevious ? '' : 'none';
        if (btnDownloadPrevious) btnDownloadPrevious.style.display = hasPrevious ? '' : 'none';
        if (!hasPrevious && isABPreviewMode) setABPreviewMode(false);
        return hasPrevious;
    } catch (e) {
        btnToggleABPreview.style.display = 'none';
        if (btnDownloadPrevious) btnDownloadPrevious.style.display = 'none';
        if (isABPreviewMode) setABPreviewMode(false);
        return false;
    }
}

function bindABPreviewSources() {
    if (!currentProjectId) return;
    const stamp = Date.now();
    if (videoPreview) {
        videoPreview.src = `/api/projects/${currentProjectId}/download?t=${stamp}`;
        videoPreview.style.display = '';
    }
    if (videoPreviewCurrent) {
        videoPreviewCurrent.src = `/api/projects/${currentProjectId}/download?t=${stamp}`;
    }
    if (videoPreviewPrevious) {
        videoPreviewPrevious.src = `/api/projects/${currentProjectId}/download?variant=previous&t=${stamp}`;
    }
    if (previewArea) {
        const holder = previewArea.querySelector('.preview-placeholder');
        if (holder) holder.style.display = 'none';
    }
}

async function toggleABPreviewMode() {
    if (!currentProjectId) return;
    const hasPrevious = await refreshABPreviewAvailability();
    if (!hasPrevious) {
        showToast('还没有上一版可对比，请先至少生成两次', 'info');
        return;
    }
    if (isABPreviewMode) {
        setABPreviewMode(false);
        return;
    }
    bindABPreviewSources();
    setABPreviewMode(true);
}

async function cancelCurrentGeneration() {
    if (!currentProjectId) return;
    try {
        const res = await apiPost(`/api/projects/${currentProjectId}/generate/cancel`, {});
        if (res?.error) throw new Error(res.error);
        showToast('已提交取消请求', 'info');
    } catch (e) {
        showToast(e.message || '取消失败', 'error');
    }
}

async function pauseGenerationQueue() {
    try {
        const res = await apiPost('/api/generation/queue/pause', {});
        if (res?.error) throw new Error(res.error);
        showToast('队列已暂停', 'info');
    } catch (e) {
        showToast(e.message || '暂停队列失败', 'error');
    }
}

async function resumeGenerationQueue() {
    try {
        const res = await apiPost('/api/generation/queue/resume', {});
        if (res?.error) throw new Error(res.error);
        showToast('队列已继续', 'success');
    } catch (e) {
        showToast(e.message || '继续队列失败', 'error');
    }
}

async function startGeneration() {
    if (!currentProjectId) return;

    try {
        await saveProject();
    } catch (e) {
        alert(e.message || 'Failed to save project');
        return;
    }

    let plannedScenes = scenes;
    try {
        const renderPlan = await api(`/api/projects/${currentProjectId}/timeline/render-plan`);
        if (renderPlan && renderPlan.ok && Array.isArray(renderPlan.scenes)) {
            plannedScenes = renderPlan.scenes;
        }
    } catch (e) {
        // Fall back to local scenes when render-plan is unavailable.
    }

    if (!plannedScenes || plannedScenes.length === 0) {
        alert('Please add at least one scene');
        return;
    }

    for (let i = 0; i < plannedScenes.length; i++) {
        if (!plannedScenes[i].image) {
            alert(`Scene #${i + 1} is missing image`);
            return;
        }
    }

    try {
        const preflight = await api(`/api/projects/${currentProjectId}/preflight/check`);
        if (preflight && preflight.preflight && preflight.ok === false) {
            renderPreflightPanel(preflight.preflight);
            showToast('生成前检查未通过，请先修复', 'error');
            return;
        }
        if (preflightPanel) preflightPanel.style.display = 'none';
    } catch (e) {
        // If check endpoint is unavailable, fallback to generate endpoint validation.
    }

    btnGenerate.disabled = true;
    btnGenerate.textContent = 'Generating...';
    setABPreviewMode(false);
    if (btnToggleABPreview) btnToggleABPreview.style.display = 'none';
    if (btnDownloadPrevious) btnDownloadPrevious.style.display = 'none';
    renderVersionCompareSummary(null, null);
    btnDownload.style.display = 'none';
    progressSection.style.display = '';
    progressBar.style.width = '0%';
    if (progressMessage) progressMessage.textContent = '正在初始化...';
    renderProgressStages([
        { label: '准备', state: 'active' },
        { label: '配音', state: 'pending' },
        { label: '字幕', state: 'pending' },
        { label: '合成', state: 'pending' },
        { label: '质检', state: 'pending' },
        { label: '完成', state: 'pending' },
    ]);
    renderProgressQueues([]);
    renderProgressLogs([{ stage: 'prepare', message: '正在初始化...' }]);
    resetQualityReport();

    const enableSubtitles = document.getElementById('enableSubtitles').checked;
    const subFontSize = document.getElementById('subFontSize') ? parseInt(document.getElementById('subFontSize').value) : 56;
    const subMarginSide = document.getElementById('subMarginSide') ? parseInt(document.getElementById('subMarginSide').value) : 40;
    const subMarginBottom = document.getElementById('subMarginBottom') ? parseInt(document.getElementById('subMarginBottom').value) : 180;
    const renderMode = partialRenderMode ? String(partialRenderMode.value || 'auto') : 'auto';
    let selectedSceneIndices = Array.from(selectedTimelineScenes).filter((idx) => Number.isInteger(idx)).sort((a, b) => a - b);
    let autoSelectedChanged = false;
    if (renderMode !== 'force_full' && partialRenderSelectedOnly && partialRenderSelectedOnly.checked && selectedSceneIndices.length === 0) {
        await refreshPartialRenderSuggestionUI(true);
        const suggest = partialRenderSuggestionCache;
        const changed = Array.isArray(suggest?.changed_scene_indices) ? suggest.changed_scene_indices : [];
        if (suggest?.has_baseline && changed.length > 0) {
            if (applySceneIndicesSelection(changed, 'replace')) {
                selectedSceneIndices = Array.from(selectedTimelineScenes).filter((idx) => Number.isInteger(idx)).sort((a, b) => a - b);
                autoSelectedChanged = true;
                showToast(`检测到 ${changed.length} 个变更分镜，已自动启用局部重渲`, 'success');
            }
        } else {
            showToast('未检测到变更分镜，已自动回退为全量生成', 'info');
        }
    }
    let usePartialRender = !!(partialRenderSelectedOnly && partialRenderSelectedOnly.checked && selectedSceneIndices.length > 0);
    if (renderMode === 'force_full') {
        usePartialRender = false;
        selectedSceneIndices = [];
        if (partialRenderSelectedOnly) partialRenderSelectedOnly.checked = false;
        showToast('已按策略切换为全量重渲', 'info');
    } else if (renderMode === 'force_partial') {
        if (!usePartialRender && selectedSceneIndices.length > 0) {
            usePartialRender = true;
        }
        if (!usePartialRender) {
            showToast('强制局部模式下未找到可重渲分镜，已回退全量', 'warn');
        }
    }
    const totalPlanned = Math.max(1, Number(plannedScenes.length || 1));
    if (usePartialRender && autoSelectedChanged && renderMode === 'auto') {
        const ratio = selectedSceneIndices.length / totalPlanned;
        if (ratio > AUTO_PARTIAL_MAX_RATIO) {
            usePartialRender = false;
            selectedSceneIndices = [];
            if (partialRenderSelectedOnly) partialRenderSelectedOnly.checked = false;
            showToast(`变更分镜占比 ${(ratio * 100).toFixed(0)}%，已自动切换为全量重渲`, 'info');
        }
    }

    const result = await apiPost(`/api/projects/${currentProjectId}/generate`, {
        enable_subtitles: enableSubtitles,
        font_size: subFontSize,
        margin_l: subMarginSide,
        margin_v: subMarginBottom,
        render_profile: renderProfile ? renderProfile.value : 'publish',
        subtitle_style: subtitleStyle ? subtitleStyle.value : 'default',
        subtitle_font: subtitleFont ? subtitleFont.value : 'yahei',
        video_title: videoTitle ? videoTitle.value.trim() : '',
        video_title_font: videoTitleFont ? videoTitleFont.value : 'yahei',
        video_title_x_pct: videoTitleX ? parseInt(videoTitleX.value || '50') : 50,
        video_title_y_pct: videoTitleY ? parseInt(videoTitleY.value || '8') : 8,
        video_title_font_size: videoTitleFontSize ? parseInt(videoTitleFontSize.value || '44') : 44,
        video_title_width_pct: videoTitleWidth ? parseInt(videoTitleWidth.value || '92') : 92,
        video_title_padding: videoTitlePadding ? parseInt(videoTitlePadding.value || '14') : 14,
        creator_username: creatorUsername ? creatorUsername.value.trim() : '',
        subtitle_char_limit: 56,
        partial_render_mode: renderMode,
        rerender_scope: rerenderScope ? String(rerenderScope.value || 'full') : 'full',
        partial_render_selected_only: usePartialRender,
        selected_scene_indices: usePartialRender ? selectedSceneIndices : [],
        auto_select_changed: usePartialRender && autoSelectedChanged,
    });

    if (result.error) {
        if (result.preflight) {
            renderPreflightPanel(result.preflight);
            showToast(result.error, 'error');
        } else {
            alert(result.error);
        }
        btnGenerate.disabled = false;
        btnGenerate.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2"/></svg> Retry`;
        return;
    }

    pollProgress();
}

async function pollProgress() {
    try {
        const status = await api(`/api/projects/${currentProjectId}/status`);

        progressBar.style.width = status.progress + '%';
        progressMessage.textContent = status.message || '';
        renderProgressStages(status.stages || []);
        renderProgressQueues(status.queues || []);
        renderPartialRenderSummary(status.partial_render_summary || null);
        renderProgressLogs(status.logs || []);

        if (status.error) {
            progressMessage.textContent = 'Failed: ' + status.message;
            renderProgressStages(status.stages || []);
            renderProgressQueues(status.queues || []);
            renderPartialRenderSummary(status.partial_render_summary || null);
            renderProgressLogs(status.logs || []);
            snapshotProgressHistory('整片生成', {
                message: status.message || '生成失败',
                partial_render_summary: status.partial_render_summary || null,
                stages: status.stages || [],
                queues: status.queues || [],
                logs: status.logs || [],
            }, 'error');
            btnGenerate.disabled = false;
            btnGenerate.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2"/></svg> Retry`;
            return;
        }

        if (status.done) {
            progressMessage.textContent = 'Completed';
            renderProgressStages(status.stages || []);
            renderProgressQueues(status.queues || []);
            renderPartialRenderSummary(status.partial_render_summary || null);
            renderProgressLogs(status.logs || []);
            snapshotProgressHistory('整片生成', {
                message: status.message || '视频生成完成',
                partial_render_summary: status.partial_render_summary || null,
                stages: status.stages || [],
                queues: status.queues || [],
                logs: status.logs || [],
            }, 'done');
            btnGenerate.disabled = false;
            btnGenerate.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2"/></svg> Regenerate`;
            btnDownload.style.display = '';
            bindABPreviewSources();
            if (status.has_previous_output) {
                if (btnToggleABPreview) btnToggleABPreview.style.display = '';
                if (btnDownloadPrevious) btnDownloadPrevious.style.display = '';
            } else {
                await refreshABPreviewAvailability();
            }

            if (status.quality_report) {
                renderQualityReport(status.quality_report);
            } else {
                fetchQualityReport();
            }
            await refreshVersionCompareSummary();
            partialRenderSuggestionCache = null;
            await refreshPartialRenderSuggestionUI(true);
            return;
        }

        setTimeout(pollProgress, 1500);
    } catch (e) {
        setTimeout(pollProgress, 3000);
    }
}

function downloadVideo() {
    if (!currentProjectId) return;
    window.open(`/api/projects/${currentProjectId}/download`, '_blank');
}

function downloadPreviousVideo() {
    if (!currentProjectId) return;
    window.open(`/api/projects/${currentProjectId}/download?variant=previous`, '_blank');
}

async function exportJianyingDraft() {
    if (!currentProjectId) return;
    if (btnExportDraft) {
        btnExportDraft.disabled = true;
        btnExportDraft.textContent = '正在导出草稿...';
    }
    try {
        await saveProject();
        const selectedOnly = !!(draftExportSelectedOnly && draftExportSelectedOnly.checked);
        const selectedSceneIndices = selectedOnly
            ? Array.from(selectedTimelineScenes).filter((idx) => Number.isInteger(idx))
            : [];
        if (selectedOnly && selectedSceneIndices.length === 0) {
            throw new Error('请先在时间轴上选择要导出的分镜');
        }
        const data = await apiPost(`/api/projects/${currentProjectId}/draft/export`, {
            selected_only: selectedOnly,
            selected_scene_indices: selectedSceneIndices,
        });
        if (!data || data.error) {
            throw new Error(data?.error || '导出草稿失败');
        }
        if (data.download_url) {
            window.open(data.download_url, '_blank');
        }
        const clipCount = data?.manifest?.video_segment_count || data?.manifest?.scene_count || scenes.length;
        const scopeLabel = selectedOnly ? '已选分镜' : '全部分镜';
        showToast(`剪映草稿已导出（${scopeLabel}，${clipCount} 个片段）`, 'success');
    } catch (e) {
        showToast(e.message || '导出草稿失败', 'error');
    } finally {
        if (btnExportDraft) {
            btnExportDraft.disabled = false;
            btnExportDraft.textContent = '导出剪映草稿';
        }
    }
}

async function openDraftFolder() {
    if (!currentProjectId) return;
    try {
        const data = await apiPost(`/api/projects/${currentProjectId}/draft/open-folder`, {});
        if (!data || data.error) throw new Error(data?.error || '打开草稿目录失败');
        showToast('已打开草稿目录', 'success');
    } catch (e) {
        showToast(e.message || '打开草稿目录失败', 'error');
    }
}

async function importAsrSubtitles() {
    if (!currentProjectId) return;
    if (btnImportAsrSubtitles) {
        btnImportAsrSubtitles.disabled = true;
        btnImportAsrSubtitles.textContent = 'ASR 处理中...';
    }
    try {
        const payload = getAsrPayloadBase();
        payload.provider = 'vibevoice';
        payload.write_scene_scripts = !!(asrWriteSceneScripts && asrWriteSceneScripts.checked);
        const res = await apiPost(`/api/projects/${currentProjectId}/timeline/subtitles/import-asr`, payload);
        if (res?.error) throw new Error(res.error);
        await loadProject(currentProjectId);
        showToast(`ASR 导入完成：${res.subtitle_item_count || 0} 条字幕`, 'success');
    } catch (e) {
        showToast(e.message || 'ASR 导入失败', 'error');
    } finally {
        if (btnImportAsrSubtitles) {
            btnImportAsrSubtitles.disabled = false;
            btnImportAsrSubtitles.textContent = 'ASR 导入字幕轨道';
        }
    }
}

function getAsrPayloadBase() {
    const sourceAudio = asrSourceAudio ? String(asrSourceAudio.value || 'final') : 'final';
    const hotwords = asrHotwords
        ? String(asrHotwords.value || '')
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean)
        : [];
    const payload = {
        source_audio: sourceAudio,
        audio_path: asrAudioPath ? String(asrAudioPath.value || '').trim() : '',
        max_chars_per_line: asrMaxChars ? Number(asrMaxChars.value || 24) : 24,
        vibevoice: {
            mode: asrMode ? String(asrMode.value || 'service') : 'service',
            service_url: asrServiceUrl ? String(asrServiceUrl.value || '').trim() : '',
            command: asrCommand ? String(asrCommand.value || '').trim() : '',
            hotwords,
        },
    };
    if (sourceAudio !== 'custom') payload.audio_path = '';
    return payload;
}

function renderAsrTestResult(data, isError = false) {
    if (!asrTestResult) return;
    if (isError) {
        latestAsrSuggestions = null;
        asrTestResult.innerHTML = `<p class="text-muted" style="color:#ff7b7b;">${String(data || 'ASR 测试失败')}</p>`;
        return;
    }
    latestAsrSuggestions = data?.suggestions || null;
    const segs = Array.isArray(data?.preview_segments) ? data.preview_segments : [];
    const hotwordTips = Array.isArray(data?.suggestions?.suggested_hotwords) ? data.suggestions.suggested_hotwords : [];
    const suggestChars = Number(data?.suggestions?.suggested_max_chars_per_line || 0);
    const rows = segs.map((s, i) => {
        const st = Number(s?.start_sec ?? 0).toFixed(2);
        const ed = Number(s?.end_sec ?? 0).toFixed(2);
        const spk = s?.speaker || 'SPEAKER_01';
        const txt = (s?.text || '').toString();
        return `<div style="padding:4px 0; border-bottom:1px solid rgba(255,255,255,0.06);"><strong>#${i + 1}</strong> [${st}-${ed}] ${spk}：${txt}</div>`;
    }).join('');
    asrTestResult.innerHTML = `
        <div style="font-size:12px; color:var(--text-secondary); margin-bottom:6px;">识别段数：${Number(data?.segment_count || 0)}，音频：${data?.audio_path || ''}</div>
        <div style="font-size:12px; color:var(--text-secondary); margin-bottom:6px;">建议断句长度：${suggestChars || '-'}；建议热词：${hotwordTips.length ? hotwordTips.join(', ') : '-'}</div>
        ${rows || '<p class="text-muted">未返回预览段</p>'}
    `;
}

function applyAsrSuggestions() {
    const s = latestAsrSuggestions || {};
    const suggestedChars = Number(s.suggested_max_chars_per_line || 0);
    const hotwords = Array.isArray(s.suggested_hotwords) ? s.suggested_hotwords : [];
    if (suggestedChars > 0 && asrMaxChars) {
        asrMaxChars.value = String(Math.max(8, Math.min(48, suggestedChars)));
    }
    if (hotwords.length && asrHotwords) {
        asrHotwords.value = hotwords.join(',');
    }
    if (suggestedChars > 0 || hotwords.length > 0) {
        showToast('已采纳 ASR 测试建议', 'success');
    } else {
        showToast('暂无可采纳建议，请先执行一次 ASR 测试', 'info');
    }
}

async function runAsrHealthCheck() {
    if (!currentProjectId) return;
    if (btnAsrHealthCheck) {
        btnAsrHealthCheck.disabled = true;
        btnAsrHealthCheck.textContent = '检测中...';
    }
    try {
        const payload = getAsrPayloadBase();
        const res = await apiPost(`/api/projects/${currentProjectId}/timeline/subtitles/asr-health`, payload);
        if (res?.error) throw new Error(res.error);
        if (!res?.ok) throw new Error(res?.message || res?.error || 'ASR 服务不可用');
        showToast(`ASR 服务可用（${res.mode}${res.status_code ? `, ${res.status_code}` : ''}）`, 'success');
    } catch (e) {
        showToast(e.message || 'ASR 服务检测失败', 'error');
    } finally {
        if (btnAsrHealthCheck) {
            btnAsrHealthCheck.disabled = false;
            btnAsrHealthCheck.textContent = '检测 ASR 服务';
        }
    }
}

async function runAsrQuickTest() {
    if (!currentProjectId) return;
    if (btnAsrTestRun) {
        btnAsrTestRun.disabled = true;
        btnAsrTestRun.textContent = '测试中...';
    }
    try {
        const payload = getAsrPayloadBase();
        payload.max_segments = 3;
        const res = await apiPost(`/api/projects/${currentProjectId}/timeline/subtitles/asr-test`, payload);
        if (res?.error) throw new Error(res.error);
        renderAsrTestResult(res, false);
        showToast('ASR 测试成功', 'success');
    } catch (e) {
        renderAsrTestResult(e.message || 'ASR 测试失败', true);
        showToast(e.message || 'ASR 测试失败', 'error');
    } finally {
        if (btnAsrTestRun) {
            btnAsrTestRun.disabled = false;
            btnAsrTestRun.textContent = '一键测试转写';
        }
    }
}

function toggleSubtitleEditor() {
    if (!subtitleEditorPanel) return;
    const next = subtitleEditorPanel.style.display === 'none' || !subtitleEditorPanel.style.display;
    subtitleEditorPanel.style.display = next ? '' : 'none';
    if (btnOpenSubtitleEditor) {
        btnOpenSubtitleEditor.textContent = next ? '关闭字幕微调' : '打开字幕微调';
    }
    updateSubtitleEditorSceneHint();
    if (next) updateSubtitleEditorStatsFromText();
}

function getTimelineSceneListForEditor() {
    if (renderPlanCache && Array.isArray(renderPlanCache.scenes) && renderPlanCache.scenes.length > 0) {
        return renderPlanCache.scenes;
    }
    return scenes || [];
}

function getSceneTimeWindow(sceneIndex) {
    const list = getTimelineSceneListForEditor();
    if (!Number.isInteger(sceneIndex) || sceneIndex < 0) return null;
    let cursor = 0.0;
    for (let i = 0; i < list.length; i += 1) {
        const s = list[i] || {};
        const mapped = Number.isInteger(s.source_scene_index) ? s.source_scene_index : i;
        const dur = Number(s.duration || 5);
        const start = cursor;
        const end = start + Math.max(0.2, dur);
        if (mapped === sceneIndex) return { start, end, mapped_index: mapped };
        cursor = end;
        if (i < list.length - 1) {
            cursor -= Number(s.transition_duration || 0.8);
        }
    }
    return null;
}

function overlapSec(aStart, aEnd, bStart, bEnd) {
    const s = Math.max(Number(aStart || 0), Number(bStart || 0));
    const e = Math.min(Number(aEnd || 0), Number(bEnd || 0));
    return Math.max(0, e - s);
}

function updateSubtitleEditorSceneHint() {
    if (!subtitleEditorSceneHint) return;
    if (activeSceneIndex < 0) {
        subtitleEditorSceneHint.value = '未选择';
        return;
    }
    const win = getSceneTimeWindow(activeSceneIndex);
    if (!win) {
        subtitleEditorSceneHint.value = `#${activeSceneIndex + 1}`;
        return;
    }
    subtitleEditorSceneHint.value = `#${activeSceneIndex + 1} (${win.start.toFixed(2)}-${win.end.toFixed(2)}s)`;
}

function formatSubtitleItemsToEditorText(items = []) {
    return (items || []).map((it) => {
        const st = Number(it?.start ?? 0).toFixed(2);
        const ed = Number(it?.end ?? (Number(st) + 1.5)).toFixed(2);
        const speaker = String(it?.speaker || '').trim();
        const text = String(it?.text || '').replace(/\r?\n/g, ' ').trim();
        return speaker
            ? `${st} --> ${ed} | ${speaker} | ${text}`
            : `${st} --> ${ed} | ${text}`;
    }).join('\n');
}

function parseEditorTextToSubtitleItems(text = '') {
    const lines = String(text || '')
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter(Boolean);
    const items = [];
    lines.forEach((line) => {
        const parts = line.split('|');
        if (parts.length < 2) return;
        const timePart = String(parts[0] || '').trim();
        let speaker = '';
        let txt = '';
        if (parts.length >= 3) {
            speaker = String(parts[1] || '').trim();
            txt = String(parts.slice(2).join('|') || '').trim();
        } else {
            txt = String(parts.slice(1).join('|') || '').trim();
        }
        if (!txt) return;
        const m = timePart.match(/([0-9]+(?:\.[0-9]+)?)\s*-->\s*([0-9]+(?:\.[0-9]+)?)/);
        if (!m) return;
        const st = Number(m[1]);
        const ed = Number(m[2]);
        if (!Number.isFinite(st) || !Number.isFinite(ed)) return;
        items.push({
            start: Math.max(0, st),
            end: Math.max(st + 0.12, ed),
            text: txt,
            speaker,
            source: 'manual_editor',
        });
    });
    items.sort((a, b) => a.start - b.start);
    return items;
}

function populateSubtitleSpeakerFilter(items = []) {
    if (!subtitleEditorSpeakerFilter) return;
    const current = String(subtitleEditorSpeakerFilter.value || 'all');
    const speakers = Array.from(new Set((items || [])
        .map((it) => String(it?.speaker || '').trim())
        .filter(Boolean)));
    subtitleEditorSpeakerFilter.innerHTML = '<option value="all">全部说话人</option>';
    speakers.forEach((spk) => {
        const opt = document.createElement('option');
        opt.value = spk;
        opt.textContent = spk;
        subtitleEditorSpeakerFilter.appendChild(opt);
    });
    subtitleEditorSpeakerFilter.value = speakers.includes(current) || current === 'all' ? current : 'all';
}

function applySubtitleEditorSpeakerFilter() {
    if (!subtitleEditorText) return;
    const selected = subtitleEditorSpeakerFilter ? String(subtitleEditorSpeakerFilter.value || 'all') : 'all';
    const items = selected === 'all'
        ? subtitleEditorLoadedItems
        : subtitleEditorLoadedItems.filter((it) => String(it?.speaker || '').trim() === selected);
    subtitleEditorText.value = formatSubtitleItemsToEditorText(items);
    updateSubtitleEditorStats(items);
}

function mergeShortSubtitleLines() {
    if (!subtitleEditorText) return;
    const items = parseEditorTextToSubtitleItems(subtitleEditorText.value);
    if (items.length < 2) {
        showToast('字幕行太少，无需合并', 'info');
        return;
    }
    const merged = [];
    let i = 0;
    while (i < items.length) {
        const cur = { ...items[i] };
        if (i < items.length - 1) {
            const nxt = items[i + 1];
            const curText = String(cur.text || '').trim();
            const curDur = Number(cur.end || 0) - Number(cur.start || 0);
            const gap = Number(nxt.start || 0) - Number(cur.end || 0);
            const canMerge = curText.length <= 10 && curDur <= 1.0 && gap <= 0.25;
            const sameSpeaker = String(cur.speaker || '') === String(nxt.speaker || '');
            if (canMerge && sameSpeaker) {
                cur.text = `${curText}${String(nxt.text || '').trim()}`;
                cur.end = Number(nxt.end || cur.end);
                merged.push(cur);
                i += 2;
                continue;
            }
        }
        merged.push(cur);
        i += 1;
    }
    subtitleEditorText.value = formatSubtitleItemsToEditorText(merged);
    updateSubtitleEditorStats(merged);
    showToast(`已合并短句：${items.length} -> ${merged.length}`, 'success');
}

function analyzeSubtitleItems(items = []) {
    const arr = (items || []).slice().sort((a, b) => Number(a.start || 0) - Number(b.start || 0));
    let overlapCount = 0;
    let minDur = Number.POSITIVE_INFINITY;
    arr.forEach((it, idx) => {
        const st = Number(it.start || 0);
        const ed = Number(it.end || st);
        minDur = Math.min(minDur, Math.max(0, ed - st));
        if (idx < arr.length - 1) {
            const nst = Number(arr[idx + 1].start || 0);
            if (ed > nst) overlapCount += 1;
        }
    });
    if (!Number.isFinite(minDur)) minDur = 0;
    return { count: arr.length, overlapCount, minDur };
}

function updateSubtitleEditorStats(items = null) {
    if (!subtitleEditorStats) return;
    const parsed = Array.isArray(items) ? items : parseEditorTextToSubtitleItems(subtitleEditorText ? subtitleEditorText.value : '');
    const stat = analyzeSubtitleItems(parsed);
    subtitleEditorStats.textContent = `统计：${stat.count} 条，重叠 ${stat.overlapCount} 处，最小时长 ${(stat.minDur * 1000).toFixed(0)}ms`;
}

function updateSubtitleEditorStatsFromText() {
    updateSubtitleEditorStats(null);
}

function shiftSubtitleTimings(direction = 1) {
    if (!subtitleEditorText) return;
    const items = parseEditorTextToSubtitleItems(subtitleEditorText.value);
    if (!items.length) {
        showToast('没有可偏移的字幕', 'info');
        return;
    }
    const shiftMs = Math.max(0, Number(subtitleEditorShiftMs ? subtitleEditorShiftMs.value : 100) || 100);
    const delta = (direction >= 0 ? 1 : -1) * (shiftMs / 1000);
    const shifted = items.map((it) => {
        const dur = Math.max(0.12, Number(it.end || 0) - Number(it.start || 0));
        const st = Math.max(0, Number(it.start || 0) + delta);
        return { ...it, start: st, end: st + dur };
    });
    subtitleEditorText.value = formatSubtitleItemsToEditorText(shifted);
    updateSubtitleEditorStats(shifted);
    showToast(`已${direction >= 0 ? '后移' : '前移'} ${shiftMs}ms`, 'success');
}

function normalizeSubtitleTimings() {
    if (!subtitleEditorText) return;
    const items = parseEditorTextToSubtitleItems(subtitleEditorText.value)
        .sort((a, b) => Number(a.start || 0) - Number(b.start || 0));
    if (!items.length) {
        showToast('没有可修复的字幕', 'info');
        return;
    }
    const minDurMs = Math.max(80, Number(subtitleEditorMinDurMs ? subtitleEditorMinDurMs.value : 120) || 120);
    const minDur = minDurMs / 1000;
    for (let i = 0; i < items.length; i += 1) {
        const cur = items[i];
        if (Number(cur.end || 0) - Number(cur.start || 0) < minDur) {
            cur.end = Number(cur.start || 0) + minDur;
        }
        if (i < items.length - 1) {
            const nxt = items[i + 1];
            if (Number(cur.end || 0) > Number(nxt.start || 0)) {
                const targetEnd = Math.max(Number(cur.start || 0) + minDur, Number(nxt.start || 0) - 0.03);
                cur.end = targetEnd;
                if (Number(cur.end || 0) > Number(nxt.start || 0)) {
                    nxt.start = Number(cur.end || 0) + 0.03;
                    if (Number(nxt.end || 0) < Number(nxt.start || 0) + minDur) {
                        nxt.end = Number(nxt.start || 0) + minDur;
                    }
                }
            }
        }
    }
    subtitleEditorText.value = formatSubtitleItemsToEditorText(items);
    updateSubtitleEditorStats(items);
    showToast('已自动修复重叠并规范最小时长', 'success');
}

function renderSubtitleQcReport(report) {
    if (!subtitleQcReport) return;
    if (!report || typeof report !== 'object') {
        subtitleQcReport.innerHTML = '<p class="text-muted">暂无质检报告</p>';
        return;
    }
    const summary = report.summary || {};
    const issues = Array.isArray(report.issues) ? report.issues : [];
    const preview = issues.slice(0, 8).map((it, idx) => {
        const level = String(it?.level || 'info');
        const msg = String(it?.message || '');
        const code = String(it?.code || '');
        return `<div style="padding:4px 0; border-bottom:1px solid rgba(255,255,255,0.06);">
            <strong>#${idx + 1}</strong> [${level}] ${code}：${msg}
        </div>`;
    }).join('');
    subtitleQcReport.innerHTML = `
        <div style="font-size:12px; color:var(--text-secondary); margin-bottom:6px;">
            质检：${Number(summary.total_items || 0)} 条，问题 ${Number(summary.issue_count || 0)}（错误 ${Number(summary.error_count || 0)}，警告 ${Number(summary.warning_count || 0)}）
        </div>
        ${preview || '<p class="text-muted">未发现问题</p>'}
    `;
}

function focusSubtitleEditorLine(lineNumber) {
    if (!subtitleEditorText) return;
    const n = Math.max(1, Number(lineNumber || 1));
    const text = String(subtitleEditorText.value || '');
    const lines = text.split('\n');
    let start = 0;
    for (let i = 0; i < Math.min(n - 1, lines.length); i += 1) {
        start += lines[i].length + 1;
    }
    const end = start + (lines[Math.max(0, n - 1)] || '').length;
    subtitleEditorText.focus();
    subtitleEditorText.setSelectionRange(start, end);
}

function renderSubtitleDiffPanel() {
    if (!subtitleQcDiff) return;
    const rows = Array.isArray(subtitleDiffRows) ? subtitleDiffRows : [];
    if (!rows.length) {
        subtitleQcDiff.innerHTML = '<p class="text-muted">暂无修复差异</p>';
        return;
    }
    const pending = rows.filter((r) => !subtitleDiffConfirmed.has(r.key)).length;
    const visibleRows = subtitleDiffShowPendingOnly
        ? rows.filter((r) => !subtitleDiffConfirmed.has(r.key))
        : rows;
    const listHtml = visibleRows.slice(0, 20).map((r, idx) => {
        const confirmed = subtitleDiffConfirmed.has(r.key);
        return `
        <div class="subtitle-diff-row" data-line="${r.line}" style="padding:4px 0; border-bottom:1px solid rgba(255,255,255,0.06); cursor:pointer; opacity:${confirmed ? '0.68' : '1'};">
            <button class="subtitle-diff-toggle btn btn-ghost btn-xs" data-key="${r.key}" style="margin-right:6px; min-width:60px;">${confirmed ? '已确认' : '未确认'}</button>
            <strong>#${idx + 1}</strong> [${r.label}] 行 ${r.line}：${r.desc}
        </div>
        `;
    }).join('');
    const doneTips = pending === 0
        ? `<span class="up" style="margin-left:8px;">全部确认完成</span>`
        : '';
    subtitleQcDiff.innerHTML = `
        <div style="font-size:12px; color:var(--text-secondary); margin-bottom:6px;">
            差异确认：共 ${rows.length} 条，待确认 <strong>${pending}</strong> 条
            <button id="btnSubtitleDiffTogglePending" class="btn btn-ghost btn-xs" style="margin-left:8px;">${subtitleDiffShowPendingOnly ? '显示全部' : '仅看未确认'}</button>
            <button id="btnSubtitleDiffConfirmAll" class="btn btn-ghost btn-xs" style="margin-left:8px;">全部确认</button>
            <button id="btnSubtitleDiffReset" class="btn btn-ghost btn-xs" style="margin-left:6px;">重置确认</button>
            ${doneTips}
        </div>
        ${listHtml || '<p class="text-muted">当前视图无差异</p>'}
    `;
    const btnToggle = document.getElementById('btnSubtitleDiffTogglePending');
    const btnAll = document.getElementById('btnSubtitleDiffConfirmAll');
    const btnReset = document.getElementById('btnSubtitleDiffReset');
    if (btnToggle) btnToggle.onclick = () => {
        subtitleDiffShowPendingOnly = !subtitleDiffShowPendingOnly;
        renderSubtitleDiffPanel();
        scheduleSubtitleDiffStatePersist();
    };
    if (btnAll) btnAll.onclick = () => {
        subtitleDiffRows.forEach((r) => subtitleDiffConfirmed.add(r.key));
        renderSubtitleDiffPanel();
        scheduleSubtitleDiffStatePersist();
    };
    if (btnReset) btnReset.onclick = () => {
        subtitleDiffConfirmed.clear();
        renderSubtitleDiffPanel();
        scheduleSubtitleDiffStatePersist();
    };
}

function toggleSubtitleDiffConfirm(key) {
    if (!key) return;
    if (subtitleDiffConfirmed.has(key)) subtitleDiffConfirmed.delete(key);
    else subtitleDiffConfirmed.add(key);
    renderSubtitleDiffPanel();
    scheduleSubtitleDiffStatePersist();
}

function currentSubtitleDiffStatePayload() {
    const rows = (subtitleDiffRows || []).slice(0, 200).map((r) => ({
        key: String(r.key || ''),
        line: Number(r.line || 0),
        label: String(r.label || ''),
        desc: String(r.desc || '').slice(0, 120),
    }));
    return {
        rows,
        confirmed_keys: Array.from(subtitleDiffConfirmed).slice(0, 400),
        pending_only: !!subtitleDiffShowPendingOnly,
        updated_at: new Date().toISOString(),
    };
}

function scheduleSubtitleDiffStatePersist(delay = 240) {
    if (!currentProjectId) return;
    if (subtitleDiffPersistTimer) clearTimeout(subtitleDiffPersistTimer);
    subtitleDiffPersistTimer = setTimeout(() => {
        subtitleDiffPersistTimer = null;
        persistSubtitleDiffState().catch(() => {});
    }, delay);
}

async function persistSubtitleDiffState() {
    if (!currentProjectId) return;
    const payload = { subtitle_diff_state: currentSubtitleDiffStatePayload() };
    await api(`/api/projects/${currentProjectId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        silentMeta: true,
    });
}

function renderSubtitleQcDiffSummary(beforeItems = null, afterItems = null) {
    if (!Array.isArray(beforeItems) || !Array.isArray(afterItems)) {
        subtitleDiffRows = [];
        subtitleDiffConfirmed.clear();
        subtitleDiffShowPendingOnly = false;
        renderSubtitleDiffPanel();
        scheduleSubtitleDiffStatePersist();
        return;
    }
    const b = beforeItems || [];
    const a = afterItems || [];
    const minLen = Math.min(b.length, a.length);
    let timingChanged = 0;
    let textChanged = 0;
    const rows = [];
    for (let i = 0; i < minLen; i += 1) {
        const bi = b[i] || {};
        const ai = a[i] || {};
        const bs = Number(bi.start || 0), be = Number(bi.end || 0);
        const as = Number(ai.start || 0), ae = Number(ai.end || 0);
        const tChanged = Math.abs(bs - as) > 1e-3 || Math.abs(be - ae) > 1e-3;
        const xChanged = String(bi.text || '') !== String(ai.text || '');
        if (tChanged) timingChanged += 1;
        if (xChanged) textChanged += 1;
        if (tChanged || xChanged) {
            const beforeTxt = String(bi.text || '').slice(0, 24);
            const afterTxt = String(ai.text || '').slice(0, 24);
            rows.push({
                key: `c_${i}_${beforeTxt}_${afterTxt}`,
                line: i + 1,
                label: `${tChanged ? '时间' : ''}${tChanged && xChanged ? '+' : ''}${xChanged ? '文本' : ''}`,
                desc: `${beforeTxt}${beforeTxt !== afterTxt ? ` -> ${afterTxt}` : ''}`,
            });
        }
    }
    const added = Math.max(0, a.length - b.length);
    const removed = Math.max(0, b.length - a.length);
    for (let i = minLen; i < a.length; i += 1) {
        rows.push({
            key: `a_${i}_${String(a[i]?.text || '').slice(0, 24)}`,
            line: i + 1,
            label: '新增',
            desc: String(a[i]?.text || '').slice(0, 24),
        });
    }
    for (let i = minLen; i < b.length; i += 1) {
        rows.push({
            key: `d_${i}_${String(b[i]?.text || '').slice(0, 24)}`,
            line: Math.max(1, Math.min(a.length || 1, i + 1)),
            label: '删除',
            desc: String(b[i]?.text || '').slice(0, 24),
        });
    }
    subtitleDiffRows = rows;
    subtitleDiffConfirmed.clear();
    subtitleDiffShowPendingOnly = false;
    renderSubtitleDiffPanel();
    scheduleSubtitleDiffStatePersist();
    if (!subtitleQcDiff) return;
    const summary = document.createElement('div');
    summary.style.fontSize = '12px';
    summary.style.color = 'var(--text-secondary)';
    summary.style.marginBottom = '6px';
    summary.textContent = `修复差异：时间变更 ${timingChanged} 条，文本变更 ${textChanged} 条，新增 ${added} 条，删除 ${removed} 条`;
    subtitleQcDiff.prepend(summary);
}

function undoSubtitleQcFix() {
    if (!subtitleEditorText) return;
    if (!subtitleQcUndoSnapshot || !Array.isArray(subtitleQcUndoSnapshot.items)) {
        showToast('没有可撤销的修复记录', 'info');
        return;
    }
    subtitleEditorText.value = formatSubtitleItemsToEditorText(subtitleQcUndoSnapshot.items);
    updateSubtitleEditorStats(subtitleQcUndoSnapshot.items);
    renderSubtitleQcDiffSummary(null, null);
    showToast('已撤销到修复前内容（如需生效请重新保存）', 'success');
    subtitleQcUndoSnapshot = null;
    scheduleSubtitleDiffStatePersist();
}

async function previewSubtitleQc() {
    if (!currentProjectId || !subtitleEditorText) return;
    try {
        const items = parseEditorTextToSubtitleItems(subtitleEditorText.value);
        const payload = {
            items,
            min_dur_ms: subtitleEditorMinDurMs ? Number(subtitleEditorMinDurMs.value || 120) : 120,
            max_chars_per_line: asrMaxChars ? Number(asrMaxChars.value || 24) : 24,
        };
        const res = await apiPost(`/api/projects/${currentProjectId}/timeline/subtitles/qc/preview`, payload);
        if (res?.error) throw new Error(res.error);
        renderSubtitleQcReport(res.report || null);
        showToast('字幕质检完成', 'success');
    } catch (e) {
        renderSubtitleQcReport(null);
        showToast(e.message || '字幕质检失败', 'error');
    }
}

async function applySubtitleQcAndSave() {
    if (!currentProjectId || !subtitleEditorText) return;
    if (btnSubtitleQcApplySave) {
        btnSubtitleQcApplySave.disabled = true;
        btnSubtitleQcApplySave.textContent = '修复中...';
    }
    try {
        const editedItems = parseEditorTextToSubtitleItems(subtitleEditorText.value);
        if (!editedItems.length) {
            showToast('没有可修复的字幕', 'info');
            return;
        }
        subtitleQcUndoSnapshot = {
            created_at: Date.now(),
            items: editedItems.map((x) => ({ ...x })),
        };
        const qcPayload = {
            items: editedItems,
            min_dur_ms: subtitleEditorMinDurMs ? Number(subtitleEditorMinDurMs.value || 120) : 120,
            max_chars_per_line: asrMaxChars ? Number(asrMaxChars.value || 24) : 24,
            apply_to_timeline: false,
        };
        const qcRes = await apiPost(`/api/projects/${currentProjectId}/timeline/subtitles/qc/apply`, qcPayload);
        if (qcRes?.error) throw new Error(qcRes.error);
        const fixedItems = Array.isArray(qcRes?.report?.items) ? qcRes.report.items : editedItems;
        subtitleEditorText.value = formatSubtitleItemsToEditorText(fixedItems);
        updateSubtitleEditorStats(fixedItems);
        renderSubtitleQcReport(qcRes.report || null);
        renderSubtitleQcDiffSummary(editedItems, fixedItems);

        const scope = subtitleEditorScope ? String(subtitleEditorScope.value || 'all') : 'all';
        let items = fixedItems;
        if (scope === 'current_scene') {
            const win = getSceneTimeWindow(activeSceneIndex);
            if (!win) throw new Error('请先选中一个分镜，再保存当前分镜字幕');
            const current = await api(`/api/projects/${currentProjectId}/timeline/subtitles`);
            if (current?.error) throw new Error(current.error);
            const allItems = Array.isArray(current?.items) ? current.items : [];
            const preserved = allItems.filter((it) => {
                const st = Number(it?.start ?? 0);
                const ed = Number(it?.end ?? (st + 0.2));
                return overlapSec(st, ed, win.start, win.end) <= 0;
            });
            const scoped = fixedItems
                .map((it) => ({
                    ...it,
                    start: Math.max(win.start, Number(it.start || 0)),
                    end: Math.min(win.end, Math.max(Number(it.end || 0), Number(it.start || 0) + 0.12)),
                }))
                .filter((it) => Number(it.end || 0) > Number(it.start || 0));
            items = preserved.concat(scoped).sort((a, b) => Number(a.start || 0) - Number(b.start || 0));
        }
        const saveRes = await api(`/api/projects/${currentProjectId}/timeline/subtitles`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ kind: 'manual', items }),
        });
        if (saveRes?.error) throw new Error(saveRes.error);
        await loadProject(currentProjectId);
        showToast('字幕已一键修复并保存', 'success');
    } catch (e) {
        showToast(e.message || '一键修复失败', 'error');
    } finally {
        if (btnSubtitleQcApplySave) {
            btnSubtitleQcApplySave.disabled = false;
            btnSubtitleQcApplySave.textContent = '一键修复并保存';
        }
    }
}

async function loadSubtitleEditorFromTimeline() {
    if (!currentProjectId) return;
    if (!subtitleEditorText) return;
    try {
        const res = await api(`/api/projects/${currentProjectId}/timeline/subtitles`);
        if (res?.error) throw new Error(res.error);
        let items = Array.isArray(res?.items) ? res.items : [];
        const scope = subtitleEditorScope ? String(subtitleEditorScope.value || 'all') : 'all';
        if (scope === 'current_scene') {
            const win = getSceneTimeWindow(activeSceneIndex);
            if (!win) {
                throw new Error('请先选中一个分镜，再加载当前分镜字幕');
            }
            items = items.filter((it) => {
                const st = Number(it?.start ?? 0);
                const ed = Number(it?.end ?? (st + 0.2));
                return overlapSec(st, ed, win.start, win.end) > 0;
            });
        }
        subtitleEditorLoadedItems = items.slice();
        subtitleQcUndoSnapshot = null;
        populateSubtitleSpeakerFilter(subtitleEditorLoadedItems);
        applySubtitleEditorSpeakerFilter();
        renderSubtitleQcReport(null);
        renderSubtitleQcDiffSummary(null, null);
        showToast(`已加载 ${items.length} 条字幕`, 'success');
    } catch (e) {
        showToast(e.message || '加载字幕失败', 'error');
    }
}

async function reflowSubtitleEditorText() {
    if (!currentProjectId) return;
    if (!subtitleEditorText) return;
    try {
        const items = parseEditorTextToSubtitleItems(subtitleEditorText.value);
        if (!items.length) {
            showToast('没有可重排的字幕行', 'info');
            return;
        }
        const payload = {
            items,
            max_chars_per_line: asrMaxChars ? Number(asrMaxChars.value || 24) : 24,
            min_dur_ms: subtitleEditorMinDurMs ? Number(subtitleEditorMinDurMs.value || 120) : 120,
        };
        const res = await apiPost(`/api/projects/${currentProjectId}/timeline/subtitles/reflow`, payload);
        if (res?.error) throw new Error(res.error);
        const out = Array.isArray(res?.items) ? res.items : [];
        subtitleEditorText.value = formatSubtitleItemsToEditorText(out);
        updateSubtitleEditorStats(out);
        showToast(`已重排为 ${out.length} 条字幕`, 'success');
    } catch (e) {
        showToast(e.message || '字幕重排失败', 'error');
    }
}

async function saveSubtitleEditorToTimeline() {
    if (!currentProjectId) return;
    if (!subtitleEditorText) return;
    if (btnSubtitleEditorSave) {
        btnSubtitleEditorSave.disabled = true;
        btnSubtitleEditorSave.textContent = '保存中...';
    }
    try {
        const editedItems = parseEditorTextToSubtitleItems(subtitleEditorText.value);
        if (!editedItems.length) {
            showToast('没有可保存的字幕行', 'info');
            return;
        }
        let items = editedItems;
        const scope = subtitleEditorScope ? String(subtitleEditorScope.value || 'all') : 'all';
        if (scope === 'current_scene') {
            const win = getSceneTimeWindow(activeSceneIndex);
            if (!win) throw new Error('请先选中一个分镜，再保存当前分镜字幕');
            const current = await api(`/api/projects/${currentProjectId}/timeline/subtitles`);
            if (current?.error) throw new Error(current.error);
            const allItems = Array.isArray(current?.items) ? current.items : [];
            const preserved = allItems.filter((it) => {
                const st = Number(it?.start ?? 0);
                const ed = Number(it?.end ?? (st + 0.2));
                return overlapSec(st, ed, win.start, win.end) <= 0;
            });
            const scoped = editedItems
                .map((it) => ({
                    ...it,
                    start: Math.max(win.start, Number(it.start || 0)),
                    end: Math.min(win.end, Math.max(Number(it.end || 0), Number(it.start || 0) + 0.12)),
                }))
                .filter((it) => Number(it.end || 0) > Number(it.start || 0));
            items = preserved.concat(scoped).sort((a, b) => Number(a.start || 0) - Number(b.start || 0));
        }
        const res = await api(`/api/projects/${currentProjectId}/timeline/subtitles`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ kind: 'manual', items }),
        });
        if (res?.error) throw new Error(res.error);
        await loadProject(currentProjectId);
        showToast(`字幕已保存：${editedItems.length} 条（${scope === 'current_scene' ? '当前分镜' : '全部'}）`, 'success');
    } catch (e) {
        showToast(e.message || '保存字幕失败', 'error');
    } finally {
        if (btnSubtitleEditorSave) {
            btnSubtitleEditorSave.disabled = false;
            btnSubtitleEditorSave.textContent = '保存到时间轴';
        }
    }
}

// ============ Batch Import ============
async function handleBatchImport() {
    if (!currentProjectId) return;

    const batchText = $('#batchText').value.trim();
    const imageDirsText = $('#batchImageDirs').value.trim();

    if (!batchText) {
        alert('请输入分镜内容');
        return;
    }

    const imageDirs = imageDirsText
        ? imageDirsText.split('\n').map(l => l.trim()).filter(Boolean)
        : [];

    const btnSubmit = $('#btnSubmitBatch');
    btnSubmit.disabled = true;
    btnSubmit.textContent = '解析中...';

    try {
        const result = await apiPost(`/api/projects/${currentProjectId}/batch-import`, {
            storyboard: batchText,
            image_dirs: imageDirs,
        });

        if (result.error) {
            alert(result.error);
            return;
        }

        // Update local state
        scenes = result.scenes || [];
        uploadedImages = (result.images || []).map(img => ({
            path: img.path,
            name: img.name,
            url: `/api/image-file?path=${encodeURIComponent(img.path)}`,
        }));

        // De-duplicate images
        const seen = new Set();
        uploadedImages = uploadedImages.filter(img => {
            if (seen.has(img.path)) return false;
            seen.add(img.path);
            return true;
        });

        activeSceneIndex = 0;
        resetPacingResults();
        resetDuckingResults();
        renderImageList();
        renderScenes();
        updateTimeline();
        await refreshRenderPlanSummary();

        const issues = Array.isArray(result.issues) ? result.issues : [];
        importIssues = Array.isArray(result.import_issues) ? result.import_issues : issues;
        selectedIssueIds = new Set();
        const unresolved = getUnresolvedImportIssues();
        const firstIssueSceneIndex = renderBatchIssues(getFilteredImportIssues());
        if (issues.length > 0) {
            if (Number.isInteger(firstIssueSceneIndex)) jumpToScene(firstIssueSceneIndex);
            showToast(`导入完成，发现 ${issues.length} 条提示`, 'warn');
        } else {
            importIssues = [];
            clearBatchIssues();
            showToast('导入完成，未发现问题', 'success');
        }

        // Close modal
        $('#batchModal').style.display = 'none';

        alert(`导入成功：${result.count} 个分镜`);

    } catch (e) {
        alert('导入失败: ' + e.message);
    } finally {
        btnSubmit.disabled = false;
        btnSubmit.textContent = '解析并导入';
    }
}


