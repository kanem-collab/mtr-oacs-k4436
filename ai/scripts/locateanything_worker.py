"""LocateAnything-3B worker (from NVIDIA model card).

https://huggingface.co/nvidia/LocateAnything-3B
"""

from __future__ import annotations

import re

import torch
from PIL import Image
from transformers import AutoModel, AutoProcessor, AutoTokenizer


class LocateAnythingWorker:
    """Load the model once and run grounding / detection queries."""

    def __init__(
        self,
        model_path: str,
        device: str = "cuda",
        dtype: torch.dtype = torch.bfloat16,
        load_in_4bit: bool | None = None,
    ) -> None:
        self.device = device
        self.dtype = dtype

        if load_in_4bit is None and device == "cuda" and torch.cuda.is_available():
            vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
            load_in_4bit = vram_gb < 12.0

        self.tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
        self.processor = AutoProcessor.from_pretrained(model_path, trust_remote_code=True)

        load_kwargs: dict = {
            "trust_remote_code": True,
            "low_cpu_mem_usage": True,
            "device_map": "auto" if device == "cuda" else None,
        }
        if load_in_4bit and device == "cuda":
            from transformers import BitsAndBytesConfig

            load_kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=dtype,
                bnb_4bit_use_double_quant=True,
                bnb_4bit_quant_type="nf4",
            )
        else:
            load_kwargs["dtype"] = dtype

        self.model = AutoModel.from_pretrained(model_path, **load_kwargs)
        if device != "cuda":
            self.model = self.model.to(device)
        self.model.eval()

    @torch.no_grad()
    def predict(
        self,
        image: Image.Image,
        question: str,
        generation_mode: str = "hybrid",
        max_new_tokens: int = 2048,
        temperature: float = 0.3,
        verbose: bool = False,
    ) -> dict:
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": image},
                    {"type": "text", "text": question},
                ],
            }
        ]

        text = self.processor.py_apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        images, videos = self.processor.process_vision_info(messages)
        inputs = self.processor(
            text=[text], images=images, videos=videos, return_tensors="pt"
        )
        model_device = next(self.model.parameters()).device
        inputs = inputs.to(model_device)

        pixel_values = inputs["pixel_values"]
        if pixel_values.dtype != self.dtype and pixel_values.dtype != torch.float16:
            pixel_values = pixel_values.to(dtype=self.dtype)
        input_ids = inputs["input_ids"]
        image_grid_hws = inputs.get("image_grid_hws", None)

        response = self.model.generate(
            pixel_values=pixel_values,
            input_ids=input_ids,
            attention_mask=inputs["attention_mask"],
            image_grid_hws=image_grid_hws,
            tokenizer=self.tokenizer,
            max_new_tokens=max_new_tokens,
            use_cache=True,
            generation_mode=generation_mode,
            temperature=temperature,
            do_sample=temperature > 0,
            top_p=0.9,
            repetition_penalty=1.1,
            verbose=verbose,
        )

        result: dict = {"answer": response[0] if isinstance(response, tuple) else response}
        if isinstance(response, tuple) and len(response) >= 3:
            result["history"] = response[1]
            result["stats"] = response[2]
        return result

    def ground_single(self, image: Image.Image, phrase: str, **kwargs) -> dict:
        prompt = f"Locate a single instance that matches the following description: {phrase}."
        return self.predict(image, prompt, **kwargs)

    @staticmethod
    def parse_boxes(answer: str, image_width: int, image_height: int) -> list[dict]:
        """Parse <box><x1><y1><x2><y2></box> tokens (coords normalized 0-1000)."""
        boxes: list[dict] = []
        for m in re.finditer(r"<box><(\d+)><(\d+)><(\d+)><(\d+)></box>", answer):
            x1, y1, x2, y2 = [int(g) for g in m.groups()]
            px1 = int(x1 / 1000 * image_width)
            py1 = int(y1 / 1000 * image_height)
            px2 = int(x2 / 1000 * image_width)
            py2 = int(y2 / 1000 * image_height)
            boxes.append(
                {
                    "box_norm_xyxy": [x1, y1, x2, y2],
                    "pixels_xyxy": [px1, py1, px2, py2],
                }
            )
        return boxes
