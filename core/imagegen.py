"""
Altera — ComfyUI client and image backends (stdlib only).

The client and the SenseNova U1.6 edit graph are ported from NPC Forge (npcgen/comfy.py) so that Altera has no import dependency on
that project. Pictures are edits of an avatar's reference images (its NPC Forge portrait and, when it has one, its
full-body view), so a picture keeps the avatar's face.

A backend turns (reference images, prompt, negative prompt, seed, size) into PNG bytes:

  BuiltInBackend    the built-in engine: SenseNova U1.6 or MOSS-Image Edit, as imagegen.engine in config.yaml says. "auto"
                    (the default) picks SenseNova wherever the PC has the RAM for it beside its graphics card (see
                    choose_engine), so nobody downloads anything new for it.
  SenseNovaBackend  the SenseNova U1.6 edit graph (Apache-2.0). Altera 1.1 and earlier used Mage-Flow-Edit;
                    it went because Microsoft released Mage-Flow for research only.
  MossEditBackend   the MOSS-Image Edit graph (Apache-2.0), ported from NPC Forge 1.4 (npcgen/comfy.py edit_graph): faster,
                    and a little lighter on the PC's RAM, beside a 12 to 24 GB card.
  WorkflowBackend   any ComfyUI workflow saved in API format, with {{prompt}} {{negative}} {{seed}} {{width}} {{height}}
                    {{steps}} {{reference}} {{reference_2}} placeholders. Point a level at one in config.yaml
                    (imagegen.workflows) to use a different checkpoint for that level. A workflow for a BIG model (Qwen-Image-Edit
                    is 20 GB plus a 9 GB text encoder) is listed with `min_free_ram_gb`, which makes it run the careful way:
                    see run_guarded.
"""
import copy
import http.client
import json
import logging
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

LOGGER = logging.getLogger(__name__)

# The ComfyUI files of SenseNova U1.6, both from https://huggingface.co/Comfy-Org/SenseNova-U1 (the same ones NPC Forge's
# Set up ComfyUI pins): one checkpoint holds the model, its text encoder and its VAE, and the LoRA draws a pass in 8 steps.
DEFAULT_MODELS = {
    "checkpoint": "sensenova_u1.6_8b_mot_int8_convrot.safetensors",
    "lora": "sensenova_u1.6_8b_mot_8step_lora_bf16.safetensors",
}
MODEL_FOLDERS = (("checkpoints", "checkpoint"), ("loras", "lora"))
# SenseNova U1.6 draws, reads its own picture and corrects it: up to this many passes of 8 steps (the 8-step LoRA), at
# guidance 1, where the negative branch has no effect. The steps and guidance are the LoRA's, not a quality setting's.
SENSENOVA_PASSES = 5
SENSENOVA_STEPS = 8
SENSENOVA_CFG = 1.0
SENSENOVA_MAX_REFERENCES = 4    # Altera sends one or two (a portrait, a body view or a photo); the node takes more

# MOSS-Image Edit: one 5B checkpoint with its edit LoRA, a Qwen3.5-9B text encoder and the FLUX.2 small VAE, from
# https://huggingface.co/Comfy-Org/MOSS-Image (the files NPC Forge's Set up ComfyUI ticks for 8 to 24 GB cards). The graph and
# its settings are the ComfyUI template "MOSS-Image: Image Edit", as NPC Forge transcribes it.
MOSS_MODELS = {
    "moss_unet": "moss_image_sft_int8_convrot.safetensors",
    "moss_clip": "qwen3.5_9b_w4a8_gptq.safetensors",
    "moss_vae": "flux2-vae_small.safetensors",
    "moss_lora": "moss_image_edit_lora_rank_64_bf16.safetensors",
}
DEFAULT_MODELS = {**DEFAULT_MODELS, **MOSS_MODELS}     # Comfy.models names both engines' files
MOSS_STEPS = 30
MOSS_CFG = 4.0                  # a real guidance scale: unlike SenseNova's, MOSS's negative prompt is used
MOSS_EDIT_FORMAT = "Moss-Image-Edit"   # the layout the edit LoRA was trained with; any other value drifts the face
MOSS_SLG_LAYERS = "22"                 # skip-layer guidance on the negative branch, the layer the template ships
MOSS_MAX_REFERENCES = 4

# ---- the built-in engines and the card they run on -------------------------------------------------------------------
ENGINES = ("sensenova", "moss")
ENGINE_NAMES = {"sensenova": "SenseNova U1.6", "moss": "MOSS-Image Edit"}
ENGINE_SETTINGS = ("auto",) + ENGINES
ENGINE_FILES = {
    "sensenova": (("checkpoints", "checkpoint"), ("loras", "lora")),
    "moss": (("diffusion_models", "moss_unet"), ("text_encoders", "moss_clip"), ("vae", "moss_vae"), ("loras", "moss_lora")),
}
# Measured 2026-12-07 with NPC Forge's measuring scripts and the same two edit graphs (Forge's expressions), on the dev PC's
# 32 GB Radeon held to each card size, and MOSS at 8 GB on an RTX 5070 Laptop: card size in GB -> (MB of the PC's RAM that
# ComfyUI used beside the card, seconds a picture took after the first). SenseNova was not measured at 24 GB: it fits that
# card whole (it used 20.4 GB of the 32 GB one), so it takes its full-card figures there.
MEASURED = {
    "sensenova": {8: (15048, 49), 12: (6283, 59), 16: (6347, 56), 24: (6289, 23), 32: (6289, 23)},
    "moss": {8: (17974, 70), 12: (5802, 51), 16: (5915, 40), 24: (5785, 33), 32: (5762, 33)},
}
CARD_SIZES = (32, 24, 16, 12, 8)   # largest first
CARD_SLACK_MB = 1536            # a card sold as N GB reports a little less (a 16 GB card: about 16,300 MB)
WHOLE_CARD_GB = 24              # SenseNova fits a card this size or larger whole: there it is always the choice
RAM_SHARE = 1 / 3               # "auto" picks an engine whose RAM beside the card is at most this share of the PC's RAM,
                                # leaving the rest for Windows, the chat model and the voice (NPC Forge's rule)
SLOW_SECONDS = 40               # a picture expected to take longer than this is called slow in the chat; a built-in picture
                                # may take Comfy.run's 900 s (a first picture reads its model from disk), far over any measured

# quality -> (width, height, steps)
QUALITY = {"draft": (512, 704, 20), "standard": (768, 1024, 30), "high": (1024, 1344, 30)}
# a taller picture for a whole-body frame (see photos.frame_of)
FULL_LENGTH = {"draft": (512, 768, 20), "standard": (832, 1216, 30), "high": (960, 1408, 30)}
MAX_JSON_BYTES = 16 * 1024 * 1024
MAX_IMAGE_BYTES = 64 * 1024 * 1024


class ImageGenError(RuntimeError):
    pass


class ComfyTransportError(ImageGenError):
    """A failed or untrusted transport must not start a fallback generation."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _valid_base_url(url):
    if (not isinstance(url, str) or not url
            or any(ord(char) <= 32 or ord(char) == 127 for char in url)
            or any(char in url for char in ('\\', '?', '#'))):
        return False
    try:
        parsed = urllib.parse.urlsplit(url)
        return (parsed.scheme in {'http', 'https'} and bool(parsed.hostname)
                and parsed.username is None and parsed.password is None and parsed.port != 0)
    except ValueError:
        return False


def _json_response(raw):
    try:
        return json.loads(raw)
    except (ValueError, UnicodeError):
        raise ComfyTransportError('ComfyUI returned invalid JSON.') from None


def _prompt_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', value):
        raise ComfyTransportError('ComfyUI returned an invalid job identifier.')
    return value


class Comfy:
    def __init__(self, base_url="http://127.0.0.1:8188", models=None):
        self.base = base_url.rstrip("/") if isinstance(base_url, str) else base_url
        self.client_id = "altera-" + uuid.uuid4().hex[:8]
        self.models = {**DEFAULT_MODELS, **(models or {})}

    # ---- low level -------------------------------------------------------
    def _request(self, method, path, data=None, headers=None, timeout=30):
        if not _valid_base_url(self.base):
            raise ComfyTransportError('Invalid configured ComfyUI URL.')
        if (not isinstance(path, str) or not path.startswith('/') or path.startswith('//')
                or any(ord(char) <= 32 or ord(char) == 127 for char in path)
                or '\\' in path or '#' in path):
            raise ComfyTransportError('Invalid ComfyUI request path.')
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        limit = MAX_IMAGE_BYTES if path.startswith('/view?') else MAX_JSON_BYTES
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        try:
            with opener.open(req, timeout=timeout) as resp:
                length = resp.headers.get('Content-Length')
                if length is not None:
                    size = int(length)
                    if size < 0 or size > limit:
                        raise ComfyTransportError('ComfyUI returned an invalid or oversized response.')
                raw = resp.read(limit + 1)
                if len(raw) > limit or (length is not None and len(raw) != size):
                    raise ComfyTransportError('ComfyUI returned an invalid or oversized response.')
                return raw
        except urllib.error.HTTPError as e:
            code = e.code
            e.close()
            if code == 400 and method == 'POST' and path == '/prompt':
                raise ImageGenError('ComfyUI rejected the workflow (HTTP 400).') from None
            raise ComfyTransportError(f'ComfyUI returned HTTP {code}.') from None
        except (urllib.error.URLError, OSError):
            raise ComfyTransportError('Cannot reach ComfyUI. Is it running?') from None
        except (http.client.HTTPException, ValueError, UnicodeError):
            raise ComfyTransportError('ComfyUI returned an invalid or oversized response.') from None

    def get_json(self, path, timeout=30):
        result = _json_response(self._request("GET", path, timeout=timeout))
        expected = list if path.startswith('/models/') else dict
        if not isinstance(result, expected):
            raise ComfyTransportError('ComfyUI returned invalid response metadata.')
        return result

    def health(self):
        """{online, missing:[...]} without raising."""
        try:
            self.get_json("/system_stats", timeout=5)
        except ImageGenError as e:
            return {"online": False, "error": str(e), "missing": []}
        missing = []
        for folder, key in MODEL_FOLDERS:
            try:
                have = self.get_json(f"/models/{folder}", timeout=10)
            except ComfyTransportError as e:
                return {"online": False, "error": str(e), "missing": []}
            except ImageGenError:
                have = []
            if self.models[key] not in have:
                missing.append(f"{folder}/{self.models[key]}")
        return {"online": True, "missing": missing}

    # ---- images ----------------------------------------------------------
    def upload_image(self, png_bytes, filename, image_type="temp", subfolder="altera"):
        """Upload into ComfyUI's temp folder. Returns the value a LoadImage node takes."""
        boundary = "----altera" + uuid.uuid4().hex
        parts = []

        def field(name, value):
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())

        field("type", image_type)
        field("subfolder", subfolder)
        field("overwrite", "false")
        parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{filename}"\r\n'
                      f'Content-Type: image/png\r\n\r\n').encode())
        parts.append(png_bytes)
        parts.append(f"\r\n--{boundary}--\r\n".encode())
        raw = self._request("POST", "/upload/image", data=b"".join(parts),
                            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=60)
        info = _json_response(raw)
        if (not isinstance(info, dict) or info.get('name') != filename
                or info.get('subfolder') != subfolder or info.get('type') != image_type):
            raise ComfyTransportError('ComfyUI returned invalid image metadata.')
        name = f'{subfolder}/{filename}' if subfolder else filename
        return f"{name} [{image_type}]"

    def fetch_image(self, filename, subfolder="", image_type="temp"):
        q = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": image_type})
        return self._request("GET", "/view?" + q, timeout=60)

    # ---- running graphs --------------------------------------------------
    def submit(self, graph):
        body = json.dumps({"prompt": graph, "client_id": self.client_id}).encode()
        raw = self._request("POST", "/prompt", data=body, headers={"Content-Type": "application/json"})
        info = _json_response(raw)
        if not isinstance(info, dict):
            raise ComfyTransportError('ComfyUI returned invalid job metadata.')
        return _prompt_id(info.get('prompt_id'))

    def wait(self, prompt_id, timeout=900, poll=1.0):
        _prompt_id(prompt_id)
        deadline = time.time() + timeout
        while time.time() < deadline:
            entry = self.get_json(f"/history/{prompt_id}", timeout=15).get(prompt_id)
            if entry and entry.get("status", {}).get("completed") is not None:
                status = entry["status"]
                if status.get("status_str") != "success":
                    raise ImageGenError(_format_exec_error(status))
                return entry
            time.sleep(poll)
        raise ImageGenError(f"ComfyUI job {prompt_id} did not finish within {timeout}s")

    def run(self, graph, timeout=900):
        """Submit a graph, wait, and return the first output image as PNG bytes."""
        entry = self.wait(self.submit(graph), timeout=timeout)
        for node_out in entry.get("outputs", {}).values():
            for img in node_out.get("images", []):
                return self.fetch_image(img["filename"], img.get("subfolder", ""), img.get("type", "temp"))
        raise ImageGenError("ComfyUI finished but produced no image")


def _format_exec_error(status):
    for kind, payload in status.get("messages", []):
        if kind == "execution_error":
            return (f'ComfyUI failed in node {payload.get("node_id")} ({payload.get("node_type")}): '
                    f'{payload.get("exception_message", "").strip()}')
    return "ComfyUI reported a failed run"


# ---- big models: memory safety -----------------------------------------------------------------------------------------
# Measured on a 32 GB GPU / 62 GB RAM PC: Qwen-Image-Edit (20 GB) plus its 9 GB text encoder, left loaded between pictures, made
# the RAM creep up until Windows paged and the whole PC froze (twice). A workflow that declares `min_free_ram_gb` therefore runs
# the careful way: Altera asks ComfyUI to free models before and after each picture, requires sufficient free RAM, and watches
# time, VRAM and RAM. On trouble it attempts interruption and freeing, but a disconnected server may not receive those requests.
# Other workflows are only watched (never flushed on successful completion: small models reload slowly).
ABORT_FREE_RAM_MB = 8000       # cancel if the free RAM falls below this while a picture runs ...
ABORT_RAM_SHARE = 0.12         # ... or below this share of the PC's RAM, when that is less (ram_guard) ...
ABORT_FLOOR_MB = 3072          # ... but never below this
MAX_SECONDS = 420              # the stall limit (a Qwen Lightning picture takes about 35 s)
VRAM_FULL = 0.985              # VRAM full for VRAM_FULL_SECONDS in a row = spilling into system memory = a crawl
VRAM_FULL_SECONDS = 30
_LOADERS = {"UNETLoader": ("diffusion_models", "unet_name"), "CLIPLoader": ("text_encoders", "clip_name"),
            "VAELoader": ("vae", "vae_name"), "LoraLoaderModelOnly": ("loras", "lora_name"), "LoraLoader": ("loras", "lora_name"),
            "CheckpointLoaderSimple": ("checkpoints", "ckpt_name")}


def required_models(template) -> list:
    """[(model folder, file name)] the loader nodes of a workflow ask for."""
    out = []
    for node in template.values():
        spec = _LOADERS.get(node.get("class_type")) if isinstance(node, dict) else None
        name = (node.get("inputs") or {}).get(spec[1]) if spec else None
        if spec and isinstance(name, str) and (spec[0], name) not in out:
            out.append((spec[0], name))
    return out


def missing_models(comfy, template) -> list:
    """The model files a workflow needs that ComfyUI does not have, as 'folder/name'."""
    return [f"{folder}/{name}" for folder, name in required_models(template) if name not in comfy.get_json(f"/models/{folder}", timeout=10)]


def _post(comfy, path, body=None):
    try:
        comfy._request("POST", path, data=json.dumps(body).encode() if body is not None else None,
                       headers={"Content-Type": "application/json"} if body is not None else None, timeout=10)
    except Exception:                                   # a flush that cannot be sent must never hide the real problem
        pass


def free_memory(comfy):
    """Ask ComfyUI to unload every model and free memory (it does so as soon as it is idle)."""
    _post(comfy, "/free", {"unload_models": True, "free_memory": True})


def cancel_and_free(comfy):
    _post(comfy, "/interrupt")
    free_memory(comfy)


def _stats(comfy):
    try:
        d = comfy.get_json("/system_stats", timeout=8)
        dev = d["devices"][0]
        total, free, ram = dev["vram_total"], dev["vram_free"], d["system"]["ram_free"]
        if (any(type(value) not in (int, float) or not math.isfinite(value) for value in (total, free, ram))
                or total < 0 or free < 0 or free > total or ram < 0):
            raise ValueError()
        return (total - free) // 2 ** 20, total // 2 ** 20, ram // 2 ** 20, _ram_total_mb(d)
    except (KeyError, IndexError, TypeError, ValueError, OverflowError):
        raise ComfyTransportError('ComfyUI returned invalid system statistics.') from None


def _ram_total_mb(stats):
    """The PC's RAM in MB from ComfyUI's /system_stats, or None when it is not given."""
    value = (stats.get("system") or {}).get("ram_total") if isinstance(stats, dict) else None
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        return None
    return int(value) // 2 ** 20


def ram_guard(total_mb):
    """MB of free RAM below which a running picture is stopped, on a PC with `total_mb` of RAM: 8 GB or 12% of the RAM,
    whichever is smaller, never below 3 GB, as in NPC Forge 1.4 (a fixed 8 GB stopped Z-Image Turbo every time on a 32 GB
    laptop, 2026-12-06; the owner's choice, 2026-12-07): 3.8 GB on a 32 GB PC, 7.4 GB on a 62 GB one. "Free" is what Windows
    calls available, which counts its cache. Unknown RAM keeps the fixed 8 GB."""
    if not total_mb:
        return ABORT_FREE_RAM_MB
    return max(ABORT_FLOOR_MB, min(ABORT_FREE_RAM_MB, int(total_mb * ABORT_RAM_SHARE)))


def wait_idle(comfy, seconds=60, sleep=None, clock=None):
    sleep, clock = sleep or time.sleep, clock or time.monotonic
    end = clock() + seconds
    while clock() < end:
        try:
            q = comfy.get_json("/queue", timeout=8)
            if not q["queue_running"] and not q["queue_pending"]:
                return True
        except ComfyTransportError:
            raise
        except Exception:
            pass
        sleep(2)
    return False


def run_guarded(comfy, graph, min_free_ram_gb=0, sleep=None, clock=None):
    """Run a graph and return the PNG bytes, watching it (see the note above). With min_free_ram_gb > 0 it is the careful way:
    request a flush first and last, and do not start without that much free RAM. On trouble, attempt to interrupt the job and
    free memory; these server-wide requests are best effort and do not confirm that a particular job stopped."""
    sleep, clock = sleep or time.sleep, clock or time.monotonic
    careful = min_free_ram_gb > 0
    need = int(min_free_ram_gb * 1024)
    if careful:
        cancel_and_free(comfy)                          # nothing else may be running, and start from an empty GPU
        if not wait_idle(comfy, 60, sleep, clock):
            raise ImageGenError("ComfyUI is busy or not answering: it was asked to stop and free its memory, but did not go idle.")
        deadline, free = clock() + 60, 0
        while True:
            try:
                free = _stats(comfy)[2]
            except ComfyTransportError:
                raise
            except Exception:
                free = 0
            if free >= need or clock() > deadline:
                break
            sleep(2)
        if free < need:
            raise ImageGenError(f"Not enough free memory for this picture ({free // 1024} GB of RAM free, about {min_free_ram_gb:g} GB "
                                "needed). Close programs or unload models in LM Studio, then try again.")
    try:
        prompt_id = comfy.submit(graph)
        start, full_since, misses = clock(), None, 0
        while True:
            sleep(2)
            elapsed = clock() - start
            try:
                vram, vram_total, free, ram_total = _stats(comfy)
                misses = 0
            except ComfyTransportError:
                raise
            except Exception:
                misses += 1
                if misses >= 3:
                    raise ImageGenError("ComfyUI stopped answering while making the picture.") from None
                continue
            full_since = (full_since if full_since is not None else clock()) if vram > vram_total * VRAM_FULL else None
            if free < ram_guard(ram_total):
                raise ImageGenError(f"The PC ran short of memory ({free // 1024} GB of RAM free) after {elapsed:.0f} s. Altera stopped waiting "
                                    "and attempted to ask ComfyUI to stop; check ComfyUI before retrying.")
            if full_since is not None and clock() - full_since > VRAM_FULL_SECONDS:
                raise ImageGenError("The GPU memory stayed full. Altera stopped waiting and attempted to ask ComfyUI to stop; check ComfyUI before retrying.")
            if elapsed > MAX_SECONDS:
                raise ImageGenError(f"The picture took more than {MAX_SECONDS} s. Altera attempted to ask ComfyUI to stop; check ComfyUI before retrying.")
            entry = comfy.get_json(f"/history/{prompt_id}", timeout=15).get(prompt_id)
            if entry and entry.get("status", {}).get("completed") is not None:
                if entry["status"].get("status_str") != "success":
                    raise ImageGenError(_format_exec_error(entry["status"]))
                for node_out in entry.get("outputs", {}).values():
                    for img in node_out.get("images", []):
                        return comfy.fetch_image(img["filename"], img.get("subfolder", ""), img.get("type", "temp"))
                raise ImageGenError("ComfyUI finished but produced no image")
    except BaseException:
        cancel_and_free(comfy)
        try:
            wait_idle(comfy, 60, sleep, clock)
        except ComfyTransportError:
            pass  # Keep the original failure after best-effort cleanup.
        raise
    finally:
        if careful:
            free_memory(comfy)                          # models out of memory after every picture


# ---- graphs -----------------------------------------------------------------

def edit_graph(models, images, prompt, seed, size=(768, 1024), negative="", steps=SENSENOVA_STEPS, megapixels=1.0):
    """SenseNova U1.6: an instruction edit of one or more reference images, at an explicit output size. It mirrors the ComfyUI
    template "SenseNova U1.6: Image Edit" and NPC Forge's sensenova_edit: the checkpoint with its 8-step LoRA, the references
    given to both prompts (HiDream-O1 Reference Images), then the self-correction loop, in which the model looks at the picture
    it has made and corrects it, up to SENSENOVA_PASSES times, stopping as soon as it asks for no further picture.

    The template draws at the reference's own shape; Altera's pictures have fixed shapes (a 3:4 portrait, a taller whole-body
    frame). Each reference keeps its own shape, scaled to about `megapixels`, and only the picture is drawn at `size`.
    Measured with real pictures (a square portrait, a tall body view, 768x1024): that kept the face closest and followed the
    scene best; stretching a reference to the picture's shape narrowed the face, and cropping it lost the scene to a close-up
    and brought the body view's outfit back. The reference inputs count from 1 (`images.image_1`), as flat keys: ComfyUI
    drops a nested `images` dict without a word.
    """
    refs = [images] if isinstance(images, str) else list(images)
    if not 1 <= len(refs) <= SENSENOVA_MAX_REFERENCES:
        raise ImageGenError(f"A picture takes 1 to {SENSENOVA_MAX_REFERENCES} reference pictures, not {len(refs)}.")
    width, height = int(size[0]), int(size[1])
    g = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": models["checkpoint"]}},
        "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": models["lora"], "strength_model": 1.0}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": prompt}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": negative}},
    }
    references = {}
    for j, name in enumerate(refs):
        load_id, scale_id = str(20 + 2 * j), str(21 + 2 * j)
        g[load_id] = {"class_type": "LoadImage", "inputs": {"image": name}}
        g[scale_id] = {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "image": [load_id, 0], "upscale_method": "lanczos", "megapixels": float(megapixels), "resolution_steps": 32}}
        references[f"images.image_{j + 1}"] = [scale_id, 0]
    g["6"] = {"class_type": "HiDreamO1ReferenceImages", "inputs": {"positive": ["3", 0], "negative": ["4", 0], **references}}
    g["7"] = {"class_type": "EmptyHiDreamO1LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}}
    # The self-correction loop (node ids 10-19). The carried value is [positive, negative, the picture so far]; the first pass
    # has no picture yet, so the switch hands the conditioning node nothing (its samples input is optional).
    g["10"] = {"class_type": "CreateList", "inputs": {"inputs.input0": ["6", 0], "inputs.input1": ["6", 1], "inputs.input2": ["7", 0]}}
    g["11"] = {"class_type": "StartLoop", "inputs": {
        "mode": "simple", "mode.num_iterations": SENSENOVA_PASSES, "cache_iterations": False, "initial_iteration_value": ["10", 0]}}
    for node, index in (("12", 0), ("13", 1), ("14", 2)):
        g[node] = {"class_type": "GetItemFromList", "inputs": {"list": ["11", 4], "index": index}}
    g["15"] = {"class_type": "ComfySwitchNode", "inputs": {"on_false": ["14", 0], "switch": ["11", 1]}}
    g["16"] = {"class_type": "SenseNovaConditioning", "inputs": {
        "clip": ["1", 1], "conditioning": ["12", 0], "negative": ["13", 0], "task": "self-correction",
        "task.samples": ["15", 0], "max_tokens": 1024}}
    g["17"] = {"class_type": "KSampler", "inputs": {
        "model": ["2", 0], "positive": ["16", 0], "negative": ["16", 2], "latent_image": ["14", 0],
        "seed": int(seed), "steps": int(steps), "cfg": SENSENOVA_CFG, "sampler_name": "euler", "scheduler": "simple", "denoise": 1}}
    g["18"] = {"class_type": "CreateList", "inputs": {"inputs.input0": ["16", 0], "inputs.input1": ["16", 2], "inputs.input2": ["17", 0]}}
    g["19"] = {"class_type": "EndLoop", "inputs": {
        "output_value": ["18", 0], "next_iteration_value": ["18", 0], "accumulate": False, "termination0": ["16", 1]}}
    g["40"] = {"class_type": "GetItemFromList", "inputs": {"list": ["19", 0], "index": 0}}
    g["41"] = {"class_type": "GetItemFromList", "inputs": {"list": ["19", 0], "index": 2}}
    g["42"] = {"class_type": "SenseNovaInterleaveDecode", "inputs": {"clip": ["1", 1], "conditioning": ["40", 0], "samples": ["41", 0]}}
    g["43"] = {"class_type": "PreviewImage", "inputs": {"images": ["42", 1]}}
    return g


def moss_edit_graph(models, images, prompt, seed, size=(768, 1024), negative="", steps=MOSS_STEPS, megapixels=1.0):
    """MOSS-Image Edit: an instruction edit of one or more reference images, mirroring the ComfyUI template "MOSS-Image: Image
    Edit" as NPC Forge 1.4 transcribes it (npcgen/comfy.py edit_graph): the checkpoint with its edit LoRA and skip-layer
    guidance, the references encoded into both prompts, 30 steps at guidance 4. As with SenseNova, each reference keeps its own
    shape at about `megapixels` and only the picture is drawn at `size`. Unlike SenseNova's, these reference inputs count from
    0 (`images.image_0`), the template's own numbering."""
    refs = [images] if isinstance(images, str) else list(images)
    if not 1 <= len(refs) <= MOSS_MAX_REFERENCES:
        raise ImageGenError(f"A picture takes 1 to {MOSS_MAX_REFERENCES} reference pictures, not {len(refs)}.")
    width, height = int(size[0]), int(size[1])
    g = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": models["moss_unet"], "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": models["moss_clip"], "type": "moss_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": models["moss_vae"]}},
        "4": {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": ["1", 0], "lora_name": models["moss_lora"], "strength_model": 1.0}},
    }
    references = {}
    for j, name in enumerate(refs):
        load_id, scale_id = str(20 + 2 * j), str(21 + 2 * j)
        g[load_id] = {"class_type": "LoadImage", "inputs": {"image": name}}
        g[scale_id] = {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "image": [load_id, 0], "upscale_method": "lanczos", "megapixels": float(megapixels), "resolution_steps": 16}}
        references[f"images.image_{j}"] = [scale_id, 0]
    g["11"] = {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}}
    for node, text in (("12", prompt), ("13", negative)):
        g[node] = {"class_type": "TextEncodeMOSSImageEdit", "inputs": {
            "clip": ["2", 0], "vae": ["3", 0], "prompt": text, "edit_format": MOSS_EDIT_FORMAT, "image_strength": 1.0,
            **references}}
    g["14"] = {"class_type": "SkipLayerGuidanceDiTSimple", "inputs": {
        "model": ["4", 0], "double_layers": "", "single_layers": MOSS_SLG_LAYERS, "start_percent": 0.0, "end_percent": 1.0}}
    g["15"] = {"class_type": "KSampler", "inputs": {
        "model": ["14", 0], "positive": ["12", 0], "negative": ["13", 0], "latent_image": ["11", 0],
        "seed": int(seed), "steps": int(steps), "cfg": MOSS_CFG, "sampler_name": "euler", "scheduler": "normal", "denoise": 1}}
    g["16"] = {"class_type": "VAEDecode", "inputs": {"samples": ["15", 0], "vae": ["3", 0]}}
    g["17"] = {"class_type": "PreviewImage", "inputs": {"images": ["16", 0]}}
    return g


# ---- which built-in engine ------------------------------------------------------------------------------------------

def card_size(card_mb):
    """The measured card size (GB) a card with `card_mb` of graphics memory counts as, or None when it is unknown or smaller
    than any measured one."""
    if not card_mb:
        return None
    return next((gb for gb in CARD_SIZES if card_mb >= gb * 1024 - CARD_SLACK_MB), None)


def choose_engine(card_mb, ram_mb, have=ENGINES):
    """The engine "auto" uses (the owner's choice, 2026-12-07: SenseNova wherever the PC has the RAM for it).

    `have` is the engines whose files ComfyUI has. SenseNova, unless only MOSS's files are there, or the card is smaller than
    24 GB and the PC's RAM is short of what SenseNova was measured to need beside it (a third of the RAM, RAM_SHARE) while
    MOSS needs less: then MOSS. Beside an 8 GB card MOSS needs more RAM than SenseNova, so SenseNova stays. An unknown or
    unmeasured card, or unknown RAM, keeps SenseNova."""
    have = [engine for engine in ENGINES if engine in have]
    if len(have) == 1:
        return have[0]
    size = card_size(card_mb)
    if size is None or size >= WHOLE_CARD_GB or not ram_mb:
        return "sensenova"
    room = ram_mb * RAM_SHARE
    needs = {engine: MEASURED[engine][size][0] for engine in ENGINES}
    if needs["sensenova"] <= room or needs["moss"] >= needs["sensenova"]:
        return "sensenova"
    return "moss"


def expected_seconds(engine, card_mb):
    """About how long a picture takes with `engine` on this card, as measured, or None when this card size was not."""
    size = card_size(card_mb)
    return MEASURED[engine][size][1] if size else None


def engine_report(comfy, setting="auto"):
    """What Settings shows and what a built-in picture uses, without raising: whether ComfyUI answers, the card and RAM it
    reports, each engine's missing files and measured time here, and the engine in use."""
    setting = setting if setting in ENGINE_SETTINGS else "auto"
    try:
        stats = comfy.get_json("/system_stats", timeout=5)
    except ImageGenError as e:
        return {"online": False, "error": str(e), "missing": [], "setting": setting, "engine": None, "engines": {}}
    try:
        devices = stats.get("devices") or []
        card_mb = int(devices[0]["vram_total"]) // 2 ** 20 if devices else None
    except (KeyError, IndexError, TypeError, ValueError, OverflowError, AttributeError):
        card_mb = None
    ram_mb = _ram_total_mb(stats)
    engines, listed = {}, {}
    for engine in ENGINES:
        missing = []
        for folder, key in ENGINE_FILES[engine]:
            if folder not in listed:
                try:
                    listed[folder] = comfy.get_json(f"/models/{folder}", timeout=10)
                except ComfyTransportError as e:
                    return {"online": False, "error": str(e), "missing": [], "setting": setting, "engine": None, "engines": {}}
                except ImageGenError:
                    listed[folder] = []
            if comfy.models[key] not in listed[folder]:
                missing.append(f"{folder}/{comfy.models[key]}")
        size = card_size(card_mb)
        engines[engine] = {"name": ENGINE_NAMES[engine], "missing": missing,
                           "seconds": MEASURED[engine][size][1] if size else None,
                           "ram_mb": MEASURED[engine][size][0] if size else None}
    have = [engine for engine in ENGINES if not engines[engine]["missing"]] or ENGINES
    engine = setting if setting != "auto" else choose_engine(card_mb, ram_mb, have)
    return {"online": True, "missing": engines[engine]["missing"], "setting": setting, "engine": engine,
            "card_mb": card_mb, "card_gb": card_size(card_mb), "ram_mb": ram_mb, "engines": engines}


_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def fill_workflow(template, values):
    """Copy of a workflow with {{name}} placeholders replaced. A string that is only a placeholder keeps the value's type
    (so {{seed}} becomes a number); a placeholder inside longer text is substituted as text."""
    unknown = sorted({m for m in _placeholders(template) if m not in values})
    if unknown:
        raise ImageGenError("The workflow uses unknown placeholders: " + ", ".join("{{" + u + "}}" for u in unknown))

    def walk(node):
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        if isinstance(node, str):
            whole = _PLACEHOLDER.fullmatch(node.strip())
            if whole:
                return values[whole.group(1)]
            return _PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), node)
        return node

    return walk(copy.deepcopy(template))


def _placeholders(node):
    if isinstance(node, dict):
        for v in node.values():
            yield from _placeholders(v)
    elif isinstance(node, list):
        for v in node:
            yield from _placeholders(v)
    elif isinstance(node, str):
        yield from _PLACEHOLDER.findall(node)


# ---- backends ---------------------------------------------------------------

def _upload_references(comfy, refs):
    # A single render owns its own names, including both sides of a shared
    # scene. Another instance or overlapping job must not replace them.
    token = uuid.uuid4().hex
    return [comfy.upload_image(png, f'altera_{token}_{index}.png') for index, png in enumerate(refs)]


class SenseNovaBackend:
    """SenseNova U1.6. The level's `steps` and config.yaml's `cfg` are not used: a pass is the 8-step LoRA's 8 steps at
    guidance 1, and the self-correction loop decides how many passes a picture takes."""
    name = "sensenova-u1.6-edit"

    def __init__(self, comfy):
        self.comfy = comfy

    def render(self, refs, prompt, negative, seed, size, steps):
        names = _upload_references(self.comfy, refs)
        return self.comfy.run(edit_graph(self.comfy.models, names, prompt, seed, size=size, negative=negative))


class MossEditBackend:
    """MOSS-Image Edit. The level's `steps` are not used: a picture is the template's 30 steps at guidance 4."""
    name = "moss-image-edit"

    def __init__(self, comfy):
        self.comfy = comfy

    def render(self, refs, prompt, negative, seed, size, steps):
        names = _upload_references(self.comfy, refs)
        return self.comfy.run(moss_edit_graph(self.comfy.models, names, prompt, seed, size=size, negative=negative))


class BuiltInBackend:
    """The built-in engine for every level without a workflow: SenseNova U1.6 or MOSS-Image Edit, as `setting` says ("auto",
    "sensenova" or "moss"). "auto" asks ComfyUI which card and files it has when a picture starts (engine_report), so a
    change of card or a new download counts at once. `last_engine` names the engine that drew the last picture, for its
    label; `plan()` says which engine the next one uses and about how long it takes."""

    def __init__(self, comfy, setting="auto"):
        self.comfy = comfy
        self.setting = setting if setting in ENGINE_SETTINGS else "auto"
        self.engines = {"sensenova": SenseNovaBackend(comfy), "moss": MossEditBackend(comfy)}
        self.last_engine = None

    @property
    def name(self):
        return self.engines[self.last_engine or (self.setting if self.setting != "auto" else "sensenova")].name

    def plan(self):
        """{engine, seconds, slow} for the next picture; seconds is None where this card size was not measured."""
        report = engine_report(self.comfy, self.setting)
        engine = report["engine"] or (self.setting if self.setting != "auto" else "sensenova")
        seconds = report.get("engines", {}).get(engine, {}).get("seconds")
        return {"engine": engine, "seconds": seconds, "slow": bool(seconds and seconds > SLOW_SECONDS)}

    def render(self, refs, prompt, negative, seed, size, steps, engine=None):
        """`engine` is the one plan() chose when the caller asked it first (to tell the chat how long it takes)."""
        if engine not in ENGINES:
            engine = self.setting if self.setting in ENGINES else self.plan()["engine"]
        self.last_engine = None
        backend = self.engines[engine]
        if engine == "moss":
            report = engine_report(self.comfy, "moss")
            if report["online"] and report["missing"]:
                raise ImageGenError("MOSS-Image Edit needs files ComfyUI does not have: " + ", ".join(report["missing"])
                                    + ". NPC Forge's Set up ComfyUI downloads them, or choose SenseNova U1.6 in Settings.")
        png = backend.render(refs, prompt, negative, seed, size, steps)
        self.last_engine = engine
        return png


class WorkflowBackend:
    def __init__(self, comfy, path, min_free_ram_gb=0):
        """min_free_ram_gb > 0 marks a big model: it runs the careful way (see run_guarded)."""
        self.comfy = comfy
        self.path = Path(path)
        self.min_free_ram_gb = float(min_free_ram_gb or 0)
        self.name = f"workflow:{self.path.name}"
        try:
            self.template = json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError) as e:
            raise ImageGenError(f"Cannot read the workflow {self.path}: {e}") from None

    def accepts_shared_references(self):
        """Require both image placeholders in node inputs for a shared scene."""
        if not isinstance(self.template, dict):
            return False
        inputs = (node.get('inputs') for node in self.template.values() if isinstance(node, dict))
        references = {name for value in inputs for name in _placeholders(value)}
        return {'reference', 'reference_2'} <= references

    def render(self, refs, prompt, negative, seed, size, steps):
        missing = missing_models(self.comfy, self.template)
        if missing:
            raise ImageGenError(f"The workflow {self.path.name} needs files ComfyUI does not have: {', '.join(missing)}.")
        names = _upload_references(self.comfy, refs)
        values = {"prompt": prompt, "negative": negative, "seed": int(seed), "width": int(size[0]), "height": int(size[1]),
                  "steps": int(steps), "reference": names[0], "reference_2": names[1] if len(names) > 1 else names[0]}
        return run_guarded(self.comfy, fill_workflow(self.template, values), self.min_free_ram_gb)


class FallbackBackend:
    """Tries a big-model workflow first. When it cannot run (a file is missing, the PC is short of memory, the picture stalled)
    the built-in engine makes the picture instead and the reason is logged and kept in `last_note`, so a chat is never
    left without a picture. It does not help when ComfyUI cannot be reached at all (the built-in engine would fail too).
    imagegen.workflow_fallback: false makes a failing workflow fail instead."""

    def __init__(self, primary, fallback):
        self.primary, self.fallback, self.last_note = primary, fallback, None
        self.name = primary.name

    def render(self, refs, prompt, negative, seed, size, steps):
        self.last_note = None
        try:
            return self.primary.render(refs, prompt, negative, seed, size, steps)
        except ImageGenError as e:
            if isinstance(e, ComfyTransportError) or str(e).startswith("Cannot reach ComfyUI"):
                raise
            self.last_note = f"Made with {self.fallback.name} instead of {self.primary.name}: {e}"
            LOGGER.warning(self.last_note)
            return self.fallback.render(refs, prompt, negative, seed, size, steps)


def backend_factory(config, project_root, comfy=None):
    """level -> backend, from config.yaml's imagegen section. Blank workflow = the built-in engine (imagegen.engine: auto,
    sensenova or moss). `for_level.built_in` is that engine, which Settings changes in place."""
    cfg = (config or {}).get("imagegen") or {}
    comfy = comfy or Comfy(cfg.get("comfy_url", "http://127.0.0.1:8188"))
    workflows = cfg.get("workflows") or {}
    fallback = cfg.get("workflow_fallback", True) is not False
    built_in = BuiltInBackend(comfy, cfg.get("engine") or "auto")
    cache = {}

    def for_level(level):
        entry = workflows.get(level) or ""
        # a plain path, or {path: ..., min_free_ram_gb: N} for a big model
        path = (entry.get("path") if isinstance(entry, dict) else str(entry)) or ""
        path = path.strip()
        if not path:
            return built_in
        min_ram = float(entry.get("min_free_ram_gb") or 0) if isinstance(entry, dict) else 0
        if (path, min_ram) not in cache:
            p = Path(path)
            backend = WorkflowBackend(comfy, p if p.is_absolute() else Path(project_root) / p, min_ram)
            cache[(path, min_ram)] = FallbackBackend(backend, built_in) if fallback else backend
        return cache[(path, min_ram)]

    for_level.comfy = comfy
    for_level.built_in = built_in
    return for_level
