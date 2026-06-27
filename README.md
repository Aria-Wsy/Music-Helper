# Music Helper

As a high school music composition club president, I once led our club to participate in a micro movie (named Sync) soundtrack scoring project. Then I discovered that only a few students had the music composition skills, while other students were completely not able to participate in the production of micro movie. In the end, only me and another club president finished the project. Seeing this, I want to create a tool that can make everyone possess a basic music soundtrack composition skill, so that more people in the community can experience the interesting work of  the movie soundtrack industry. 

Music Helper is a Web SaaS MVP for short-video AI music scoring and MIDI-guided vocal tuning.

It implements the plan as a runnable scaffold:

- Next.js workspace for projects, uploads, cue points, provider selection, and job monitoring.
- FastAPI backend with SQLAlchemy models for Project, Asset, CuePoint, MusicPlan, VocalTuneJob, RenderVersion, AgentRun, and ApiUsage.
- DeepSeek metadata-only router with offline mock mode when `DEEPSEEK_API_KEY` is not configured.
- Provider adapters for ElevenLabs Music, Aimi Sync, AudioShake, Mubert, Stability Audio, and Cyanite.
- Deterministic timeline engine for cue alignment, BPM estimation, section planning, and frame metadata.
- MIDI pitch envelope generation for a future Superpowered or zplane rendering service.
- Celery worker entrypoint for asynchronous media rendering.

## Quick Start

Backend with conda:

```bash
conda env create -f environment.yml
conda activate musclass
uvicorn app.main:app --reload
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

## Docker

```bash
cp .env.example .env
docker compose up --build
```

The backend runs on `http://localhost:8000` and the frontend on `http://localhost:3000`.

## Provider Keys

Set these in `.env` before running production workflows:

- `DEEPSEEK_API_KEY`: agent routing and planning.
- `ELEVENLABS_API_KEY`: primary music generation and video-to-music.
- `AIMI_API_TOKEN`: video-synchronized music plans.
- `AUDIOSHAKE_API_KEY`: stem separation and vocal extraction.
- `MUREKA_API_KEY`: domestic music and instrumental generation.
- `MUBERT_CUSTOMER_ID` and `MUBERT_ACCESS_TOKEN`: fallback background music.
- `STABILITY_API_KEY`: Stable Audio experiments.
- `CYANITE_API_KEY`: BPM, key, mood, genre, and catalog intelligence.

Without keys, the app returns mock provider payloads so product and workflow logic can be tested safely.

## Current Boundaries

The MVP creates plans, manifests, job records, and MIDI pitch envelopes. It does not yet render final tuned vocals because production-quality MIDI-guided vocal tuning requires a licensed DSP SDK such as Superpowered or zplane. The `VocalTuneJob.provider_payload_json` field is the integration point for that internal render service.

## Test

```bash
conda activate musclass
pytest backend/tests
```

## API Shape

Core endpoints:

- `POST /projects`
- `POST /projects/{id}/assets`
- `POST /projects/{id}/cue-points`
- `GET /projects/{id}/timeline`
- `POST /projects/{id}/workflow`
- `GET /projects/{id}/jobs`
- `GET /providers/health`

DeepSeek receives only project metadata, prompt text, cue points, and asset summaries. Raw media stays in storage or goes only to the selected media provider.
