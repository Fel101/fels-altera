# Avatars and pictures

A portrait gives a pal, character or companion a face. You can upload one on Home, use a character card's picture,
or have NPC Forge paint one. [Portraits](PORTRAITS.md)

For pictures inside a chat, open a companion with a portrait and set up ComfyUI. Altera turns off picture generation
in a fresh install. The configuration below explains how to switch it on.

## Make a picture in chat

1. Start ComfyUI and open the companion's chat.
2. Ask them for a picture or use the camera button and describe an everyday scene.
3. Wait for the image card. If a picture fails or a check blocks it, the card gives a reason.

Altera labels generated pictures **Imagined image**. Choose **Another** to make a new version of the same scene.
**Saved pictures** in the chat header shows the latest 60 pictures for that companion.

## Picture of us

Use **Picture of us** to imagine an everyday scene with your companion using a photo of yourself. Review the
vision and image services shown before you confirm. Use only your own photo and confirm you're an adult and
agree to send it to those services. The original stays on your device. The services receive a copy and may keep it.

Altera keeps the generated picture. Delete it separately to remove it from Altera's gallery. A new version requires
you to select a reference photo again. [How Altera checks pictures](SAFETY.md#image-checks)

## Living portrait

In **Settings → People & photos**, **Living portrait** lets a portrait blink, move while the companion speaks,
and show expressions that follow their replies. You can use frames from a character card or have NPC Forge make
them. If you replace the portrait in Forge, import the new portrait before using its frames. Use **Check again**
to look for the matching frames.

**Portrait room** puts a scene behind the portrait. Choose still daylight or evening, or follow your device's local
time and seasons. It starts off and is saved in this browser. Portrait animation follows the reduced-motion setting.

## Content rules

Altera's core makes non-sexual pictures of fictional adults. The age check uses a model that can look at images
to estimate how old someone looks.
[Content and image checks](SAFETY.md#image-checks)

## Configuration (`config.yaml > imagegen`)

| Key | Default | Meaning |
|-----|---------|---------|
| `enabled` | false in the starter configuration | Set this to `true` to turn on picture generation. |
| `comfy_url` | `http://127.0.0.1:8188` | Your ComfyUI. |
| `npc_forge_library` | NPC Forge 1.0's `library` folder | Read-only compatibility for API 44. Current Forge uses its character card API. |
| `quality` | `standard` | `draft` 512x704 / `standard` 768x1024 / `high` 1024x1344. |
| `engine` | `auto` | The built-in engine: `auto`, `sensenova` or `moss` (**Picture engine** in Settings, under People & photos). See below. |
| `cfg` | not used | The built-in engines use their own guidance (SenseNova 1, MOSS-Image Edit 4). An older `config.yaml` that sets it still loads. |
| `use_body_reference` | false | Also give the model the avatar's full-body view. See below. |
| `workflows.<level>` | none in the portable starter | A ComfyUI workflow to use instead of the built-in one at that level: a path, or `{path: ..., min_free_ram_gb: N}` for a big model (below). |
| `workflow_fallback` | true | When such a workflow cannot run, make the picture with the built-in engine and log why (`false` = fail with the reason). |
| `age_check.model` | blank | Vision model for the age check; blank = the chat model. |

### The built-in engines: SenseNova U1.6 and MOSS-Image Edit

A level with no workflow uses one of two built-in engines, both Apache-2.0 and both from NPC Forge.

**Which one draws** (`imagegen.engine`, or **Picture engine** in Settings, under People & photos):

- **Automatic** (`auto`, the default) uses SenseNova U1.6 wherever the PC has the RAM for it. On a card smaller than
  24 GB, ComfyUI keeps what doesn't fit on the card in the PC's RAM and moves it across as it needs it. Altera uses
  SenseNova when the RAM it was measured to need there is at most a third of the PC's RAM, and MOSS-Image Edit when
  SenseNova doesn't fit and MOSS needs less. With only one engine's files in ComfyUI, it uses that one, so nobody has to
  download anything new.
- **Best quality: SenseNova U1.6** (`sensenova`) or **Faster, less RAM: MOSS-Image Edit** (`moss`) always uses that one.
  Altera never changes your choice. Settings shows each one's time on your card and names any file ComfyUI is missing.

Measured on 2026-12-07 with NPC Forge's measuring scripts and the same edit graphs: the seconds a picture took after the
first, and the RAM ComfyUI used. The 8 GB MOSS figure is from an RTX 5070 laptop; the rest are a 32 GB Radeon held to each
size.

| Card | SenseNova U1.6 | MOSS-Image Edit |
|------|----------------|-----------------|
| 8 GB | about 49 s, 14.7 GB of RAM | about 70 s, 17.6 GB of RAM |
| 12 GB | about 59 s, 6.1 GB | about 51 s, 5.7 GB |
| 16 GB | about 56 s, 6.2 GB | about 40 s, 5.8 GB |
| 24 GB | fits the card whole (not measured at this size) | about 33 s, 5.6 GB |
| 32 GB | about 23 s, 6.1 GB | about 33 s, 5.6 GB |

A picture expected to take more than 40 s is drawn as usual, and the chat says which engine is drawing it and about how
long it takes. A built-in picture may take up to 15 minutes before Altera gives up: the first one after starting reads the
model from disk.

#### SenseNova U1.6

SenseNova U1.6 is one of NPC Forge 1.2's engines. It needs two files in ComfyUI,
both from [Comfy-Org/SenseNova-U1](https://huggingface.co/Comfy-Org/SenseNova-U1):
`checkpoints/sensenova_u1.6_8b_mot_int8_convrot.safetensors` (the model, its text encoder and its VAE in one file) and
`loras/sensenova_u1.6_8b_mot_8step_lora_bf16.safetensors`. NPC Forge's **Set up ComfyUI** offers them as **Pictures and
edits with SenseNova U1.6**. Settings names any that ComfyUI does not have.

The picture follows the ComfyUI template "SenseNova U1.6: Image Edit": the portrait is the reference, and SenseNova draws,
looks at its own picture and corrects it, up to five passes of 8 steps. The steps and guidance are its 8-step LoRA's, so the
level's `steps` and the `cfg` setting are not used, and **Quality** changes only the size. At guidance 1 the negative prompt
has no effect either (the age rules do not depend on it: they are the text checks, the level check and the vision age check
on every picture). The reference keeps its own shape; only the picture is drawn at the size for the quality.

#### MOSS-Image Edit (from Altera 1.3)

MOSS-Image Edit is NPC Forge 1.4's edit engine. It needs four files from
[Comfy-Org/MOSS-Image](https://huggingface.co/Comfy-Org/MOSS-Image), 13.3 GB in all:
`diffusion_models/moss_image_sft_int8_convrot.safetensors`, `text_encoders/qwen3.5_9b_w4a8_gptq.safetensors`,
`vae/flux2-vae_small.safetensors` and `loras/moss_image_edit_lora_rank_64_bf16.safetensors`. NPC Forge's **Set up
ComfyUI** offers them as **MOSS-Image, the built-in engine: draws and edits**, and ticks them for 8 to 24 GB cards.

The picture follows the ComfyUI template "MOSS-Image: Image Edit": 30 steps at guidance 4, with skip-layer guidance. So the
level's `steps` and the `cfg` setting are not used, and **Quality** changes only the size. At guidance 4 the negative
prompt counts, the age words in it included. As with SenseNova, each reference keeps its own shape.

#### Mage-Flow-Edit

Altera 1.1 and earlier used Mage-Flow-Edit. Microsoft released Mage-Flow for research only, so its licence does not
clear it for anything you publish or sell, and Altera no longer uses it. Its files can stay in ComfyUI or be deleted;
Altera does not read them. A `config.yaml` from an earlier version needs no change.

### Qwen-Image-Edit (`content/workflows/qwen_edit_2511_lightning.json`)

It needs four files in ComfyUI: `diffusion_models/Qwen-Image-Edit-2511-FP8_e4m3fn.safetensors`,
`text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors`, `vae/qwen_image_vae.safetensors` and
`loras/Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors` (verify the downloaded LoRA's license). Altera checks that they are there before
it sends anything, and names the ones that are not. The workflow fixes 4 steps and guidance 1.0 (the Lightning setting), so the
level's `steps` is ignored, and Lightning has no use for the negative prompt (the age rules do not depend on it: they are the
text checks, the level check and the vision age check on every picture).

**Big models run the careful way.** Qwen is a 20 GB model plus a 9 GB text encoder. On a 32 GB GPU with 62 GB of RAM, left loaded
between pictures the RAM crept up until Windows paged and the whole PC froze (it happened twice while this was built, once with
ComfyUI started with `--highvram`, which keeps every model in GPU memory: take that flag out). For a workflow listed with
`min_free_ram_gb`, Altera asks ComfyUI to interrupt and free models before starting, waits for an idle queue and sufficient free RAM,
then asks it to free models again afterward. It watches RAM, GPU memory and time, and attempts to interrupt and free on trouble.
These server-wide requests are best effort: a disconnected server may not receive them, and Altera cannot guarantee that a particular
job has stopped or memory has been freed. Check ComfyUI before retrying. One earlier local run measured about 35 s a picture,
VRAM peaking at 29 GB and free RAM never under 16 GB; your results may differ. Other workflows are watched and receive the same
best-effort interruption/free requests on failure, but are not flushed on successful completion.

## Measured findings

**SenseNova U1.6, the built-in engine from Altera 1.2** (real pictures of a starter character, 768x1024, on a 32 GB AMD GPU):

- **Time and memory.** About 30 s for the first picture, which loads the model, then 18-22 s. Video memory peaked at about
  18.4 GB. Mage-Flow-Edit took about 30 s a picture on the same PC.
- **The face holds.** Hair colour, freckles, face and age matched the portrait in a cafe and on a beach.
- **The reference keeps its shape.** Stretching the square portrait to the picture's 3:4 shape narrowed the face. Cropping
  it gave a close-up instead of the scene, and cropping the tall body view brought its outfit back. Each reference is
  scaled whole to about one megapixel instead.
- **MOSS-Image Edit was tried and not used in 1.2.** It followed the scenes but did not keep the face: the hair came out
  near-white and the person looked older, whatever the reference's shape, the guidance or the negative prompt.

**MOSS-Image Edit, built in from Altera 1.3** (NPC Forge 1.4's graph, with the edit layout its LoRA was trained with; two
characters in a cafe and on a beach, 768x1024, on the same 32 GB GPU, 2026-12-07):

- **Time.** About 32 s a picture, against SenseNova's 25 s on that card.
- **It follows the scene and changes the clothes** as SenseNova does, and a black-haired character kept her hair.
- **It keeps the face and build less closely than SenseNova.** A stocky character came out slimmer on the beach. That is
  why SenseNova stays the default wherever the PC has the RAM for it.

**Mage-Flow-Edit, the built-in engine of Altera 1.1 and earlier** (real pictures, 768x1024, unless it says Qwen):

- **Clothing leaks from the reference unless told not to.** With a plain "the clothing comes from the description", the
  avatar's Old West apron turned up on a beach walk and in a mirror selfie in jeans. "Change the clothing completely: nothing
  the person wears in the reference may appear" removed it in every test scene. Naming the garments to drop made it worse
  (it primed them), and putting them in the negative prompt added nothing.
- **The body view is off by default.** Giving the model the full-body view too brought the apron back, drifted the face a
  little and made a picture take 48-84 s instead of 28 s. The portrait alone kept the face in every scene.
- **Face consistency is good, not perfect.** Same hairstyle, face shape and age across cafe, beach, mirror and window scenes.
  Hands and small details occasionally look off, as with any image model; "Another" re-rolls.
- **Time.** About 28 s a picture once the model is loaded (longer the first time), then the age check: 11-19 s with a small
  vision model.

## Privacy

Altera keeps portraits and pictures in its data folder. Image services receive what they need to make and check the
picture and may keep a copy. [How Altera keeps things safe](SAFETY.md#image-checks)

**Delete all conversations** removes chat pictures and keeps the imported portraits. **Delete**, in their settings on Home or in
**Settings → People & photos**, deletes the companion and their chats, memories, notes and pictures in Altera. If a reply or a picture is in progress, wait for it or stop
it before retrying. The original in NPC Forge stays there.

## Endpoints

| Route | Purpose |
|-------|---------|
| `GET /api/avatars`, `GET /api/avatars/forge` | Imported avatars; characters in NPC Forge's library and whether each can be imported. |
| `POST /api/avatars/import` | `{npc_id, name?, age?}`. `age` is needed for a freeform character with none. |
| `POST /api/avatars/<id>/activate`, `DELETE /api/avatars/<id>` | Switch or remove. |
| `GET /api/avatars/<id>/portrait`, `GET /api/forge/<id>/thumb` | Images (`no-store`). |
| `POST /api/photos` | `{scene, session_id?}`: the camera button; an explicit positive existing session selects that conversation's companion, independent of the globally active picker. 422 with the reason, `blocked`, and `required_level` (null for a hard rule) if a rule blocks it. |
| `GET /api/photos`, `GET /api/photos/<id>`, `GET /api/photos/<id>/image` | List, status (`pending`/`running`/`ready`/`blocked`/`failed`), picture. |
| `POST /api/photos/<id>/reroll`, `DELETE /api/photos/<id>` | Another one; delete. |
| `GET /api/imagegen/status` | ComfyUI reachable? Which built-in engine draws, and how long does it take on this card? Which model does the age check use? |
| `POST /api/imagegen/engine` | `{engine: auto / sensenova / moss}`: the **Picture engine** setting. |

`POST /api/chat/stream` also sends `{"photo": {...}}` events after the text, and `POST /api/chat` returns a `photos` list.

## Files

`core/safety.py` hard rules, `core/adult.py` content policy, `core/photo_tags.py` the tag and the request fallback,
`core/avatars.py` NPC Forge import, `core/photos.py` the picture service, `core/imagegen.py` ComfyUI client and backends,
`core/age_check.py`, `core/companion.py` shared wiring, `core/routes/companion.py`,
`static/js/companion.js`, `static/css/companion.css`. Tests: `test_companion_rules.py`, `test_companion_images.py`,
`test_companion_api.py` (no GPU, model or network needed; they never touch the real database or memory store).
