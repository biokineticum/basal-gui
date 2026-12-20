"""PDF extraction utilities inspired by biokineticum/kinesiology_analyzer_center."""

from __future__ import annotations

import re
from pathlib import Path
import pymupdf as fitz


BIODEX_METRIC_MAPPING = [
    ("Number of Reps", "Number of Reps", 4),
    ("Peak Torque (N-m)", "Peak Torque (N-m)", 6),
    ("Avg. Peak Torque (N-m)", "Avg. Peak Torque (N-m)", 4),
    ("Peak Torque/BW (%)", "Peak Torque/BW (%)", 4),
    ("Time to Peak Torque (msec)", "Time to Peak Torque (msec)", 4),
    ("Angle of Peak Torque (deg)", "Angle of Peak Torque (deg)", 4),
    ("Torque at 30 (deg)", "Torque at 30 (deg)", 6),
    ("Torque at 0.18 (sec)", "Torque at 0.18 (sec)", 6),
    ("CV (%)", "CV (%)", 4),
    ("Max. Rep Total Work (J)", "Max. Rep Total Work (J)", 6),
    ("Work/BW (%)", "Max. Rep Total Work/BW (J)", 4),
    ("Total Work (J)", "Total Work (J)", 6),
    ("Work First Third (J)", "Work First Third (J)", 4),
    ("Work Last Third (J)", "Work Last Third (J)", 4),
    ("Work Fatigue (%)", "Work Fatigue (%)", 4),
    ("Avg. Power (W)", "Avg. Power (W)", 6),
    ("Acceleration Time (msec)", "Acceleration Time (msec)", 4),
    ("Deceleration Time (msec)", "Deceleration Time (msec)", 4),
    ("ROM (deg)", "ROM (deg)", 2),
    ("AGON/ANTAG Ratio (%)", "AGON/ANTAG Ratio (%)", 2),
]

BIODEX_FIELDS = [
    "Number of Reps",
    "Avg. Peak Torque (N-m)",
    "Peak Torque (N-m)",
    "Deficit (%)",
    "Peak Torque/BW (%)",
    "Time to Peak Torque (msec)",
    "Angle of Peak Torque (deg)",
    "Torque at 30 (deg)",
    "Torque at 0.18 (sec)",
    "CV (%)",
    "Max. Rep Total Work (J)",
    "Max. Rep Total Work/BW (J)",
    "Total Work (J)",
    "Work First Third (J)",
    "Work Last Third (J)",
    "Work Fatigue (%)",
    "Avg. Power (W)",
    "Acceleration Time (msec)",
    "Deceleration Time (msec)",
    "ROM (deg)",
    "AGON/ANTAG Ratio (%)",
]


def parse_page_range(spec: str, total_pages: int) -> list[int]:
    """Parse a 1-based page range string (e.g. '1-3,5') into 0-based page indices."""
    cleaned = spec.strip()
    if not cleaned:
        return list(range(total_pages))

    indices: set[int] = set()
    for part in cleaned.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            bounds = part.split("-", 1)
            start_s, end_s = bounds[0].strip(), bounds[1].strip()
            if not start_s.isdigit() or not end_s.isdigit():
                raise ValueError(f"Nieprawidłowy zakres stron: '{part}'")
            start, end = int(start_s), int(end_s)
            if start < 1 or end < start:
                raise ValueError(f"Nieprawidłowy zakres stron: '{part}'")
            for p in range(start, min(end, total_pages) + 1):
                indices.add(p - 1)
        else:
            if not part.isdigit():
                raise ValueError(f"Nieprawidłowy numer strony: '{part}'")
            p = int(part)
            if 1 <= p <= total_pages:
                indices.add(p - 1)

    if not indices:
        raise ValueError(f"Brak stron w zakresie '{spec}' (dokument ma {total_pages} str.).")
    return sorted(indices)


def extract_layout_lines(page: fitz.Page) -> list[str]:
    """Extract text lines preserving table/row structure by grouping words by Y coordinate."""
    words = page.get_text("words")
    lines_dict: dict[int, list[tuple[float, str]]] = {}
    for w in words:
        y_val = round(w[1] / 12) * 12
        lines_dict.setdefault(y_val, []).append((w[0], w[4]))

    lines: list[str] = []
    for _, line_words in sorted(lines_dict.items()):
        line_text = " ".join(word for _, word in sorted(line_words, key=lambda x: x[0]))
        if line_text.strip():
            lines.append(line_text)
    return lines


def extract_pdf_layout_text(pdf_path: str | Path, page_spec: str = "") -> tuple[str, dict]:
    """Extract layout-preserved text from a PDF file."""
    path = Path(pdf_path)
    with fitz.open(str(path)) as doc:
        total_pages = len(doc)
        selected = parse_page_range(page_spec, total_pages)
        chunks: list[str] = []
        for idx in selected:
            lines = extract_layout_lines(doc[idx])
            page_text = "\n".join(lines) if lines else doc[idx].get_text("text").strip()
            chunks.append(f"--- Strona {idx + 1} ---\n{page_text}")

    meta = {
        "filename": path.name,
        "total_pages": total_pages,
        "loaded_pages": len(selected),
        "mode": "layout",
        "biodex_found": False,
    }
    return "\n\n".join(chunks).strip(), meta


def _parse_biodex_page(lines: list[str], page_num: int) -> list[dict[str, str]]:
    """Parse structured isokinetic metrics from a single Biodex report page."""
    player_name = "Brak"
    speed = "60"

    for line in lines:
        if "Patient Name:" in line:
            m = re.search(r"Patient Name:\s*(.*?)\s+(?:Date:|Gender:)", line)
            if m:
                player_name = m.group(1).strip()
            break

    for line in lines:
        m = re.search(r"Extension \((\d+) deg/s\)", line)
        if m:
            speed = m.group(1)
            break

    records: dict[str, dict[str, str]] = {
        "Extension_Left": {"Ruch": "Extension", "Strona": "Left"},
        "Extension_Right": {"Ruch": "Extension", "Strona": "Right"},
        "Flexion_Left": {"Ruch": "Flexion", "Strona": "Left"},
        "Flexion_Right": {"Ruch": "Flexion", "Strona": "Right"},
    }

    found_data = False
    for line in lines:
        clean_line = re.sub(r"\(Rep \d+\)", "", line).strip().replace("(N•m)", "(N-m)")
        for prefix, target_key, structure in BIODEX_METRIC_MAPPING:
            if not clean_line.startswith(prefix):
                continue
            nums = re.findall(r"-?\d+(?:\.\d+)?", clean_line.replace(prefix, "", 1))
            if structure == 6:
                if len(nums) >= 4:
                    found_data = True
                    records["Extension_Left"][target_key] = nums[0]
                    records["Extension_Right"][target_key] = nums[1]
                    if target_key == "Peak Torque (N-m)" and len(nums) >= 6:
                        records["Extension_Left"]["Deficit (%)"] = nums[2]
                        records["Extension_Right"]["Deficit (%)"] = nums[2]
                    if len(nums) >= 6:
                        records["Flexion_Left"][target_key] = nums[3]
                        records["Flexion_Right"][target_key] = nums[4]
                        if target_key == "Peak Torque (N-m)":
                            records["Flexion_Left"]["Deficit (%)"] = nums[5]
                            records["Flexion_Right"]["Deficit (%)"] = nums[5]
                    else:
                        records["Flexion_Left"][target_key] = nums[2]
                        records["Flexion_Right"][target_key] = nums[3]
                elif len(nums) >= 2:
                    found_data = True
                    records["Extension_Left"][target_key] = nums[0]
                    records["Extension_Right"][target_key] = nums[1]
            elif structure == 4:
                if len(nums) >= 4:
                    found_data = True
                    records["Extension_Left"][target_key] = nums[0]
                    records["Extension_Right"][target_key] = nums[1]
                    records["Flexion_Left"][target_key] = nums[2]
                    records["Flexion_Right"][target_key] = nums[3]
                elif len(nums) >= 2:
                    found_data = True
                    records["Extension_Left"][target_key] = nums[0]
                    records["Extension_Right"][target_key] = nums[1]
            elif structure == 2 and len(nums) >= 2:
                found_data = True
                records["Extension_Left"][target_key] = nums[0]
                records["Extension_Right"][target_key] = nums[1]
                records["Flexion_Left"][target_key] = nums[0]
                records["Flexion_Right"][target_key] = nums[1]
            break

    if not found_data:
        return []

    output: list[dict[str, str]] = []
    for rec in records.values():
        row: dict[str, str] = {
            "Strona": str(page_num + 1),
            "Zawodnik": player_name,
            "Prędkość (deg/s)": speed,
            "Ruch": rec["Ruch"],
            "Strona ciała": rec["Strona"],
        }
        for field in BIODEX_FIELDS:
            if field in rec:
                row[field] = rec[field]
        output.append(row)
    return output


def _to_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _build_biodex_clinical_summary(all_rows: list[dict[str, str]]) -> list[str]:
    """Compute clinical threshold annotations per speed so small decision models don't over-trigger on 300 deg/s."""
    primary_rows = [r for r in all_rows if r.get("Prędkość (deg/s)") in {"60", "180"}] or all_rows
    primary_deficits = [
        v for r in primary_rows if (v := _to_float(r.get("Deficit (%)"))) is not None and v >= 0
    ]
    all_pos_deficits = [
        v for r in all_rows if (v := _to_float(r.get("Deficit (%)"))) is not None and v >= 0
    ]
    neg_deficits = [
        v for r in all_rows if (v := _to_float(r.get("Deficit (%)"))) is not None and v < 0
    ]
    primary_cvs = [v for r in primary_rows if (v := _to_float(r.get("CV (%)"))) is not None]
    ratios_60 = [
        v for r in all_rows if r.get("Prędkość (deg/s)") == "60" and (v := _to_float(r.get("AGON/ANTAG Ratio (%)"))) is not None
    ]

    summary = ["PODSUMOWANIE KLINICZNE (progi Biodex: <10% norma, 10-15% uwaga, >15% ryzyko):"]
    if primary_deficits:
        max_prim = max(primary_deficits)
        if max_prim < 10.0:
            p_tag = "NORMA (poniżej 10%)"
        elif max_prim <= 15.0:
            p_tag = "UWAGA (graniczny 10-15%)"
        else:
            p_tag = "RYZYKO (powyżej 15%)"
        summary.append(f"- Deficyt siły głównej (60/180 deg/s): max {max_prim:.1f}% -> {p_tag}")

    if all_pos_deficits:
        max_all = max(all_pos_deficits)
        if max_all >= 10.0 and (not primary_deficits or max_all > max(primary_deficits)):
            a_tag = "UWAGA (graniczny 10-15%)" if max_all <= 15.0 else "RYZYKO (powyżej 15%)"
            summary.append(f"- Maksymalny deficyt (300 deg/s): {max_all:.1f}% -> {a_tag}")

    if neg_deficits:
        summary.append(
            f"- Uwaga: ujemny deficyt ({min(neg_deficits):.1f}%) oznacza silniejszą stronę badaną niż zdrową (nie jest deficytem)"
        )

    if primary_cvs:
        max_cv = max(primary_cvs)
        cv_tag = "NORMA (do 15%)" if max_cv <= 15.0 else "UWAGA (powyżej 15%, niestabilne powtórzenia)"
        summary.append(f"- Powtarzalność prób (CV przy 60/180 deg/s): max {max_cv:.1f}% -> {cv_tag}")

    if ratios_60:
        min_r, max_r = min(ratios_60), max(ratios_60)
        r_tag = "NORMA (45-75%)" if (min_r >= 45.0 and max_r <= 75.0) else "POZA NORMĄ (poza zakresem 45-75%)"
        summary.append(f"- Stosunek agonista/antagonista (60 deg/s): {min_r:.1f}% - {max_r:.1f}% -> {r_tag}")

    return summary


def _parse_biodex_rtp_page(lines: list[str], page_num: int) -> list[dict[str, str]]:
    """Parse Biodex ACLR Return to Play (RTP) report format."""
    if not any("Return to Play Report" in line for line in lines):
        return []

    player_name = "Brak"
    for line in lines:
        if "Patient Name:" in line:
            m = re.search(r"Patient Name:\s*(.*?)\s+(?:Gender:|Date:)", line)
            if m:
                player_name = m.group(1).strip()
            break

    records: list[dict[str, str]] = []
    speeds = ["60", "180", "300"]
    quad_idx = 0
    ham_idx = 0
    muscle = None
    current: dict[str, str] = {}

    def flush_current():
        if current and muscle:
            records.append(dict(current))

    for line in lines:
        if "Quadriceps" in line:
            flush_current()
            muscle = "Quadriceps"
            speed = speeds[min(quad_idx, len(speeds) - 1)]
            quad_idx += 1
            current = {
                "Strona": str(page_num + 1),
                "Zawodnik": player_name,
                "Prędkość (deg/s)": speed,
                "Grupa": muscle,
            }
            continue
        if "Hamstring" in line:
            flush_current()
            muscle = "Hamstring"
            speed = speeds[min(ham_idx, len(speeds) - 1)]
            ham_idx += 1
            current = {
                "Strona": str(page_num + 1),
                "Zawodnik": player_name,
                "Prędkość (deg/s)": speed,
                "Grupa": muscle,
            }
            continue

        if not current:
            continue

        clean = line.replace("(N•m)", "(N-m)")
        if clean.startswith("Avg. Peak Torque (N-m)"):
            nums = re.findall(r"-?\d+(?:\.\d+)?", clean.replace("Avg. Peak Torque (N-m)", "", 1))
            if len(nums) >= 3:
                current["Unv Peak Torque (N-m)"] = nums[0]
                current["Inv Peak Torque (N-m)"] = nums[1]
                current["Symmetry Ratio (%)"] = nums[2]
                sym = _to_float(nums[2])
                if sym is not None:
                    current["Deficit (%)"] = f"{100.0 - sym:.1f}"
        elif clean.startswith("Total Work (N-m)"):
            nums = re.findall(r"-?\d+(?:\.\d+)?", clean.replace("Total Work (N-m)", "", 1))
            if len(nums) >= 3:
                current["Work Symmetry (%)"] = nums[2]
        elif clean.startswith("CV (%)"):
            nums = re.findall(r"-?\d+(?:\.\d+)?", clean.replace("CV (%)", "", 1))
            if len(nums) >= 2:
                current["Unv CV (%)"] = nums[0]
                current["Inv CV (%)"] = nums[1]
        elif clean.startswith("HS Mixed Ratio (%)"):
            nums = re.findall(r"-?\d+(?:\.\d+)?", clean.replace("HS Mixed Ratio (%)", "", 1))
            if len(nums) >= 2:
                current["Unv HS Ratio (%)"] = nums[0]
                current["Inv HS Ratio (%)"] = nums[1]
                if len(nums) >= 3:
                    current["HS Goal (%)"] = nums[2]

    flush_current()
    return records


def _build_rtp_clinical_summary(all_rows: list[dict[str, str]]) -> list[str]:
    """Build clinical threshold summary for Biodex Return to Play (RTP) reports."""
    syms = [v for r in all_rows if (v := _to_float(r.get("Symmetry Ratio (%)"))) is not None]
    cvs = []
    for r in all_rows:
        for k in ("Unv CV (%)", "Inv CV (%)"):
            if (v := _to_float(r.get(k))) is not None:
                cvs.append(v)

    hs_below = []
    for r in all_rows:
        inv_hs = _to_float(r.get("Inv HS Ratio (%)"))
        goal_hs = _to_float(r.get("HS Goal (%)"))
        if inv_hs is not None and goal_hs is not None and inv_hs < goal_hs:
            hs_below.append(f"{r['Prędkość (deg/s)']} deg/s: {inv_hs:.1f}% < cel {goal_hs:.0f}%")

    summary = ["PODSUMOWANIE KLINICZNE RTP (progi referencyjne: Symetria >=90%, CV <=15%):"]
    if syms:
        min_sym = min(syms)
        max_def = 100.0 - min_sym
        if min_sym >= 90.0:
            tag = "NORMA (symetria >= 90%, deficyt <= 10%)"
        elif min_sym >= 85.0:
            tag = "UWAGA (symetria 85-90%, deficyt 10-15%)"
        else:
            tag = "RYZYKO (symetria < 85%, deficyt > 15%)"
        summary.append(f"- Najniższa symetria siły (Symmetry Ratio): {min_sym:.1f}% (deficyt {max_def:.1f}%) -> {tag}")

    if cvs:
        max_cv = max(cvs)
        cv_tag = "NORMA (<= 15%)" if max_cv <= 15.0 else "RYZYKO / UWAGA (> 15%, niestabilne próby)"
        summary.append(f"- Powtarzalność (CV): max {max_cv:.1f}% -> {cv_tag}")

    if hs_below:
        summary.append(f"- Stosunek H/Q strony badanej poniżej celu: {', '.join(hs_below)} -> POZA NORMĄ")
    else:
        summary.append("- Stosunek H/Q strony badanej: w normie względem celu")

    return summary


def extract_biodex_summary(pdf_path: str | Path, page_spec: str = "") -> tuple[str, dict]:
    """Extract structured Biodex isokinetic report summary, falling back to layout text if none found."""
    path = Path(pdf_path)
    all_rows: list[dict[str, str]] = []
    rtp_rows: list[dict[str, str]] = []
    with fitz.open(str(path)) as doc:
        total_pages = len(doc)
        selected = parse_page_range(page_spec, total_pages)
        for idx in selected:
            lines = extract_layout_lines(doc[idx])
            parsed_rtp = _parse_biodex_rtp_page(lines, idx)
            if parsed_rtp:
                rtp_rows.extend(parsed_rtp)
            else:
                all_rows.extend(_parse_biodex_page(lines, idx))

    if rtp_rows:
        lines_out = [f"Raport Biodex RTP: {path.name}", ""]
        lines_out.extend(_build_rtp_clinical_summary(rtp_rows))
        lines_out.append("")
        lines_out.append("SZCZEGÓŁY:")
        for row in rtp_rows:
            header = f"[Str. {row['Strona']}] {row['Zawodnik']} | {row['Prędkość (deg/s)']} deg/s | {row['Grupa']}"
            metrics = [f"{k}: {v}" for k, v in row.items() if k not in {"Strona", "Zawodnik", "Prędkość (deg/s)", "Grupa"}]
            lines_out.append(header)
            lines_out.append("  " + " | ".join(metrics))
        meta = {
            "filename": path.name,
            "total_pages": total_pages,
            "loaded_pages": len(selected),
            "mode": "biodex",
            "biodex_found": True,
            "records": len(rtp_rows),
        }
        return "\n".join(lines_out), meta

    if not all_rows:
        text, meta = extract_pdf_layout_text(path, page_spec)
        meta["mode"] = "biodex_fallback_layout"
        meta["biodex_found"] = False
        return text, meta

    lines_out = [f"Raport Biodex: {path.name}", ""]
    lines_out.extend(_build_biodex_clinical_summary(all_rows))
    lines_out.append("")
    lines_out.append("SZCZEGÓŁY:")
    for row in all_rows:
        header = (
            f"[Str. {row['Strona']}] {row['Zawodnik']} | {row['Prędkość (deg/s)']} deg/s | "
            f"{row['Ruch']} ({row['Strona ciała']})"
        )
        metrics = [f"{k}: {v}" for k, v in row.items() if k not in {"Strona", "Zawodnik", "Prędkość (deg/s)", "Ruch", "Strona ciała"}]
        lines_out.append(header)
        lines_out.append("  " + " | ".join(metrics))

    meta = {
        "filename": path.name,
        "total_pages": total_pages,
        "loaded_pages": len(selected),
        "mode": "biodex",
        "biodex_found": True,
        "records": len(all_rows),
    }
    return "\n".join(lines_out), meta


def estimate_tokens(text: str) -> int:
    """Rough token count estimate (~4 chars/token) for context-window feedback."""
    stripped = text.strip()
    if not stripped:
        return 0
    return max(1, len(stripped) // 4)
