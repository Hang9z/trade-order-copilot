"""Generate demo assets under <repo_root>/demo_assets/:
1. demo_delivery_note_cement.png  - Simulated paper delivery receipt with Chinese font, table & red stamp
2. demo_batch_orders.xlsx        - 5-row mixed batch import Excel workbook

Usage:
    python scripts/generate_demo_assets.py
"""

import math
import random
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_ASSETS_DIR = REPO_ROOT / "demo_assets"

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
    r"C:\Windows\Fonts\NotoSansSC-VF.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansSC-Regular.otf",
]


def _resolve_chinese_font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    raise RuntimeError("未找到可用的中文字体文件，无法渲染中文发货签收单图片")


def _draw_red_stamp(base_img: Image.Image, center: tuple[int, int], radius: int = 110) -> None:
    """Draw a semi-transparent circular Chinese company seal onto base_img."""
    overlay = Image.new("RGBA", base_img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    cx, cy = center
    stamp_color = (205, 32, 32, 165)

    # Outer & inner ring
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=stamp_color, width=5)
    draw.ellipse(
        (cx - radius + 10, cy - radius + 10, cx + radius - 10, cy + radius - 10),
        outline=stamp_color,
        width=2,
    )

    # 5-point star in center
    star_r = int(radius * 0.28)
    inner_r = int(star_r * 0.38)
    star_pts = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        r = star_r if i % 2 == 0 else inner_r
        star_pts.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    draw.polygon(star_pts, fill=stamp_color)

    # Company & seal text
    font_small = _resolve_chinese_font(17)
    font_sub = _resolve_chinese_font(16)
    top_text = "安徽海螺水泥销售"
    bottom_text = "发货专用章"
    draw.text((cx, cy - radius + 44), top_text, fill=stamp_color, font=font_small, anchor="mm")
    draw.text((cx, cy + radius - 38), bottom_text, fill=stamp_color, font=font_sub, anchor="mm")

    merged = Image.alpha_composite(base_img.convert("RGBA"), overlay)
    base_img.paste(merged.convert("RGB"))


def generate_delivery_note_png(output_path: Path) -> None:
    width, height = 1400, 960
    img = Image.new("RGB", (width, height), (250, 248, 242))
    draw = ImageDraw.Draw(img)

    # Subtle paper micro-noise (deterministic seed)
    rng = random.Random(20261210)
    pixels = img.load()
    for _ in range(18000):
        x = rng.randint(0, width - 1)
        y = rng.randint(0, height - 1)
        delta = rng.randint(-10, 6)
        r, g, b = pixels[x, y]
        pixels[x, y] = (
            max(0, min(255, r + delta)),
            max(0, min(255, g + delta)),
            max(0, min(255, b + delta)),
        )

    font_title = _resolve_chinese_font(40)
    font_subtitle = _resolve_chinese_font(24)
    font_body = _resolve_chinese_font(23)
    font_header = _resolve_chinese_font(22)
    font_note = _resolve_chinese_font(20)

    ink = (28, 32, 38)
    muted = (85, 92, 102)
    line_color = (45, 52, 64)

    # Outer paper border
    draw.rectangle((48, 42, width - 48, height - 42), outline=(180, 185, 195), width=2)

    # Header
    draw.text((width // 2, 95), "安徽海螺水泥销售有限公司 发货签收单", fill=ink, font=font_title, anchor="mm")
    draw.text((width // 2, 145), "DELIVERY & RECEIPT NOTE (纸质回执联)", fill=muted, font=font_subtitle, anchor="mm")
    draw.line((80, 175, width - 80, 175), fill=line_color, width=3)

    # Metadata grid
    draw.text((90, 205), "单据流水号：DN-20261210-042", fill=ink, font=font_body)
    draw.text((860, 205), "发货日期：2026-12-10", fill=ink, font=font_body)

    draw.text((90, 250), "合同编号：2026-CG-042", fill=ink, font=font_body)
    draw.text((860, 250), "采购单位：科技城项目", fill=ink, font=font_body)

    draw.text((90, 295), "送货地址：科技城混凝土搅拌站", fill=ink, font=font_body)
    draw.text((860, 295), "业务模式：直发 / 国内传统贸易", fill=ink, font=font_body)

    # Table geometry
    table_left = 85
    table_top = 360
    col_widths = [90, 270, 210, 150, 110, 190, 210]  # sum = 1230 -> right = 1315
    row_heights = [62, 78, 70]
    table_right = table_left + sum(col_widths)
    table_bottom = table_top + sum(row_heights)

    # Header fill
    draw.rectangle((table_left, table_top, table_right, table_top + row_heights[0]), fill=(234, 239, 245))

    # Horizontal lines
    y_cursor = table_top
    for h in row_heights:
        draw.line((table_left, y_cursor, table_right, y_cursor), fill=line_color, width=2)
        y_cursor += h
    draw.line((table_left, table_bottom, table_right, table_bottom), fill=line_color, width=2)

    # Vertical lines (inner column dividers stop before the merged summary row)
    sum_top = table_top + row_heights[0] + row_heights[1]
    x_cursor = table_left
    for idx, w in enumerate(col_widths):
        col_bottom = table_bottom if idx in (0, len(col_widths) - 1) else sum_top
        draw.line((x_cursor, table_top, x_cursor, col_bottom), fill=line_color, width=2)
        x_cursor += w
    draw.line((table_right, table_top, table_right, table_bottom), fill=line_color, width=2)

    headers = ["序号", "物资名称", "规格/品牌", "数量", "单位", "含税单价(元)", "总金额(元)"]
    row1 = ["1", "42.5 水泥", "海螺 散装", "500", "吨", "440.00", "220,000.00"]

    def draw_row(values: list[str], top_y: int, row_h: int, fnt: ImageFont.FreeTypeFont) -> None:
        xc = table_left
        cy = top_y + row_h // 2
        for val, cw in zip(values, col_widths):
            draw.text((xc + cw // 2, cy), val, fill=ink, font=fnt, anchor="mm")
            xc += cw

    draw_row(headers, table_top, row_heights[0], font_header)
    draw_row(row1, table_top + row_heights[0], row_heights[1], font_body)

    # Total summary row inside table
    draw.text((table_left + 30, sum_top + 35), "合计金额（人民币）：贰拾贰万元整", fill=ink, font=font_body, anchor="lm")
    draw.text((table_right - 105, sum_top + 35), "¥ 220,000.00", fill=ink, font=font_header, anchor="mm")

    # Notes & signatures
    draw.text((90, 635), "备注：随车附出厂检验报告及过磅单，收货方核对数量与含税金额后签章确认。", fill=muted, font=font_note)
    draw.text((90, 740), "发货方经办人：周经理", fill=ink, font=font_body)
    draw.text((520, 740), "承运车辆：皖A·88291", fill=ink, font=font_body)
    draw.text((920, 740), "收货单位签收：____________", fill=ink, font=font_body)
    draw.text((920, 800), "签收日期：2026年12月10日", fill=ink, font=font_body)

    # Red stamp on bottom signature area (does not obscure table numbers or handler name)
    _draw_red_stamp(img, center=(400, 805), radius=102)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG")


def generate_batch_excel(output_path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "批量提单导入"

    headers = [
        "合同编号",
        "订单类型",
        "物料名称/俗称",
        "数量",
        "单位",
        "含税单价(元)",
        "交货日期",
        "备注",
    ]
    rows = [
        ["2026-WZ-089", "sales", "HRB400E 螺纹钢", 100, "吨", 3800, "2026-12-20", "正常有效行1：科技城一号工地用钢"],
        ["2026-WZ-105", "sales", "12厚普板", 50, "吨", 4150, "2026-12-22", "正常有效行2：滨江枢纽钢板采购"],
        ["2026-XX-999", "sales", "5-25碎石", 200, "吨", 115, "2026-12-25", "异常测试行：合同号不存在"],
        ["2026-WZ-089", "sales", "一二石子", 300, "吨", None, "2026-12-26", "异常测试行：单价缺失"],
        ["2026-CG-042", "purchase", "42.5 水泥", 500, "吨", 440, "2026-12-28", "超额测试行：金额22万大于剩余额度15万"],
    ]

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(name="Microsoft YaHei", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Microsoft YaHei", size=10)
    thin_side = Side(style="thin", color="D0D7DE")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    ws.row_dimensions[1].height = 28

    for r_idx, row_data in enumerate(rows, start=2):
        ws.append(row_data)
        ws.row_dimensions[r_idx].height = 22
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.font = body_font
            cell.border = border
            cell.alignment = Alignment(
                horizontal="right" if c_idx in (4, 6) else "center" if c_idx in (1, 2, 5, 7) else "left",
                vertical="center",
            )

    col_widths = [18, 12, 22, 12, 10, 16, 15, 42]
    for idx, width in enumerate(col_widths, start=1):
        col_letter = ws.cell(row=1, column=idx).column_letter
        ws.column_dimensions[col_letter].width = width

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)


def main() -> None:
    png_path = DEMO_ASSETS_DIR / "demo_delivery_note_cement.png"
    xlsx_path = DEMO_ASSETS_DIR / "demo_batch_orders.xlsx"
    generate_delivery_note_png(png_path)
    generate_batch_excel(xlsx_path)
    print(f"已生成演示图片：{png_path} ({png_path.stat().st_size} bytes)")
    print(f"已生成批量导入表格：{xlsx_path} ({xlsx_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
