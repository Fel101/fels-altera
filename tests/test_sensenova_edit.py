"""The built-in picture engine is SenseNova U1.6 (Apache-2.0), in place of Mage-Flow-Edit (released for research only).

No GPU or ComfyUI is needed: the graph is checked against the ComfyUI template "SenseNova U1.6: Image Edit" (the one NPC Forge
1.2 transcribes), and ComfyUI is replaced by a fake that records what it is sent.
"""
import pytest

from core import imagegen
from core.imagegen import ImageGenError

PNG = b"\x89PNG\r\n\x1a\nfake-image"


def nodes(graph):
    by_class = {}
    for node in graph.values():
        by_class.setdefault(node["class_type"], []).append(node["inputs"])
    return by_class


def test_the_built_in_graph_is_the_sensenova_edit_template_with_its_self_correction():
    graph = imagegen.edit_graph(imagegen.DEFAULT_MODELS, ["face.png", "body.png"], "a scene", 7, size=(832, 1216),
                                negative="blurry")
    found = nodes(graph)
    assert found["CheckpointLoaderSimple"] == [{"ckpt_name": "sensenova_u1.6_8b_mot_int8_convrot.safetensors"}]
    assert found["LoraLoaderModelOnly"][0]["lora_name"] == "sensenova_u1.6_8b_mot_8step_lora_bf16.safetensors"
    assert sorted(text["text"] for text in found["CLIPTextEncode"]) == ["a scene", "blurry"]
    references = found["HiDreamO1ReferenceImages"][0]
    # both references, as flat keys counted from 1 (a nested dict is dropped by ComfyUI without a word)
    assert sorted(key for key in references if key.startswith("images")) == ["images.image_1", "images.image_2"]
    assert [load["image"] for load in found["LoadImage"]] == ["face.png", "body.png"]
    # each reference keeps its own shape; only the picture is drawn at the size asked for
    assert all(scale["megapixels"] == 1.0 for scale in found["ImageScaleToTotalPixels"]) and "ImageScale" not in found
    assert found["EmptyHiDreamO1LatentImage"][0] == {"width": 832, "height": 1216, "batch_size": 1}
    loop = found["StartLoop"][0]
    assert loop["mode.num_iterations"] == imagegen.SENSENOVA_PASSES == 5
    assert found["SenseNovaConditioning"][0]["task"] == "self-correction"
    sampler = found["KSampler"][0]
    assert (sampler["seed"], sampler["steps"], sampler["cfg"], sampler["sampler_name"], sampler["scheduler"]) == (
        7, 8, 1.0, "euler", "simple")                                       # the 8-step LoRA's own setting
    assert graph[sampler["model"][0]]["class_type"] == "LoraLoaderModelOnly"
    assert found["EndLoop"][0]["termination0"] == ["16", 1]                 # it stops when it asks for no further picture
    assert found["PreviewImage"][0]["images"] == ["42", 1]
    assert not any("Mage" in node["class_type"] or "MOSS" in node["class_type"] for node in graph.values())


def test_a_picture_takes_one_to_four_references():
    assert len(nodes(imagegen.edit_graph(imagegen.DEFAULT_MODELS, "face.png", "p", 1))["LoadImage"]) == 1
    for refs in ([], [f"r{i}.png" for i in range(5)]):
        with pytest.raises(ImageGenError, match="1 to 4 reference pictures"):
            imagegen.edit_graph(imagegen.DEFAULT_MODELS, refs, "p", 1)


def test_comfyui_health_names_each_sensenova_file_it_does_not_have(monkeypatch):
    comfy = imagegen.Comfy()
    have = {"checkpoints": [], "loras": ["sensenova_u1.6_8b_mot_8step_lora_bf16.safetensors"],
            "diffusion_models": ["mage_flow_edit_int8_convrot.safetensors"]}
    asked = []

    def get_json(path, timeout=30):
        asked.append(path)
        return {} if path == "/system_stats" else have[path.rsplit("/", 1)[1]]

    monkeypatch.setattr(comfy, "get_json", get_json)
    assert comfy.health() == {"online": True, "missing": ["checkpoints/sensenova_u1.6_8b_mot_int8_convrot.safetensors"]}
    assert "/models/diffusion_models" not in asked                          # Mage-Flow's files are not looked for
    have["checkpoints"].append("sensenova_u1.6_8b_mot_int8_convrot.safetensors")
    assert comfy.health() == {"online": True, "missing": []}


class FakeComfy:
    models = imagegen.DEFAULT_MODELS

    def __init__(self):
        self.uploads, self.graphs = [], []

    def upload_image(self, png, filename, image_type="temp", subfolder="altera"):
        self.uploads.append((filename, png))
        return f"{filename} [temp]"

    def run(self, graph, timeout=900):
        self.graphs.append(graph)
        return PNG

    def get_json(self, path, timeout=30):              # a 32 GB card with both engines' files: "auto" picks SenseNova
        if path == "/system_stats":
            return {"devices": [{"vram_total": 32 << 30, "vram_free": 30 << 30}], "system": {"ram_free": 40 << 30, "ram_total": 64 << 30}}
        folder = path.rsplit("/", 1)[1]
        return [name for (f, key) in imagegen.ENGINE_FILES["sensenova"] + imagegen.ENGINE_FILES["moss"] if f == folder
                for name in [self.models[key]]]


def test_the_built_in_backend_uploads_the_references_and_keeps_the_loras_steps_and_guidance():
    comfy = FakeComfy()
    # a config.yaml from Altera 1.1 set cfg for Mage-Flow-Edit; SenseNova's 8-step LoRA is drawn at guidance 1 regardless
    backend = imagegen.backend_factory({"imagegen": {"cfg": 4.0}}, ".", comfy=comfy)("off")
    assert isinstance(backend, imagegen.BuiltInBackend) and backend.setting == "auto"
    assert backend.render([PNG + b"face", PNG + b"body"], "a scene", "blurry", 11, (768, 1024), 30) == PNG
    assert backend.last_engine == "sensenova" and backend.name == "sensenova-u1.6-edit"
    assert [png for _, png in comfy.uploads] == [PNG + b"face", PNG + b"body"]
    found = nodes(comfy.graphs[0])
    assert [load["image"] for load in found["LoadImage"]] == [f"{name} [temp]" for name, _ in comfy.uploads]
    assert (found["KSampler"][0]["cfg"], found["KSampler"][0]["steps"], found["KSampler"][0]["seed"]) == (1.0, 8, 11)
    assert found["EmptyHiDreamO1LatentImage"][0]["width"] == 768 and found["EmptyHiDreamO1LatentImage"][0]["height"] == 1024
