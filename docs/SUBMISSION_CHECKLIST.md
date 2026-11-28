# Hackathon submission compliance checklist

Status date: 28 November 2026 (IST). Items marked **team action** require the submission owner.

## Product and evidence

- [x] Working voice-first file automation interface; not a chatbot.
- [x] Actual PDF, DOCX, TXT, screenshot OCR and photograph-semantic retrieval.
- [x] Sarvam Saaras v4 optional integration with explicit consent.
- [x] Faster Whisper key-free local fallback.
- [x] Exact one-time confirmation for modifications, filesystem journal and undo.
- [x] Synthetic demo workspace clearly separated from personal folders.
- [x] Consolidated release regression: 27 passed, 0 failed.
- [x] Browser flow verified at 1440x900, 1280x720 and 390x844.
- [x] Actual metrics and limitations documented without invented results.

## Reproducibility and security

- [x] Root Dockerfile and docker-compose.yml expose port 3000 and define a health check.
- [x] Default startup requires no .env and no API key.
- [x] Container runtime is non-root; no privileged mode, Docker socket or host folder mount.
- [x] Private toolkit, local ledger, data, model cache, credentials and personal files excluded.
- [x] Cloud audio is opt-in; local mode cannot call cloud STT.
- [ ] Docker build/start/health verified by GitHub Actions after the release push.
- [ ] **Team action:** verify the public repository is accessible while logged out.

## Required submission artifacts

- [x] Public product README with setup, architecture, features, privacy and limitations.
- [x] Text-readable six-page pitch PDF with verified metrics.
- [x] Three-minute demonstration script.
- [x] Public-safe synthetic UI screenshots.
- [ ] **Team action:** record genuine real-microphone video, keep duration at or below three minutes.
- [ ] **Team action:** upload the video to YouTube as public or unlisted and verify logged-out playback.
- [ ] **Team action:** enter the final YouTube URL and pitch PDF in the organizer dashboard.

## Hosted demo

- [ ] Public HTTPS URL deployed from the verified commit.
- [ ] Logged-out page, microphone permission, retrieval, confirmation, actual move and undo verified.
- [ ] Cross-session synthetic workspace isolation verified on the deployed origin.
- [ ] If hosting asks for billing or account credentials, stop and have the owner complete the shortest provider setup; do not start paid service automatically.

## Claims to avoid

- [x] Do not call this an official Wispr integration or partnership.
- [x] Do not claim arbitrary desktop filesystem access from the browser demo.
- [x] Do not claim human Kannada speech is verified.
- [x] Do not claim consistent sub-three-second voice latency on this hardware.
- [x] Do not claim Docker CI, public hosting or Sarvam live results until their checks actually pass.

## Final owner check

- [ ] **Team action:** compare the current organizer dashboard brief/rubric with this build.
- [ ] **Team action:** confirm the one-submission rule and deadline.
- [ ] **Team action:** submit only after repository, video, PDF and any public link open in a logged-out browser.
