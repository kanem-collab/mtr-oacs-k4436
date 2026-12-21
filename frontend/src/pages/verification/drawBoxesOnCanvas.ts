import type { EquipmentDetectionBox } from "../../api";

export function drawEquipmentBoxesOnCanvas(
  ctx: CanvasRenderingContext2D,
  boxes: EquipmentDetectionBox[],
  width: number,
  height: number,
): void {
  const scale = Math.max(1, width / 640);
  const lineW = 2 * scale;
  const fontPx = Math.round(Math.max(11, 12 * scale));
  const labelH = fontPx + 6;

  for (const box of boxes) {
    const [cx, cy, w, h] = box.xywh_norm;
    const left = (cx - w / 2) * width;
    const top = (cy - h / 2) * height;
    const bw = w * width;
    const bh = h * height;
    const isNeutral = box.class_name === "neutral section";
    const stroke = isNeutral ? "#faad14" : "#52c41a";
    const fill = isNeutral ? "rgba(250, 173, 20, 0.95)" : "rgba(82, 196, 26, 0.92)";
    const label = `${box.class_name} ${(box.confidence * 100).toFixed(0)}%`;

    ctx.strokeStyle = stroke;
    ctx.lineWidth = lineW;
    ctx.strokeRect(left, top, bw, bh);

    ctx.font = `bold ${fontPx}px system-ui, sans-serif`;
    const tw = ctx.measureText(label).width;
    const labelTop = Math.max(0, top - labelH);
    ctx.fillStyle = fill;
    ctx.fillRect(left, labelTop, tw + 10, labelH);
    ctx.fillStyle = "#fff";
    ctx.textBaseline = "middle";
    ctx.fillText(label, left + 5, labelTop + labelH / 2);
  }
}