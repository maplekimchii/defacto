# Scrubber (hackathon idea #26): design

Date: 2026-12-07. Showcase: Monday 2026-12-14. Builder: Sean, solo. Key contact: Tovi Grossman.
Working name "Scrubber" is Claude's call.

## Intent and why

Idea #26 on the AXL hackathon list: high-quality image generation is slow, and users must wait for the whole image before knowing whether it matches their intent. The idea asks for a fast rough preview that becomes the final image, with the user able to step in before the expensive stages finish.

The linked starting point is Tovi's own CHI 2012 paper, Swift (Matejka, Grossman, Fitzmaurice), which lets people scrub a slow-loading video at low resolution before the full stream arrives. Scrubber applies that idea to diffusion: the denoising steps become a timeline the user can scrub, rewind and branch from.

Prior work already shows intermediate previews and mid-generation prompt changes: PromptPaint (UIST 2023) changes the prompt going forward; DiffusionBrowser (arXiv 2025) previews any step. Scrubber's angle is rewinding to any earlier step and branching from it, keeping a tree of variations, and measuring the time saved, as Swift did.

This is one of two candidates (the other is #17, Facts First). Sean will pick one to commit to after reading both designs.

## Goals

1. From the first denoising step, the user sees a preview of the final image, updating every step.
2. A timeline under the image lets the user scrub through every step generated so far, instantly.
3. The user can pick any earlier step, change the prompt, and continue from there. The new run is a branch; the original stays. Branches show as a tree.
4. A small study (4–5 people) measures time to an image the user accepts, compared with plain prompt-and-wait on the same model.

## Non-goals

Different controls for each stage (dragging objects early, colour mid-way, painting detail late): a stretch goal only. Inpainting. Multiple users at once. Accounts. Saving sessions after the server stops. Video.

## Anti-goals

- Something that reads as ComfyUI's live preview with a nicer skin.
- Scrubbing that lags. Scrubbing must feel like dragging a video slider.
- Claiming novelty over PromptPaint or DiffusionBrowser.

## Constraints

- One week, one builder.
- GPU: Sean's Mac is too slow (measured about 60 s per SDXL step at 768px, under heavy memory pressure). AXL GCP has no billing account Sean can use. Plan: Modal's free tier, with a GCP project as a fallback if Tovi provides one.
- Model must take many steps (SDXL base, about 30). One-step turbo models leave nothing to scrub.

## Current state (spike, 2026-12-07)

- `hackathon/scrubber/spike.py`: SDXL base plus TAESD (a tiny decoder) on the predicted clean image at each step. Previews work: by step 8 of 30 the composition and subject are clear.
- Branching (continue from step K's latents with a new prompt via `denoising_start = K/N`) is written but not yet run. This is the top technical risk.

## Approaches

**A. Scrub, rewind and branch (proposed).** Described in this document.

**B. Fast-then-slow cascade.** A fast model makes rough options while you type; the chosen one is refined by a slow model. Easy, but Krea and SDXL-Turbo demos already do it.

**C. A different control at each stage.** The most novel, but moving content inside a half-formed image is unreliable. Too risky as the core for a week; kept as a stretch on top of A.

Proposed: A. Sean has not picked yet.

## How it behaves

```
┌───────────────────────────────────────┐
│            [image forming]            │
│                                       │
├───────────────────────────────────────┤
│ ●──●──●──●──◆──○──○──○──○──○     ▶ ❚❚ │  ← steps; ◆ = shown
│          └──●──●──●── night           │  ← branch from step 4
│ prompt: [ red fox in snow, dusk     ] │
│ [Generate]          [Branch from ◆]   │
└───────────────────────────────────────┘
```

1. The user types a prompt and presses Generate. The image appears blurry within about a second and sharpens step by step. The timeline fills with dots.
2. Dragging along the timeline shows any step already generated, with no wait.
3. With an earlier step selected, the user edits the prompt and presses "Branch from here". A new row starts at that step and fills as it generates. Branching early changes more (layout can shift); branching late keeps layout and changes detail.
4. Clicking any dot in any row shows that image. The user can branch from a branch.
5. A Stop button cancels the current run on the server. Stopping a run that is going the wrong way early is part of the time saving.
6. Study mode: the same page with the timeline and branching hidden. The image still forms step by step, but every change is a full regeneration from step 0. Used as the baseline. (Claude's call: keeping the live preview in the baseline isolates rewind and branch, which is Scrubber's contribution; previews alone are prior work.)
7. "Accept" is only available on a finished run (all N steps, full VAE decode), in both modes, so both are judged on the same image quality. (Claude's call.)

## How it is built

- **GPU server (Modal).** One class holds SDXL base and TAESD on a GPU (H100 or L4). Endpoints:
  - `POST /generate {prompt, seed}`: runs N steps and streams each step's preview (JPEG) to the browser as it is made, over server-sent events. Keeps each step's latents in memory, keyed by node id.
  - `POST /branch {node_id, step, prompt}`: continues from the cached latents at that step with the new prompt, streaming the same way.
  - One container only, kept warm during sessions, so the latent cache lives in one place.
- **Branching.** First try SDXL img2img with `denoising_start = K/N` from the cached latents (the documented base-to-refiner pattern). If its step alignment is off, write a short custom loop that sets the scheduler's timesteps and starts at index K.
- **Frontend.** One static HTML/JS page. Every preview received is kept in the browser, so scrubbing never touches the server.
- **Study.** A target description per task; log time and number of generations from first prompt to "accept" in both modes. Results as a small chart for the showcase. Participants: 4–5 fellow hackathon students at Sean's laptop, Thursday or Friday, half starting with each mode. The live demo comes first: if branching is late, the study is cut and the showcase uses the demo alone. (Claude's calls.)
- **Starting a branch while a run is going** cancels that run. (Claude's call.)

## Risks

- Branching may not hold the layout as hoped, or early branches may look broken. This is tested first, on day 1 of the build.
- Modal cold start (loading SDXL) takes tens of seconds; keep the container warm before the demo.
- Modal free credits: monitor spend; a GPU left running burns credits.
- Five people is a demo study, not a research result; present it that way.

## Left to the builder

Visual design, exact resolution and step count, preview frequency (every step or every other), GPU type, JPEG quality, study task wording, the tree's layout.
