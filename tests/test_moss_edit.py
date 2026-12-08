"""Altera 1.3: MOSS-Image Edit is built in beside SenseNova U1.6, and "auto" picks between them by the card and the RAM.

No GPU or ComfyUI is needed: the graph is checked against the ComfyUI template "MOSS-Image: Image Edit" (as NPC Forge 1.4
transcribes it), the choice against the measured table, and ComfyUI is replaced by a fake that records what it is sent.
"""
import types

import pytest

from core import imagegen, photos
from core.imagegen import ImageGenError

PNG = b"\x89PNG\r\n\x1a\nfake-image"
GB = 1024


def nodes(graph):
    by_class = {}
    for node in graph.values():
        by_class.setdefault(node["class_type"], []).append(node["inputs"])
    return by_class


def test_the_moss_graph_is_the_moss_image_edit_template():
    graph = imagegen.moss_edit_graph(imagegen.DEFAULT_MODELS, ["face.png", "body.png"], "a scene", 7, size=(832, 1216),
                                     negative="blurry, child")
    found = nodes(graph)
    assert found["UNETLoader"] == [{"unet_name": "moss_image_sft_int8_convrot.safetensors", "weight_dtype": "default"}]
    assert found["CLIPLoader"] == [{"clip_name": "qwen3.5_9b_w4a8_gptq.safetensors", "type": "moss_image", "device": "default"}]
    assert found["VAELoader"] == [{"vae_name": "flux2-vae_small.safetensors"}]
    assert found["LoraLoaderModelOnly"][0]["lora_name"] == "moss_image_edit_lora_rank_64_bf16.safetensors"
    encoders = found["TextEncodeMOSSImageEdit"]
    assert sorted(e["prompt"] for e in encoders) == ["a scene", "blurry, child"]              # the negative is used at guidance 4
    for e in encoders:
        assert (e["edit_format"], e["image_strength"]) == ("Moss-Image-Edit", 1.0)
        # both references, counted from 0 as the template does
        assert sorted(key for key in e if key.startswith("images")) == ["images.image_0", "images.image_1"]
    assert [load["image"] for load in found["LoadImage"]] == ["face.png", "body.png"]
    assert all((s["megapixels"], s["resolution_steps"]) == (1.0, 16) for s in found["ImageScaleToTotalPixels"])
    assert found["EmptyFlux2LatentImage"][0] == {"width": 832, "height": 1216, "batch_size": 1}
    assert found["SkipLayerGuidanceDiTSimple"][0]["single_layers"] == "22"
    sampler = found["KSampler"][0]
    assert (sampler["seed"], sampler["steps"], sampler["cfg"], sampler["sampler_name"], sampler["scheduler"]) == (
        7, 30, 4.0, "euler", "normal")
    assert graph[sampler["model"][0]]["class_type"] == "SkipLayerGuidanceDiTSimple"
    assert graph[graph[sampler["model"][0]]["inputs"]["model"][0]]["class_type"] == "LoraLoaderModelOnly"
    assert found["PreviewImage"][0]["images"] == ["16", 0]
    assert not any("SenseNova" in node["class_type"] for node in graph.values())


def test_a_moss_picture_takes_one_to_four_references():
    assert len(nodes(imagegen.moss_edit_graph(imagegen.DEFAULT_MODELS, "face.png", "p", 1))["LoadImage"]) == 1
    for refs in ([], [f"r{i}.png" for i in range(5)]):
        with pytest.raises(ImageGenError, match="1 to 4 reference pictures"):
            imagegen.moss_edit_graph(imagegen.DEFAULT_MODELS, refs, "p", 1)


@pytest.mark.parametrize("card_mb, size", [(32_600, 32), (24_560, 24), (16_300, 16), (12_270, 12), (8_150, 8),
                                           (6_000, None), (0, None), (None, None)])
def test_a_card_counts_as_the_measured_size_it_reaches(card_mb, size):
    assert imagegen.card_size(card_mb) == size


@pytest.mark.parametrize("card_gb, ram_gb, have, engine", [
    (32, 16, imagegen.ENGINES, "sensenova"),       # the whole card: always SenseNova
    (24, 16, imagegen.ENGINES, "sensenova"),
    (16, 32, imagegen.ENGINES, "sensenova"),       # 6.2 GB beside the card fits a third of 32 GB
    (12, 32, imagegen.ENGINES, "sensenova"),
    (16, 16, imagegen.ENGINES, "moss"),            # it does not fit a third of 16 GB; MOSS needs less
    (12, 16, imagegen.ENGINES, "moss"),
    (8, 32, imagegen.ENGINES, "sensenova"),        # beside an 8 GB card MOSS needs more RAM than SenseNova
    (8, 64, imagegen.ENGINES, "sensenova"),
    (16, 16, ("sensenova",), "sensenova"),         # nobody downloads anything new for the default
    (32, 64, ("moss",), "moss"),                   # ... and only MOSS's files: MOSS
    (None, 16, imagegen.ENGINES, "sensenova"),     # an unknown card, or unknown RAM: SenseNova, as before 1.3
    (16, None, imagegen.ENGINES, "sensenova"),
])
def test_auto_picks_sensenova_wherever_the_pc_has_the_ram_for_it(card_gb, ram_gb, have, engine):
    card_mb = card_gb * GB - 300 if card_gb else None
    assert imagegen.choose_engine(card_mb, ram_gb * GB if ram_gb else None, have) == engine


class EngineComfy:
    """A ComfyUI with a card, RAM and some model files. Records the graphs it is sent."""
    models = imagegen.DEFAULT_MODELS

    def __init__(self, card_gb=16, ram_gb=16, engines=imagegen.ENGINES, online=True):
        self.card_gb, self.ram_gb, self.online = card_gb, ram_gb, online
        self.files = {}
        for engine in engines:
            for folder, key in imagegen.ENGINE_FILES[engine]:
                self.files.setdefault(folder, []).append(self.models[key])
        self.uploads, self.graphs, self.timeouts, self.result = [], [], [], PNG

    def get_json(self, path, timeout=30):
        if not self.online:
            raise imagegen.ComfyTransportError("Cannot reach ComfyUI. Is it running?")
        if path == "/system_stats":
            return {"devices": [{"vram_total": (self.card_gb * GB - 300) << 20, "vram_free": 1 << 30}],
                    "system": {"ram_free": 8 << 30, "ram_total": (self.ram_gb * GB) << 20}}
        return list(self.files.get(path.rsplit("/", 1)[1], []))

    def upload_image(self, png, filename, image_type="temp", subfolder="altera"):
        self.uploads.append((filename, png))
        return f"altera/{filename} [temp]"

    def run(self, graph, timeout=900):
        self.graphs.append(graph)
        self.timeouts.append(timeout)
        return self.result


def test_the_report_names_each_engines_missing_files_and_its_time_here():
    report = imagegen.engine_report(EngineComfy(card_gb=12, ram_gb=32, engines=("sensenova",)))
    assert (report["online"], report["engine"], report["card_gb"], report["missing"]) == (True, "sensenova", 12, [])
    assert report["engines"]["sensenova"]["seconds"] == 59 and report["engines"]["moss"]["seconds"] == 51
    assert report["engines"]["moss"]["missing"] == [f"{folder}/{imagegen.DEFAULT_MODELS[key]}"
                                                    for folder, key in imagegen.ENGINE_FILES["moss"]]
    picked = imagegen.engine_report(EngineComfy(engines=("sensenova",)), "moss")
    assert picked["engine"] == "moss" and len(picked["missing"]) == 4                      # the choice is never changed
    down = imagegen.engine_report(EngineComfy(online=False))
    assert down["online"] is False and "Cannot reach ComfyUI" in down["error"]
    assert imagegen.engine_report(EngineComfy(), "nonsense")["setting"] == "auto"


def test_auto_draws_with_moss_where_ram_is_short_and_labels_it():
    comfy = EngineComfy(card_gb=16, ram_gb=16)
    backend = imagegen.BuiltInBackend(comfy)
    assert backend.plan() == {"engine": "moss", "seconds": 40, "slow": False}
    assert backend.render([PNG + b"face"], "a scene", "blurry", 3, (768, 1024), 30) == PNG
    assert "TextEncodeMOSSImageEdit" in nodes(comfy.graphs[0]) and comfy.timeouts == [900]
    assert backend.last_engine == "moss" and photos._drawn_by(backend) == ("MOSS-Image Edit",)
    comfy.ram_gb = 32                                                                      # more RAM: SenseNova
    backend.render([PNG + b"face"], "a scene", "blurry", 3, (768, 1024), 30)
    assert "HiDreamO1ReferenceImages" in nodes(comfy.graphs[1]) and photos._drawn_by(backend) == ("SenseNova U1.6",)


def test_a_slow_card_is_called_slow():
    assert imagegen.BuiltInBackend(EngineComfy(card_gb=12, ram_gb=32)).plan() == {"engine": "sensenova", "seconds": 59, "slow": True}
    assert imagegen.BuiltInBackend(EngineComfy(card_gb=32, ram_gb=64)).plan() == {"engine": "sensenova", "seconds": 23, "slow": False}
    assert imagegen.BuiltInBackend(EngineComfy(card_gb=4)).plan()["seconds"] is None           # not measured: nothing promised


def test_moss_picked_without_its_files_says_what_to_download():
    comfy = EngineComfy(engines=("sensenova",))
    backend = imagegen.BuiltInBackend(comfy, "moss")
    with pytest.raises(ImageGenError, match="MOSS-Image Edit needs files.*Set up ComfyUI"):
        backend.render([PNG], "p", "n", 1, (768, 1024), 30)
    assert comfy.uploads == [] and comfy.graphs == [] and photos._drawn_by(backend) == ()


def test_the_settings_choice_is_used_as_is():
    comfy = EngineComfy(card_gb=16, ram_gb=16)
    for setting, drawn in (("sensenova", "HiDreamO1ReferenceImages"), ("moss", "TextEncodeMOSSImageEdit")):
        backend = imagegen.backend_factory({"imagegen": {"engine": setting}}, ".", comfy=comfy)("off")
        assert backend.setting == setting
        backend.render([PNG], "p", "n", 1, (768, 1024), 30)
        assert drawn in nodes(comfy.graphs[-1])
    assert imagegen.backend_factory({"imagegen": {"engine": "bogus"}}, ".", comfy=comfy).built_in.setting == "auto"


@pytest.mark.parametrize("ram_mb, guard", [(32 * GB, 3932), (62 * GB, 7618), (16 * GB, 3072), (128 * GB, 8000), (None, 8000)])
def test_the_ram_guard_scales_with_the_pcs_ram(ram_mb, guard):
    assert imagegen.ram_guard(ram_mb) == guard


def test_a_32_gb_pc_is_not_stopped_at_a_fixed_8_gb(monkeypatch):
    clock = types.SimpleNamespace(t=0.0)
    monkeypatch.setattr(imagegen, "time", types.SimpleNamespace(monotonic=lambda: clock.t,
                                                                sleep=lambda s: setattr(clock, "t", clock.t + s)))

    class Comfy:
        def __init__(self, free_mb):
            self.free_mb, self.polls, self.requests = free_mb, 0, []

        def submit(self, graph):
            return "job-1"

        def get_json(self, path, timeout=30):
            if path == "/system_stats":
                return {"devices": [{"vram_total": 8 << 30, "vram_free": 2 << 30}],
                        "system": {"ram_free": self.free_mb << 20, "ram_total": 32 << 30}}
            if path == "/queue":
                return {"queue_running": [], "queue_pending": []}
            self.polls += 1
            done = self.polls >= 3
            return {"job-1": {"status": {"completed": True, "status_str": "success"},
                              "outputs": {"9": {"images": [{"filename": "a.png"}]}}}} if done else {}

        def _request(self, method, path, data=None, headers=None, timeout=30):
            self.requests.append(path)
            return b"{}"

        def fetch_image(self, filename, subfolder="", image_type="temp"):
            return PNG

    assert imagegen.run_guarded(Comfy(free_mb=5000), {"1": {}}) == PNG                # 5 GB free: fine on a 32 GB PC
    short = Comfy(free_mb=3000)
    with pytest.raises(ImageGenError, match="ran short of memory"):
        imagegen.run_guarded(short, {"1": {}})
    assert "/interrupt" in short.requests


def test_a_running_built_in_picture_says_its_engine_and_time(tmp_path):
    from test_companion_images import PNG as REAL_PNG, FakeChecker, make_forge
    from core.avatars import AvatarStore
    forge_root = tmp_path / "forge"
    forge_root.mkdir()
    make_forge(forge_root)
    store = AvatarStore(tmp_path / "avatars", forge_root)
    avatar = store.import_from_forge("mara-bell-47ab97")
    comfy = EngineComfy(card_gb=12, ram_gb=32)
    comfy.result = REAL_PNG
    backend = imagegen.BuiltInBackend(comfy)
    seen = []
    original = backend.render

    def render(*args, **kwargs):
        rec = service._read(pid)
        seen.append({key: rec.get(key) for key in ("status", "engine", "expected_seconds", "slow")})
        return original(*args, **kwargs)

    backend.render = render
    service = photos.PhotoService(tmp_path / "photos", store, lambda level: backend, FakeChecker(ok=True), sync=True)
    pid = None
    original_save = service._save

    def save(rec):
        nonlocal pid
        pid = rec["id"]
        original_save(rec)

    service._save = save
    rec = service.create("in a cafe", avatar_id=avatar["id"])
    assert seen == [{"status": "running", "engine": "SenseNova U1.6", "expected_seconds": 59, "slow": True}]
    public = service.public(service._read(rec["id"]))
    assert (public["engine"], public["expected_seconds"], public["slow"]) == ("SenseNova U1.6", 59, True)
    assert public["status"] == "ready"
    from core import picture_label
    assert picture_label.labels(service._png(rec["id"]).read_bytes())["fels:models"] == '["SenseNova U1.6"]'
