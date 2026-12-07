# /// script
# requires-python = ">=3.11"
# dependencies = ["torch", "diffusers", "transformers", "accelerate", "safetensors"]
# ///
"""Throwaway spike for #26: can an M5 run SDXL with a TAESD preview per step,
and can we rewind to step K and branch with a new prompt?

    uv run spike.py
Writes out/main_XX.png (preview per step), out/branch_XX.png, and prints timings.
"""

import time
from pathlib import Path

import torch
from diffusers import AutoencoderTiny, StableDiffusionXLImg2ImgPipeline, StableDiffusionXLPipeline

N, K, SIZE = 30, 8, 768
PROMPT = "a red fox standing in a snowy forest, golden hour, photo"
BRANCH_PROMPT = "a red fox standing in a snowy forest, at night under the northern lights, photo"
OUT = Path(__file__).parent / "out"
OUT.mkdir(exist_ok=True)

dev = "mps" if torch.backends.mps.is_available() else "cpu"
t0 = time.time()
pipe = StableDiffusionXLPipeline.from_pretrained(
    "stabilityai/stable-diffusion-xl-base-1.0", torch_dtype=torch.float16, variant="fp16"
).to(dev)
taesd = AutoencoderTiny.from_pretrained("madebyollin/taesdxl", torch_dtype=torch.float16).to(dev)
img2img = StableDiffusionXLImg2ImgPipeline.from_pipe(pipe)
print(f"load {time.time() - t0:.1f}s on {dev}")

cache: dict[int, torch.Tensor] = {}  # steps done -> latents
x0 = {}  # latest predicted clean image; noisy latents preview as static early on


def stash_x0(sched):
    orig = sched.step

    def step(*a, return_dict=True, **kw):
        out = orig(*a, return_dict=True, **kw)
        x0["pred"] = out.pred_original_sample
        return out if return_dict else (out.prev_sample,)

    sched.step = step


stash_x0(pipe.scheduler)
stash_x0(img2img.scheduler)


def preview(latents, path):
    with torch.no_grad():
        img = taesd.decode(latents.to(taesd.dtype)).sample[0]
    img = ((img.clamp(-1, 1) + 1) * 127.5).permute(1, 2, 0).byte().cpu().numpy()
    from PIL import Image

    Image.fromarray(img).save(path)


def recorder(tag, offset=0, store=False):
    last = [time.time()]

    def cb(p, i, t, kw):
        lat = kw["latents"]
        step = offset + i + 1
        if store:
            cache[step] = lat.clone()
        tp = time.time()
        preview(x0["pred"], OUT / f"{tag}_{step:02d}.png")
        print(f"{tag} step {step:2d}  denoise+preview {time.time() - last[0]:.2f}s  (preview {time.time() - tp:.3f}s)")
        last[0] = time.time()
        return kw

    return cb


g = torch.Generator("cpu").manual_seed(1)
t0 = time.time()
pipe(PROMPT, num_inference_steps=N, height=SIZE, width=SIZE, generator=g,
     callback_on_step_end=recorder("main", store=True), output_type="latent")
print(f"main run {time.time() - t0:.1f}s")

# Rewind: continue from cached latents after K steps, new prompt.
t0 = time.time()
img2img(BRANCH_PROMPT, image=cache[K], num_inference_steps=N, denoising_start=K / N,
        callback_on_step_end=recorder("branch", offset=K), output_type="latent")
print(f"branch from step {K}: {time.time() - t0:.1f}s")
