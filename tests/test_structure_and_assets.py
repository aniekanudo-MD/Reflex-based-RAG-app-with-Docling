from types import SimpleNamespace

from PIL import Image

from RAG_app.core.assets import AssetStore, reset_asset_store, set_asset_store
from RAG_app.core.structure import DocumentStructureVisualizer


class FakeImage:
    def __init__(self, pil):
        self.pil_image = pil


class FakeProv:
    def __init__(self, page_no=1):
        self.page_no = page_no
        self.bbox = SimpleNamespace(l=1.0, t=2.0, r=3.0, b=4.0)


def make_doc():
    pil = Image.new("RGB", (4, 4), color=(255, 0, 0))
    heading = SimpleNamespace(label="section_header", text="<script>alert(1)</script>", prov=[FakeProv(2)])
    title = SimpleNamespace(label="title", text="Intro", prov=[FakeProv(1)])
    table = SimpleNamespace(
        prov=[FakeProv(2)],
        caption_text="<img src=x onerror=alert(1)>",
        export_to_dataframe=lambda doc=None: _frame(),
    )
    picture = SimpleNamespace(prov=[FakeProv(2)], caption_text="Fig 1", image=FakeImage(pil))
    return SimpleNamespace(
        pages={1: object(), 2: object()},
        texts=[title, heading],
        tables=[table],
        pictures=[picture],
    )


def _frame():
    import pandas as pd

    return pd.DataFrame(
        {
            "Col <b>": ["<script>x</script>"],
            "Other": ["<img src=x onerror=alert(1)>"],
        }
    )


def test_export_structure_is_structured_not_raw_html():
    store = AssetStore(ttl_seconds=60)
    set_asset_store(store)
    try:
        vis = DocumentStructureVisualizer([{"doc": make_doc(), "filename": "a.pdf", "page_offset": 0}])
        out = vis.export_full_structure()

        assert "hierarchy_html" not in out
        assert "tables_html" not in out
        assert out["summary"]["num_pages"] == 2
        assert out["summary"]["num_tables"] == 1
        assert out["summary"]["num_pictures"] == 1

        hierarchy = out["hierarchy"]
        assert [h["text"] for h in hierarchy] == ["Intro", "<script>alert(1)</script>"]
        assert all(h["page"] >= 1 for h in hierarchy)

        table = out["tables"][0]
        assert table["columns"] == ["Col <b>", "Other"]
        assert table["caption"] == "<img src=x onerror=alert(1)>"
        assert table["rows"] == [["<script>x</script>", "<img src=x onerror=alert(1)>"]]
        assert "html" not in table

        picture = out["pictures"][0]
        assert "image_data" not in picture
        assert picture["image_asset_id"]
        asset = store.get(picture["image_asset_id"])
        assert asset is not None
        assert asset.media_type == "image/png"
        assert asset.data.startswith(b"\x89PNG")
    finally:
        reset_asset_store()


def test_asset_store_ttl_and_max_size():
    now = [0.0]
    store = AssetStore(ttl_seconds=10, max_bytes=10, clock=lambda: now[0])
    aid = store.put(b"12345")
    assert store.get(aid).data == b"12345"

    try:
        store.put(b"x" * 11)
        raise AssertionError("expected size error")
    except ValueError:
        pass

    now[0] = 11.0
    assert store.get(aid) is None


class FakeRedis:
    def __init__(self):
        self.hashes = {}
        self.expires = {}
        self.pipeline_calls = []

    def pipeline(self):
        fake = self

        class Pipe:
            def __init__(self):
                self.ops = []

            def hset(self, key, mapping):
                fake.hashes[key] = dict(mapping)
                self.ops.append(("hset", key))

            def expire(self, key, ttl):
                fake.expires[key] = ttl
                self.ops.append(("expire", key))

            def execute(self):
                fake.pipeline_calls.extend(self.ops)

        return Pipe()

    def hgetall(self, key):
        return {k.encode(): (v.encode() if isinstance(v, str) else v) for k, v in self.hashes.get(key, {}).items()}

    def delete(self, *keys):
        for key in keys:
            self.hashes.pop(key, None)

    def scan_iter(self, match=None, count=None):
        prefix = match.replace("*", "") if match else ""
        return [key for key in list(self.hashes) if key.startswith(prefix)]


def test_redis_asset_store_shared_cross_process_semantics():
    from RAG_app.core.assets import RedisAssetStore

    client = FakeRedis()
    store = RedisAssetStore(ttl_seconds=60, client=client)
    asset_id = store.put(b"png-bytes", media_type="image/png")
    key = f"rag:asset:{asset_id}"
    assert client.expires[key] == 60
    assert client.hashes[key]["data"] == b"png-bytes"

    asset = store.get(asset_id)
    assert asset is not None
    assert asset.data == b"png-bytes"
    assert asset.media_type == "image/png"

    store.delete(asset_id)
    assert store.get(asset_id) is None
