"use client";

import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Clock3,
  Disc3,
  FileAudio2,
  ListMusic,
  Mic2,
  Music2,
  Play,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
  Upload,
  Wand2
} from "lucide-react";
import { ChangeEvent, useEffect, useMemo, useState } from "react";
import {
  apiGet,
  apiPost,
  Asset,
  AutoTuneResult,
  autoTuneAudio,
  CuePoint,
  getApiBase,
  Project,
  ProviderHealth,
  ReferenceTuneResult,
  refreshMusicPlan as refreshMusicPlanApi,
  tuneReferenceAudio,
  uploadAsset
} from "../lib/api";

type ToolMode = "music" | "vocal";

type AudioOutput = {
  format: string;
  url: string;
};

type MusicPlan = {
  id: string;
  status: string;
  created_at: string;
  provider_preference?: string;
  prompt?: string;
  tempo_bpm?: number;
  structure_json?: Record<string, unknown>;
  provider_payload_json?: Record<string, unknown>;
};

type Jobs = {
  music_plans: MusicPlan[];
  vocal_tune_jobs: Record<string, unknown>[];
  render_versions: Record<string, unknown>[];
  agent_runs: Record<string, unknown>[];
};

type Timeline = {
  tempo_bpm: number;
  frame_rate: number;
  sections: {
    name: string;
    duration_ms: number;
    intensity: string;
    start_ms: number;
    end_ms: number;
  }[];
  hit_events: Record<string, unknown>[];
};

const defaultCueText = "0 intro 2\n4000 first_hit 4\n9000 drop 5\n15000 outro 3";

export default function Home() {
  const [mode, setMode] = useState<ToolMode>("music");
  const [projects, setProjects] = useState<Project[]>([]);
  const [providers, setProviders] = useState<ProviderHealth[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [assets, setAssets] = useState<Asset[]>([]);
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [jobs, setJobs] = useState<Jobs | null>(null);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [refreshingPlanId, setRefreshingPlanId] = useState("");

  const [projectDraft, setProjectDraft] = useState({
    title: "短视频卡点配乐",
    brief: "生成干净、有强节奏落点的短视频配乐。",
    target_duration_sec: 30
  });
  const [cueText, setCueText] = useState(defaultCueText);
  const [workflow, setWorkflow] = useState({
    music_prompt: "有冲击力的电子短视频纯音乐，干净鼓点，9 秒强 drop",
    style: "电子 / cinematic",
    mood: "兴奋、明亮",
    instrument: "鼓组、贝斯、合成器",
    key: "C minor",
    correction_style: "natural",
    preferred_music_provider: "mureka",
    force_instrumental: true
  });

  const [referenceFile, setReferenceFile] = useState<File | null>(null);
  const [sourceFile, setSourceFile] = useState<File | null>(null);
  const [autoTuneFile, setAutoTuneFile] = useState<File | null>(null);
  const [autoTuneKey, setAutoTuneKey] = useState("C");
  const [autoTuneScale, setAutoTuneScale] = useState("minor");
  const [autoTuneStyle, setAutoTuneStyle] = useState("hard");
  const [manualShift, setManualShift] = useState("");
  const [tuneResult, setTuneResult] = useState<ReferenceTuneResult | null>(null);
  const [autoTuneResult, setAutoTuneResult] = useState<AutoTuneResult | null>(null);

  const selectedProject = useMemo(
    () => projects.find((project) => project.id === selectedId) || null,
    [projects, selectedId]
  );

  useEffect(() => {
    refreshInitial();
  }, []);

  useEffect(() => {
    if (selectedId) {
      refreshProjectData(selectedId);
    }
  }, [selectedId]);

  async function refreshInitial() {
    try {
      const [projectData, providerData] = await Promise.all([
        apiGet<Project[]>("/projects"),
        apiGet<ProviderHealth[]>("/providers/health")
      ]);
      setProjects(projectData);
      setProviders(providerData);
      if (projectData[0]) {
        setSelectedId(projectData[0].id);
      }
    } catch (currentError) {
      setError(errorMessage(currentError));
    }
  }

  async function refreshProjectData(projectId: string) {
    try {
      const [assetData, timelineData, jobData] = await Promise.all([
        apiGet<Asset[]>(`/projects/${projectId}/assets`),
        apiGet<Timeline>(`/projects/${projectId}/timeline`),
        apiGet<Jobs>(`/projects/${projectId}/jobs`)
      ]);
      setAssets(assetData);
      setTimeline(timelineData);
      setJobs(jobData);
    } catch (currentError) {
      setError(errorMessage(currentError));
    }
  }

  async function createProject() {
    setBusy(true);
    setError("");
    try {
      const project = await apiPost<Project>("/projects", projectDraft);
      setProjects((current) => [project, ...current]);
      setSelectedId(project.id);
    } catch (currentError) {
      setError(errorMessage(currentError));
    } finally {
      setBusy(false);
    }
  }

  async function runMusicWorkflow() {
    setBusy(true);
    setError("");
    try {
      const project = selectedProject || (await apiPost<Project>("/projects", projectDraft));
      if (!selectedProject) {
        setProjects((current) => [project, ...current]);
        setSelectedId(project.id);
      }
      const cues = parseCueText(cueText);
      await apiPost(`/projects/${project.id}/cue-points`, cues);
      const prompt = [
        workflow.music_prompt,
        `风格：${workflow.style}`,
        `情绪：${workflow.mood}`,
        `乐器：${workflow.instrument}`,
        `调性：${workflow.key}`
      ].join("。");
      const response = await apiPost<Record<string, unknown>>(`/projects/${project.id}/workflow`, {
        brief: project.brief || projectDraft.brief,
        music_prompt: prompt,
        correction_style: workflow.correction_style,
        preferred_music_provider: workflow.preferred_music_provider,
        force_instrumental: workflow.force_instrumental,
        cue_points: cues,
        vocal_asset_id: assets.find((asset) => asset.kind === "vocal")?.id || null,
        midi_asset_id: assets.find((asset) => asset.kind === "midi")?.id || null
      });
      setResult(response);
      await refreshProjectData(project.id);
    } catch (currentError) {
      setError(errorMessage(currentError));
    } finally {
      setBusy(false);
    }
  }

  async function saveCues() {
    if (!selectedProject) return;
    setBusy(true);
    setError("");
    try {
      await apiPost(`/projects/${selectedProject.id}/cue-points`, parseCueText(cueText));
      await refreshProjectData(selectedProject.id);
    } catch (currentError) {
      setError(errorMessage(currentError));
    } finally {
      setBusy(false);
    }
  }

  async function handleUpload(kind: string, event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file || !selectedProject) return;
    setBusy(true);
    setError("");
    try {
      await uploadAsset(selectedProject.id, kind, file);
      await refreshProjectData(selectedProject.id);
      event.target.value = "";
    } catch (currentError) {
      setError(errorMessage(currentError));
    } finally {
      setBusy(false);
    }
  }

  async function runReferenceTune() {
    if (!referenceFile || !sourceFile) {
      setError("请先上传参考音频和需要修正的音频。");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const manualValue = manualShift.trim() ? Number(manualShift) : null;
      const response = await tuneReferenceAudio(referenceFile, sourceFile, manualValue);
      setTuneResult(response);
    } catch (currentError) {
      setError(errorMessage(currentError));
    } finally {
      setBusy(false);
    }
  }

  async function runAutoTune() {
    if (!autoTuneFile) {
      setError("请先上传需要 Auto-Tune 的音频。");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const response = await autoTuneAudio(
        autoTuneFile,
        autoTuneKey,
        autoTuneScale,
        autoTuneStyle
      );
      setAutoTuneResult(response);
    } catch (currentError) {
      setError(errorMessage(currentError));
    } finally {
      setBusy(false);
    }
  }

  async function refreshMusicPlanStatus(planId: string) {
    if (!selectedProject) return;
    setRefreshingPlanId(planId);
    setError("");
    try {
      const refreshedPlan = await refreshMusicPlanApi(selectedProject.id, planId);
      setResult(refreshedPlan);
      await refreshProjectData(selectedProject.id);
    } catch (currentError) {
      setError(errorMessage(currentError));
    } finally {
      setRefreshingPlanId("");
    }
  }

  const murekaConfigured = providers.find((provider) => provider.provider === "mureka")?.configured;
  const deepseekConfigured = providers.find((provider) => provider.provider === "deepseek")?.configured;

  return (
    <main className="app-shell">
      <div className="top-pill" />
      <aside className="tool-rail" aria-label="工具切换">
        <button
          className={mode === "music" ? "rail-button active" : "rail-button"}
          onClick={() => setMode("music")}
          title="音乐生成"
        >
          <Music2 size={22} />
        </button>
        <button
          className={mode === "vocal" ? "rail-button active" : "rail-button"}
          onClick={() => setMode("vocal")}
          title="人声处理"
        >
          <Mic2 size={22} />
        </button>
        <span className="rail-label">工具切换</span>
      </aside>

      <section className="studio-shell">
        <header className="studio-header">
          <div>
            <div className="brand-line">
              <span className="brand-badge">Logo/名字</span>
              <span className="status-dot" />
              <span>Musclass Studio</span>
            </div>
            <h1>{mode === "music" ? "音乐生成" : "人声处理"}</h1>
          </div>
          <div className="provider-row">
            <StatusPill label="DeepSeek" ok={Boolean(deepseekConfigured)} />
            <StatusPill label="Mureka" ok={Boolean(murekaConfigured)} />
            <button className="icon-button" onClick={refreshInitial} title="刷新状态">
              <RefreshCw size={18} />
            </button>
          </div>
        </header>

        {error ? <div className="error-banner">{error}</div> : null}

        {mode === "music" ? (
          <MusicWorkspace
            assets={assets}
            busy={busy}
            cueText={cueText}
            jobs={jobs}
            projectDraft={projectDraft}
            projects={projects}
            result={result}
            selectedId={selectedId}
            selectedProject={selectedProject}
            timeline={timeline}
            workflow={workflow}
            onCreateProject={createProject}
            onCueTextChange={setCueText}
            onProjectDraftChange={setProjectDraft}
            onProviderChange={(value) =>
              setWorkflow((current) => ({ ...current, preferred_music_provider: value }))
            }
            onRefreshMusicPlan={refreshMusicPlanStatus}
            onRun={runMusicWorkflow}
            onSaveCues={saveCues}
            onSelectProject={setSelectedId}
            onUpload={handleUpload}
            onWorkflowChange={setWorkflow}
            refreshingPlanId={refreshingPlanId}
          />
        ) : (
          <VocalWorkspace
            autoTuneFile={autoTuneFile}
            autoTuneKey={autoTuneKey}
            autoTuneResult={autoTuneResult}
            autoTuneScale={autoTuneScale}
            autoTuneStyle={autoTuneStyle}
            busy={busy}
            manualShift={manualShift}
            referenceFile={referenceFile}
            sourceFile={sourceFile}
            onAutoTuneFileChange={setAutoTuneFile}
            onAutoTuneKeyChange={setAutoTuneKey}
            onAutoTuneScaleChange={setAutoTuneScale}
            onAutoTuneStyleChange={setAutoTuneStyle}
            tuneResult={tuneResult}
            onManualShiftChange={setManualShift}
            onReferenceFileChange={setReferenceFile}
            onRunAutoTune={runAutoTune}
            onRunTune={runReferenceTune}
            onSourceFileChange={setSourceFile}
          />
        )}
      </section>
    </main>
  );
}

function MusicWorkspace({
  assets,
  busy,
  cueText,
  jobs,
  projectDraft,
  projects,
  result,
  selectedId,
  selectedProject,
  timeline,
  workflow,
  onCreateProject,
  onCueTextChange,
  onProjectDraftChange,
  onProviderChange,
  onRefreshMusicPlan,
  onRun,
  onSaveCues,
  onSelectProject,
  onUpload,
  onWorkflowChange,
  refreshingPlanId
}: {
  assets: Asset[];
  busy: boolean;
  cueText: string;
  jobs: Jobs | null;
  projectDraft: { title: string; brief: string; target_duration_sec: number };
  projects: Project[];
  result: Record<string, unknown> | null;
  selectedId: string;
  selectedProject: Project | null;
  timeline: Timeline | null;
  workflow: {
    music_prompt: string;
    style: string;
    mood: string;
    instrument: string;
    key: string;
    correction_style: string;
    preferred_music_provider: string;
    force_instrumental: boolean;
  };
  onCreateProject: () => void;
  onCueTextChange: (value: string) => void;
  onProjectDraftChange: (value: { title: string; brief: string; target_duration_sec: number }) => void;
  onProviderChange: (value: string) => void;
  onRefreshMusicPlan: (planId: string) => void;
  onRun: () => void;
  onSaveCues: () => void;
  onSelectProject: (value: string) => void;
  onUpload: (kind: string, event: ChangeEvent<HTMLInputElement>) => void;
  onWorkflowChange: (value: typeof workflow) => void;
  refreshingPlanId: string;
}) {
  const cueSummary = summarizeCueText(cueText);
  return (
    <div className="workspace-grid music-grid">
      <section className="control-panel">
        <div className="panel-kicker">
          <Sparkles size={18} />
          <span>输入原本的提示词</span>
        </div>
        <label className="field wide">
          <span>项目名</span>
          <input
            value={projectDraft.title}
            onChange={(event) =>
              onProjectDraftChange({ ...projectDraft, title: event.target.value })
            }
          />
        </label>
        <label className="field wide">
          <span>提示词</span>
          <textarea
            value={workflow.music_prompt}
            onChange={(event) => onWorkflowChange({ ...workflow, music_prompt: event.target.value })}
          />
        </label>

        <div className="pill-grid">
          <label className="field pill-field">
            <span>卡点时间</span>
            <textarea value={cueText} onChange={(event) => onCueTextChange(event.target.value)} />
          </label>
          <label className="field pill-field">
            <span>风格</span>
            <input
              value={workflow.style}
              onChange={(event) => onWorkflowChange({ ...workflow, style: event.target.value })}
            />
          </label>
          <label className="field pill-field">
            <span>情绪</span>
            <input
              value={workflow.mood}
              onChange={(event) => onWorkflowChange({ ...workflow, mood: event.target.value })}
            />
          </label>
          <label className="field pill-field">
            <span>乐器类别</span>
            <input
              value={workflow.instrument}
              onChange={(event) => onWorkflowChange({ ...workflow, instrument: event.target.value })}
            />
          </label>
          <label className="field pill-field">
            <span>调性</span>
            <input
              value={workflow.key}
              onChange={(event) => onWorkflowChange({ ...workflow, key: event.target.value })}
            />
          </label>
          <label className="field pill-field">
            <span>Provider</span>
            <select
              value={workflow.preferred_music_provider}
              onChange={(event) => onProviderChange(event.target.value)}
            >
              <option value="mureka">Mureka</option>
              <option value="elevenlabs">ElevenLabs</option>
              <option value="aimi">Aimi Sync</option>
              <option value="mubert">Mubert</option>
              <option value="stability">Stable Audio</option>
            </select>
          </label>
        </div>

        <div className="action-row">
          <button className="primary-action" disabled={busy} onClick={onRun}>
            <Play size={18} />
            生成音乐
          </button>
          <button className="secondary-action" disabled={busy} onClick={onSaveCues}>
            <Clock3 size={18} />
            保存卡点
          </button>
          <button className="secondary-action" disabled={busy} onClick={onCreateProject}>
            <Wand2 size={18} />
            新建项目
          </button>
        </div>

        <div className="processed-prompt">
          <span>处理后的提示词</span>
          <p>
            {workflow.music_prompt}。风格：{workflow.style}。情绪：{workflow.mood}。乐器：
            {workflow.instrument}。调性：{workflow.key}。卡点：{cueSummary}。
          </p>
        </div>
      </section>

      <section className="result-panel">
        <div className="panel-kicker">
          <Disc3 size={18} />
          <span>生成音乐区域</span>
        </div>
        <div className="music-list">
          {(jobs?.music_plans || []).slice(0, 3).map((plan, index) => (
            <MusicPlanCard
              busy={busy}
              index={index}
              key={plan.id}
              plan={plan}
              refreshing={refreshingPlanId === plan.id}
              onRefresh={onRefreshMusicPlan}
            />
          ))}
          {!(jobs?.music_plans || []).length ? (
            <div className="empty-state">
              <ListMusic size={42} />
              <span>还没有生成结果</span>
            </div>
          ) : null}
        </div>
        <TimelineView timeline={timeline} />
        <AssetDownloads assets={assets} selectedProject={selectedProject} />
        <ProjectStrip
          assets={assets}
          projects={projects}
          selectedId={selectedId}
          selectedProject={selectedProject}
          onSelectProject={onSelectProject}
          onUpload={onUpload}
        />
        <pre className="json-output">{JSON.stringify(result, null, 2)}</pre>
      </section>
    </div>
  );
}

function MusicPlanCard({
  busy,
  index,
  plan,
  refreshing,
  onRefresh
}: {
  busy: boolean;
  index: number;
  plan: MusicPlan;
  refreshing: boolean;
  onRefresh: (planId: string) => void;
}) {
  const payload = plan.provider_payload_json || {};
  const taskId = getMurekaTaskId(payload);
  const audioOutputs = getAudioOutputs(payload);
  const primaryAudio = audioOutputs[0];
  const canRefresh = plan.provider_preference === "mureka" && Boolean(taskId);

  return (
    <div className="music-row">
      <div className="music-index">音乐{index + 1}</div>
      <div className="music-content">
        <div className="music-title-row">
          <strong>{plan.provider_preference || "provider"}</strong>
          <span className={`job-status ${plan.status}`}>{plan.status}</span>
        </div>
        {taskId ? <span className="task-id">Task {taskId}</span> : null}
        {plan.prompt ? <p>{plan.prompt}</p> : null}
        {primaryAudio ? <audio className="player compact" controls src={primaryAudio.url} /> : null}
        {audioOutputs.length ? (
          <div className="music-links">
            {audioOutputs.slice(0, 3).map((output) => (
              <a href={output.url} key={`${output.format}-${output.url}`} rel="noreferrer" target="_blank">
                {output.format.toUpperCase()}
              </a>
            ))}
          </div>
        ) : null}
      </div>
      <button
        className="select-box"
        disabled={busy || refreshing || !canRefresh}
        onClick={() => onRefresh(plan.id)}
        title={canRefresh ? "刷新 Mureka 结果" : "等待任务 ID"}
      >
        {plan.status === "completed" ? (
          <CheckCircle2 size={16} />
        ) : (
          <RefreshCw className={refreshing ? "spin" : ""} size={16} />
        )}
      </button>
    </div>
  );
}

function VocalWorkspace({
  autoTuneFile,
  autoTuneKey,
  autoTuneResult,
  autoTuneScale,
  autoTuneStyle,
  busy,
  manualShift,
  referenceFile,
  sourceFile,
  tuneResult,
  onAutoTuneFileChange,
  onAutoTuneKeyChange,
  onAutoTuneScaleChange,
  onAutoTuneStyleChange,
  onManualShiftChange,
  onReferenceFileChange,
  onRunAutoTune,
  onRunTune,
  onSourceFileChange
}: {
  autoTuneFile: File | null;
  autoTuneKey: string;
  autoTuneResult: AutoTuneResult | null;
  autoTuneScale: string;
  autoTuneStyle: string;
  busy: boolean;
  manualShift: string;
  referenceFile: File | null;
  sourceFile: File | null;
  tuneResult: ReferenceTuneResult | null;
  onAutoTuneFileChange: (value: File | null) => void;
  onAutoTuneKeyChange: (value: string) => void;
  onAutoTuneScaleChange: (value: string) => void;
  onAutoTuneStyleChange: (value: string) => void;
  onManualShiftChange: (value: string) => void;
  onReferenceFileChange: (value: File | null) => void;
  onRunAutoTune: () => void;
  onRunTune: () => void;
  onSourceFileChange: (value: File | null) => void;
}) {
  const tunedUrl = tuneResult ? `${getApiBase()}${tuneResult.tuned_m4a_url}` : "";
  const autoTuneUrl = autoTuneResult ? `${getApiBase()}${autoTuneResult.tuned_m4a_url}` : "";
  return (
    <div className="workspace-grid vocal-grid">
      <section className="control-panel vocal-control">
        <div className="panel-kicker">
          <SlidersHorizontal size={18} />
          <span>Auto-Tune</span>
        </div>
        <div className="upload-stack">
          <AudioPicker label="需要硬修的人声/音频" file={autoTuneFile} onChange={onAutoTuneFileChange} />
        </div>
        <div className="auto-grid">
          <label className="field">
            <span>调性</span>
            <select value={autoTuneKey} onChange={(event) => onAutoTuneKeyChange(event.target.value)}>
              {["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"].map((key) => (
                <option key={key} value={key}>{key}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>音阶</span>
            <select value={autoTuneScale} onChange={(event) => onAutoTuneScaleChange(event.target.value)}>
              <option value="minor">Minor</option>
              <option value="major">Major</option>
              <option value="chromatic">Chromatic</option>
              <option value="minor_pentatonic">Minor pentatonic</option>
              <option value="major_pentatonic">Major pentatonic</option>
            </select>
          </label>
          <label className="field">
            <span>强度</span>
            <select value={autoTuneStyle} onChange={(event) => onAutoTuneStyleChange(event.target.value)}>
              <option value="hard">Hard</option>
              <option value="medium">Medium</option>
              <option value="soft">Soft</option>
            </select>
          </label>
        </div>
        <button
          className="primary-action full"
          disabled={busy || !autoTuneFile}
          onClick={onRunAutoTune}
        >
          <Activity size={18} />
          开始 Auto-Tune
        </button>

        <div className="panel-kicker stacked">
          <Upload size={18} />
          <span>参考修音</span>
        </div>
        <div className="upload-stack">
          <AudioPicker label="参考音频：准" file={referenceFile} onChange={onReferenceFileChange} />
          <AudioPicker label="需要修正：不准" file={sourceFile} onChange={onSourceFileChange} />
        </div>
        <label className="field wide">
          <span>手动半音偏移（可空）</span>
          <input
            inputMode="decimal"
            placeholder="留空则自动估计"
            value={manualShift}
            onChange={(event) => onManualShiftChange(event.target.value)}
          />
        </label>
        <button
          className="primary-action full"
          disabled={busy || !referenceFile || !sourceFile}
          onClick={onRunTune}
        >
          <Activity size={18} />
          开始参考修音
        </button>
        <div className="audio-info">
          <span>audio information</span>
          {autoTuneResult ? (
            <dl>
              <dt>调性</dt>
              <dd>{autoTuneResult.key} {autoTuneResult.scale}</dd>
              <dt>强度</dt>
              <dd>{autoTuneResult.style}</dd>
              <dt>时长</dt>
              <dd>{autoTuneResult.output_duration_seconds.toFixed(2)}s</dd>
            </dl>
          ) : tuneResult ? (
            <dl>
              <dt>时长</dt>
              <dd>{tuneResult.output_duration_seconds.toFixed(2)}s</dd>
              <dt>速度</dt>
              <dd>{tuneResult.tempo_factor.toFixed(4)}</dd>
              <dt>移调</dt>
              <dd>{tuneResult.pitch_shift_semitones.toFixed(2)} st</dd>
            </dl>
          ) : (
            <p>Auto-Tune 会把音高吸附到指定调式；参考修音则尝试贴近参考音频。</p>
          )}
        </div>
      </section>

      <section className="result-panel vocal-result">
        {autoTuneResult ? (
          <>
            <div className="panel-kicker">
              <Activity size={18} />
              <span>Auto-Tune 结果</span>
            </div>
            <div className="result-summary">
              <MetricCard label="Key" value={`${autoTuneResult.key} ${autoTuneResult.scale}`} />
              <MetricCard label="Style" value={autoTuneResult.style} />
              <MetricCard label="Strength" value={autoTuneResult.strength.toFixed(2)} />
            </div>
            <audio className="player" controls src={autoTuneUrl} />
            <a className="download-link" href={autoTuneUrl}>
              下载 Auto-Tune 音频
            </a>
            <AutoTuneMetricsPanel result={autoTuneResult} />
          </>
        ) : tuneResult ? (
          <>
            <div className="panel-kicker">
              <Activity size={18} />
              <span>修音结果</span>
            </div>
            <div className="result-summary">
              <MetricCard label="Tempo" value={tuneResult.tempo_factor.toFixed(4)} />
              <MetricCard label="Pitch" value={`${tuneResult.pitch_shift_semitones.toFixed(2)} st`} />
              <MetricCard label="Duration" value={`${tuneResult.output_duration_seconds.toFixed(2)}s`} />
            </div>
            <audio className="player" controls src={tunedUrl} />
            <a className="download-link" href={tunedUrl}>
              下载修正音频
            </a>
            <MetricsPanel result={tuneResult} />
          </>
        ) : (
          <div className="empty-result">
            <Mic2 size={64} />
            <span>右侧区域会显示修音后的音频、下载链接和对齐指标。</span>
          </div>
        )}
      </section>
    </div>
  );
}

function StatusPill({ label, ok }: { label: string; ok: boolean }) {
  return (
    <span className={ok ? "status-pill ok" : "status-pill warn"}>
      {ok ? <CheckCircle2 size={15} /> : <AlertCircle size={15} />}
      {label}
    </span>
  );
}

function AudioPicker({
  label,
  file,
  onChange
}: {
  label: string;
  file: File | null;
  onChange: (value: File | null) => void;
}) {
  return (
    <label className="audio-picker">
      <FileAudio2 size={20} />
      <span>{file ? file.name : label}</span>
      <input
        accept="audio/*,.m4a,.wav,.mp3"
        hidden
        type="file"
        onChange={(event) => onChange(event.target.files?.[0] || null)}
      />
    </label>
  );
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="metric-card">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function MetricsPanel({ result }: { result: ReferenceTuneResult }) {
  const before = result.metrics.before as Record<string, number | null> | undefined;
  const after = result.metrics.after as Record<string, number | null> | undefined;
  return (
    <div className="metrics-panel">
      <div>
        <span>修正前中位音差</span>
        <strong>{formatCents(before?.median_abs_cents)}</strong>
      </div>
      <div>
        <span>修正后中位音差</span>
        <strong>{formatCents(after?.median_abs_cents)}</strong>
      </div>
      <pre>{JSON.stringify(result.metrics, null, 2)}</pre>
    </div>
  );
}

function AutoTuneMetricsPanel({ result }: { result: AutoTuneResult }) {
  const before = result.metrics.before as Record<string, number | null> | undefined;
  const after = result.metrics.after as Record<string, number | null> | undefined;
  return (
    <div className="metrics-panel">
      <div>
        <span>吸附前音阶偏差</span>
        <strong>{formatCents(before?.median_abs_cents_to_scale)}</strong>
      </div>
      <div>
        <span>吸附后音阶偏差</span>
        <strong>{formatCents(after?.median_abs_cents_to_scale)}</strong>
      </div>
      <pre>{JSON.stringify(result.metrics, null, 2)}</pre>
    </div>
  );
}

function AssetDownloads({
  assets,
  selectedProject
}: {
  assets: Asset[];
  selectedProject: Project | null;
}) {
  const downloadable = assets.filter((asset) =>
    ["final_mix", "generated_music"].includes(asset.kind)
  );
  if (!selectedProject || !downloadable.length) return null;

  return (
    <div className="download-panel">
      <span>下载结果</span>
      {downloadable.map((asset) => (
        <a
          className={asset.kind === "final_mix" ? "download-link primary-download" : "download-link"}
          href={`${getApiBase()}/projects/${selectedProject.id}/assets/${asset.id}/download`}
          key={asset.id}
          rel="noreferrer"
          target="_blank"
        >
          {asset.kind === "final_mix" ? "卡点版" : "Mureka 原始版"} · {asset.filename}
        </a>
      ))}
    </div>
  );
}

function ProjectStrip({
  assets,
  projects,
  selectedId,
  selectedProject,
  onSelectProject,
  onUpload
}: {
  assets: Asset[];
  projects: Project[];
  selectedId: string;
  selectedProject: Project | null;
  onSelectProject: (value: string) => void;
  onUpload: (kind: string, event: ChangeEvent<HTMLInputElement>) => void;
}) {
  return (
    <div className="project-strip">
      <div className="project-tabs">
        {projects.slice(0, 4).map((project) => (
          <button
            className={project.id === selectedId ? "project-tab active" : "project-tab"}
            key={project.id}
            onClick={() => onSelectProject(project.id)}
          >
            {project.title}
          </button>
        ))}
      </div>
      <div className="upload-row">
        <UploadButton disabled={!selectedProject} label="Video" kind="video" onUpload={onUpload} />
        <UploadButton disabled={!selectedProject} label="Vocal" kind="vocal" onUpload={onUpload} />
        <UploadButton disabled={!selectedProject} label="MIDI" kind="midi" onUpload={onUpload} />
      </div>
      <div className="asset-tags">
        {assets.slice(0, 4).map((asset) => (
          <span key={asset.id}>{asset.kind}: {asset.filename}</span>
        ))}
      </div>
    </div>
  );
}

function UploadButton({
  disabled,
  label,
  kind,
  onUpload
}: {
  disabled: boolean;
  label: string;
  kind: string;
  onUpload: (kind: string, event: ChangeEvent<HTMLInputElement>) => void;
}) {
  return (
    <label className={disabled ? "mini-upload disabled" : "mini-upload"}>
      <Upload size={15} />
      {label}
      <input
        accept={kind === "midi" ? ".mid,.midi" : "audio/*,video/*"}
        disabled={disabled}
        hidden
        type="file"
        onChange={(event) => onUpload(kind, event)}
      />
    </label>
  );
}

function TimelineView({ timeline }: { timeline: Timeline | null }) {
  if (!timeline) {
    return (
      <div className="timeline-box empty">
        <Clock3 size={24} />
        <span>等待卡点计划</span>
      </div>
    );
  }
  const total = timeline.sections.reduce((sum, section) => sum + section.duration_ms, 0) || 1;
  return (
    <div className="timeline-box">
      <div className="timeline-track">
        {timeline.sections.map((section) => (
          <span
            className={`timeline-segment ${section.intensity}`}
            key={`${section.start_ms}-${section.name}`}
            style={{ flexBasis: `${(section.duration_ms / total) * 100}%` }}
            title={`${section.start_ms}ms - ${section.end_ms}ms`}
          >
            {section.name}
          </span>
        ))}
      </div>
      <div className="timeline-meta">
        <span>{timeline.tempo_bpm} BPM</span>
        <span>{timeline.frame_rate} fps</span>
        <span>{timeline.hit_events.length} hits</span>
      </div>
    </div>
  );
}

function parseCueText(text: string): CuePoint[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const [timeValue, label = "hit", weightValue = "3"] = line.split(/\s+/);
      const numericTime = Number(timeValue);
      const timestampMs = numericTime < 1000 ? Math.round(numericTime * 1000) : Math.round(numericTime);
      return {
        timestamp_ms: Number.isFinite(timestampMs) ? Math.max(0, timestampMs) : 0,
        label,
        weight: Math.max(1, Math.min(5, Number(weightValue) || 3))
      };
    });
}

function summarizeCueText(text: string): string {
  const cues = parseCueText(text);
  if (!cues.length) return "未设置";
  return cues
    .slice(0, 8)
    .map((cue) => `${(cue.timestamp_ms / 1000).toFixed(2)}s ${cue.label}(${cue.weight})`)
    .join(" / ");
}

function formatCents(value: number | null | undefined) {
  return typeof value === "number" ? `${value.toFixed(1)} cents` : "n/a";
}

function getMurekaTaskId(payload: Record<string, unknown>): string {
  const direct = payload.id || payload.task_id || payload.taskId;
  if (typeof direct === "string" || typeof direct === "number") {
    return String(direct);
  }
  for (const key of ["data", "result", "task", "last_query"]) {
    const nested = payload[key];
    if (isRecord(nested)) {
      const nestedId = getMurekaTaskId(nested);
      if (nestedId) return nestedId;
    }
  }
  return "";
}

function getAudioOutputs(payload: Record<string, unknown>): AudioOutput[] {
  const fromBackend = payload.audio_outputs;
  if (Array.isArray(fromBackend)) {
    return fromBackend.filter(isAudioOutput);
  }

  const outputs: AudioOutput[] = [];
  const seen = new Set<string>();

  function visit(value: unknown, keyHint = "") {
    if (Array.isArray(value)) {
      value.forEach((item) => visit(item, keyHint));
      return;
    }
    if (isRecord(value)) {
      Object.entries(value).forEach(([key, nested]) => visit(nested, key));
      return;
    }
    if (typeof value !== "string" || !value.startsWith("http") || seen.has(value)) {
      return;
    }
    const key = keyHint.toLowerCase();
    const normalizedUrl = value.toLowerCase().split("?", 1)[0];
    const isAudio =
      ["url", "audio_url", "mp3_url", "wav_url", "flac_url", "stream_url"].includes(key) ||
      ["audio", "music", "mp3", "wav", "flac", "stream"].some((token) => key.includes(token)) ||
      [".mp3", ".wav", ".flac", ".m4a"].some((suffix) => normalizedUrl.endsWith(suffix));
    if (!isAudio) return;

    seen.add(value);
    outputs.push({ format: guessAudioFormat(key, value), url: value });
  }

  visit(payload);
  return outputs;
}

function guessAudioFormat(key: string, url: string): string {
  const lower = `${key} ${url}`.toLowerCase();
  if (lower.includes("wav")) return "wav";
  if (lower.includes("flac")) return "flac";
  if (lower.includes("m4a")) return "m4a";
  return "mp3";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isAudioOutput(value: unknown): value is AudioOutput {
  return isRecord(value) && typeof value.format === "string" && typeof value.url === "string";
}

function errorMessage(currentError: unknown): string {
  return currentError instanceof Error ? currentError.message : "Unexpected error";
}
