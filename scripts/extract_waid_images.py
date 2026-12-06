"""
Concatena os CSVs divididos da base WAID (Petrobras), salva os arrays prontos
para ML em waid_processed/*.npz e gera imagens PNG reais dos 5 poços em
waid_images/*.png (visão geral, recorte 1:1 de alta resolução e comparativo).

Uso:
    python scripts/extract_waid_images.py

Licença dos dados WAID: CC BY 4.0 (Petrobras).
"""

import json
import os
import struct
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
IMG_DIR = ROOT / "waid" / "dataset" / "img"
OUT_IMG = ROOT / "waid_images"
OUT_NPZ = ROOT / "waid_processed"

WELLS = [
    ("antilope25", "ANTILOPE-25"),
    ("antilope37", "ANTILOPE-37"),
    ("botorosa47", "BOTOROSA-47"),
    ("coala88", "COALA-88"),
    ("tatu22", "TATU-22"),
]


def build_acoustic_lut() -> np.ndarray:
    """Mapa de cores geofísico clássico (marrom escuro -> âmbar -> creme)."""
    stops = np.array(
        [
            [18, 9, 6],
            [92, 40, 14],
            [186, 98, 28],
            [236, 168, 72],
            [255, 236, 188],
        ],
        dtype=np.float32,
    )
    t = np.linspace(0, len(stops) - 1, 256)
    idx = np.clip(np.floor(t).astype(int), 0, len(stops) - 2)
    frac = (t - idx)[:, None]
    lut = stops[idx] * (1.0 - frac) + stops[idx + 1] * frac
    return np.clip(np.round(lut), 0, 255).astype(np.uint8)


LUT = build_acoustic_lut()
NAN_COLOR = np.array([38, 68, 112], dtype=np.uint8)  # azul-acinzentado para lacunas


def write_png_rgb(path: Path, rgb: np.ndarray) -> None:
    """Grava um array uint8 (H, W, 3) em PNG sem dependências externas."""
    h, w, c = rgb.shape
    assert c == 3 and rgb.dtype == np.uint8

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw_rows = np.concatenate(
        [np.zeros((h, 1), dtype=np.uint8), rgb.reshape(h, w * 3)], axis=1
    ).tobytes()
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw_rows, level=6))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png_bytes)


def load_well_amp(well_id: str) -> tuple[np.ndarray, np.ndarray]:
    """Lê e concatena todos os CSVs *_AMPxx.csv de um poço em ordem."""
    files = sorted(IMG_DIR.glob(f"{well_id}_AMP*.csv"))
    if not files:
        raise FileNotFoundError(f"Nenhum arquivo {well_id}_AMP*.csv encontrado em {IMG_DIR}")

    dfs = []
    cols = None
    for idx, fpath in enumerate(files):
        if idx == 0:
            df = pd.read_csv(
                fpath,
                sep=";",
                decimal=",",
                index_col=0,
                na_values=[-9999, -9999.0, "-9999", "-9999,0"],
                skip_blank_lines=True,
                dtype=np.float32,
            )
            cols = df.columns
        else:
            df = pd.read_csv(
                fpath,
                sep=";",
                decimal=",",
                header=None,
                index_col=0,
                na_values=[-9999, -9999.0, "-9999", "-9999,0"],
                skip_blank_lines=True,
                dtype=np.float32,
            )
            df.columns = cols
        dfs.append(df)

    full = pd.concat(dfs, axis=0)
    # Remove linhas completamente vazias no índice, se houver
    full = full[~full.index.isna()]
    depths = full.index.to_numpy(dtype=np.float64)
    amp = full.to_numpy(dtype=np.float32)
    # Garante que qualquer valor <= -9990 vire NaN
    amp[amp <= -9990.0] = np.nan
    return depths, amp


def to_rgb(arr: np.ndarray, vmin: float, vmax: float) -> np.ndarray:
    """Converte matriz 2D float32 (com NaNs) para imagem RGB uint8."""
    nan_mask = np.isnan(arr)
    norm = (arr - vmin) / max(vmax - vmin, 1e-6)
    norm = np.clip(np.nan_to_num(norm, nan=0.0), 0.0, 1.0)
    idx = np.round(norm * 255.0).astype(np.uint8)
    rgb = LUT[idx]
    rgb[nan_mask] = NAN_COLOR
    return rgb


def downsample_height(arr: np.ndarray, target_h: int) -> np.ndarray:
    """Reduz altura por média em blocos ignorando NaN (mantém NaN se o bloco for >50% NaN)."""
    h, w = arr.shape
    if h <= target_h:
        return arr
    edges = np.linspace(0, h, target_h + 1, dtype=int)
    out = np.empty((target_h, w), dtype=np.float32)
    for i in range(target_h):
        block = arr[edges[i] : edges[i + 1]]
        valid = ~np.isnan(block)
        cnt = valid.sum(axis=0)
        s = np.where(valid, block, 0.0).sum(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = s / cnt
        mean[cnt < (block.shape[0] * 0.5)] = np.nan
        out[i] = mean
    return out


def pick_interesting_window(amp: np.ndarray, win: int = 1000) -> int:
    """Escolhe uma janela de `win` linhas com alta variância e poucos NaNs para o zoom 1:1."""
    h = amp.shape[0]
    if h <= win:
        return 0
    best_start = h // 3
    best_score = -1.0
    step = max(200, (h - win) // 40)
    for start in range(0, h - win, step):
        seg = amp[start : start + win]
        nan_frac = np.isnan(seg).mean()
        if nan_frac > 0.25:
            continue
        std = float(np.nanstd(seg))
        # Pequeno bônus se tiver alguma textura/contraste forte
        score = std * (1.0 - nan_frac)
        if score > best_score:
            best_score = score
            best_start = start
    return best_start


def main() -> None:
    OUT_IMG.mkdir(parents=True, exist_ok=True)
    OUT_NPZ.mkdir(parents=True, exist_ok=True)

    summary = []
    overview_panels = []
    t0 = time.time()

    for well_id, well_label in WELLS:
        tw = time.time()
        print(f"Processando {well_label} ({well_id})...")
        depths, amp = load_well_amp(well_id)

        valid_vals = amp[~np.isnan(amp)]
        p2, p50, p98 = np.percentile(valid_vals, [2, 50, 98]).tolist()
        nan_pct = float(np.isnan(amp).mean() * 100.0)
        dz = float(np.median(np.diff(depths))) if len(depths) > 1 else 0.0

        # 1. Salva array processado em .npz para treino rápido em PyTorch
        npz_path = OUT_NPZ / f"{well_id}.npz"
        np.savez_compressed(npz_path, depth=depths, amp=amp)

        # 2. Gera visão geral do poço inteiro (altura 1600, largura 2x = 360px)
        ov_arr = downsample_height(amp, target_h=1600)
        ov_rgb = to_rgb(ov_arr, p2, p98)
        ov_rgb = np.repeat(ov_rgb, 2, axis=1)  # 180 -> 360 px de largura
        ov_path = OUT_IMG / f"{well_id}_overview.png"
        write_png_rgb(ov_path, ov_rgb)
        overview_panels.append(ov_rgb)

        # 3. Gera recorte de alta resolução (1000 linhas ≈ 5 metros, largura 2x = 360px)
        win = min(1000, amp.shape[0])
        start = pick_interesting_window(amp, win=win)
        zoom_arr = amp[start : start + win]
        zoom_rgb = to_rgb(zoom_arr, p2, p98)
        zoom_rgb = np.repeat(zoom_rgb, 2, axis=1)
        zoom_path = OUT_IMG / f"{well_id}_zoom.png"
        write_png_rgb(zoom_path, zoom_rgb)

        info = {
            "well_id": well_id,
            "well_label": well_label,
            "rows_depth": int(amp.shape[0]),
            "cols_azimuth": int(amp.shape[1]),
            "depth_min_m": round(float(depths[0]), 2),
            "depth_max_m": round(float(depths[-1]), 2),
            "depth_span_m": round(float(depths[-1] - depths[0]), 2),
            "depth_step_m": round(dz, 5),
            "amp_p2_db": round(p2, 2),
            "amp_median_db": round(p50, 2),
            "amp_p98_db": round(p98, 2),
            "missing_pct": round(nan_pct, 3),
            "zoom_depth_range_m": [
                round(float(depths[start]), 2),
                round(float(depths[start + win - 1]), 2),
            ],
            "overview_png": str(ov_path.relative_to(ROOT)),
            "zoom_png": str(zoom_path.relative_to(ROOT)),
            "npz_file": str(npz_path.relative_to(ROOT)),
        }
        summary.append(info)
        print(
            f"  OK ({time.time() - tw:.1f}s) | {info['rows_depth']}x{info['cols_azimuth']} | "
            f"{info['depth_min_m']}–{info['depth_max_m']} m ({info['depth_span_m']} m) | "
            f"lacunas reais: {info['missing_pct']}%"
        )

    # 4. Gera comparativo lado a lado dos 5 poços
    sep = np.full((1600, 12, 3), 18, dtype=np.uint8)
    combined = []
    for i, panel in enumerate(overview_panels):
        if i > 0:
            combined.append(sep)
        combined.append(panel)
    grid_rgb = np.concatenate(combined, axis=1)
    write_png_rgb(OUT_IMG / "todos_os_5_pocos_overview.png", grid_rgb)

    (OUT_IMG / "resumo_pocos.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\nConcluído em {time.time() - t0:.1f}s! Imagens salvas em: {OUT_IMG}")


if __name__ == "__main__":
    main()
