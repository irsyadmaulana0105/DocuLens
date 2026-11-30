from app.pipeline.ocr import OcrEngine
from app.schemas.ocr import OcrPage, OcrResult


class FakeEngine:
    name = "fake-1.0"

    def run(self, image: bytes) -> OcrResult:
        return OcrResult(engine=self.name, pages=[OcrPage(page_number=1)])


def test_fake_engine_satisfies_protocol() -> None:
    engine = FakeEngine()
    assert isinstance(engine, OcrEngine)
    assert engine.run(b"").engine == "fake-1.0"
