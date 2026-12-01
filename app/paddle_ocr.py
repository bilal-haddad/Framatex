"""PaddleOCR adapter loaded only by the isolated document worker subprocess."""


class PaddleReader:
    def __init__(self):
        from paddleocr import PaddleOCR

        self.reader = PaddleOCR(
            device="cpu", cpu_threads=2, enable_mkldnn=False,
            text_detection_model_name="PP-OCRv5_mobile_det",
            text_recognition_model_name="latin_PP-OCRv5_mobile_rec",
            use_doc_orientation_classify=True, use_doc_unwarping=False, use_textline_orientation=True,
            text_rec_score_thresh=.5,
        )

    def read(self, image):
        import numpy as np
        from PIL import ImageOps

        rgb = ImageOps.exif_transpose(image).convert("RGB")
        bgr = np.ascontiguousarray(np.asarray(rgb)[:, :, ::-1])
        return "\n".join(word for result in self.reader.predict(bgr) for word in result["rec_texts"])
