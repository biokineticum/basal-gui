import threading
import tkinter as tk
from tkinter import ttk, scrolledtext, filedialog
from basal.client import Basal
from pdf_extractor import (
    estimate_tokens,
    extract_biodex_summary,
    extract_pdf_layout_text,
)

client = Basal("http://127.0.0.1:8000")
CONTEXT_TOKEN_LIMIT = 4095

PDF_MODES = {
    "Tekst z układem (PyMuPDF)": extract_pdf_layout_text,
    "Raport Biodex (strukturalny)": extract_biodex_summary,
}

PRESETS = {
    "Domyślny (bankowość)": {
        "qtype": "choice",
        "question": "Do którego działu skierować zgłoszenie?",
        "options": (
            "karty: Reklamacje i problemy z kartami\n"
            "online: Wsparcie bankowości elektronicznej\n"
            "kredyty: Kredyty i pożyczki"
        ),
    },
    "Raport Biodex (asymetria / ryzyko)": {
        "qtype": "choice",
        "question": "Jak ocenić poziom deficytu / asymetrii mięśniowej w raporcie?",
        "options": (
            "norma: Wszystkie główne parametry w normie: deficyt poniżej 10%, brak istotnej asymetrii, stabilny wynik\n"
            "uwaga: Wartości graniczne: deficyt między 10% a 15% lub umiarkowana asymetria wymagająca obserwacji\n"
            "ryzyko: Wynik nieprawidłowy: deficyt powyżej 15% lub wyraźna asymetria wymagająca interwencji"
        ),
    },
    "Dokument PDF (klasyfikacja)": {
        "qtype": "choice",
        "question": "Jaki jest główny typ wczytanego dokumentu?",
        "options": (
            "raport_badawczy: Raport z pomiarów, testów lub badań biomechanicznych\n"
            "artykul: Publikacja naukowa lub przegląd literatury\n"
            "dokumentacja: Instrukcja, specyfikacja lub dokument organizacyjny"
        ),
    },
}


def parse_criteria(raw: str) -> dict:
    criteria = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        if ":" in line:
            key, desc = line.split(":", 1)
            key, desc = key.strip(), desc.strip()
            if key:
                criteria[key] = desc or key
        else:
            criteria[line] = line
    return criteria


def format_results(res: dict) -> str:
    lines = []
    for _, data in res.items():
        if data.get("type") == "choice":
            choice = data["choice"]
            conf = data["confidence"] * 100
            lines.append(f"Decyzja: {choice} ({conf:.1f}%)\n")
            probs = sorted(data["probabilities"].items(), key=lambda x: x[1], reverse=True)
            for opt, p in probs:
                bar = "█" * int(p * 24)
                lines.append(f"  {opt:<16} {p*100:5.1f}%  {bar}")
        elif data.get("type") == "noul":
            val = data["noul"] * 100
            verdict = "TAK" if val >= 50 else "NIE"
            lines.append(f"Decyzja: {verdict}")
            lines.append(f"  TAK: {val:5.1f}%  {'█' * int((val/100) * 24)}")
            lines.append(f"  NIE: {100-val:5.1f}%  {'█' * int(((100-val)/100) * 24)}")
        else:
            lines.append(str(data))
    return "\n".join(lines)


def toggle_options():
    if qtype_var.get() == "choice":
        options_box.config(state="normal", bg="white")
    else:
        options_box.config(state="disabled", bg="#f0f0f0")


def update_context_stats(_event=None):
    text = input_box.get("1.0", tk.END).strip()
    chars = len(text)
    toks = estimate_tokens(text)
    stats_var.set(f"Znaki: {chars} | ~{toks} tok. (limit: {CONTEXT_TOKEN_LIMIT})")
    if toks > int(CONTEXT_TOKEN_LIMIT * 0.9):
        stats_label.config(foreground="#b00020")
    else:
        stats_label.config(foreground="#555555")


def apply_preset(_event=None):
    preset = PRESETS.get(preset_var.get())
    if not preset:
        return
    qtype_var.set(preset["qtype"])
    toggle_options()
    question_entry.delete(0, tk.END)
    question_entry.insert(0, preset["question"])
    options_box.config(state="normal")
    options_box.delete("1.0", tk.END)
    options_box.insert(tk.END, preset["options"])
    toggle_options()


def clear_input():
    input_box.delete("1.0", tk.END)
    pdf_info_var.set("Brak wczytanego pliku PDF")
    update_context_stats()
    status_var.set("Wyczyszczono tekst.")


def load_pdf():
    path = filedialog.askopenfilename(
        title="Wybierz plik PDF",
        filetypes=[("Pliki PDF", "*.pdf"), ("Wszystkie pliki", "*.*")],
    )
    if not path:
        return

    mode_label = pdf_mode_var.get()
    extractor = PDF_MODES[mode_label]
    page_spec = pages_entry.get().strip()

    pdf_btn.config(state="disabled")
    btn.config(state="disabled")
    status_var.set("Wczytuję PDF...")

    def worker():
        try:
            text, meta = extractor(path, page_spec)
            root.after(0, lambda: on_pdf_loaded(text, meta))
        except Exception as e:
            root.after(0, lambda err=e: on_pdf_error(err))

    threading.Thread(target=worker, daemon=True).start()


def on_pdf_loaded(text: str, meta: dict):
    input_box.delete("1.0", tk.END)
    input_box.insert(tk.END, text)
    update_context_stats()

    info = f"{meta['filename']} ({meta['loaded_pages']}/{meta['total_pages']} str.)"
    if meta["mode"] == "biodex":
        info += f" | Biodex: {meta.get('records', 0)} rekordów"
        status_var.set("Wczytano raport Biodex.")
    elif meta["mode"] == "biodex_fallback_layout":
        info += " | Brak tabeli Biodex — użyto tekstu z układem"
        status_var.set("Nie wykryto tabeli Biodex — wczytano tekst z układem.")
    else:
        status_var.set("Wczytano PDF (tekst z układem).")

    pdf_info_var.set(info)
    pdf_btn.config(state="normal")
    btn.config(state="normal")


def on_pdf_error(err: Exception):
    status_var.set(f"Błąd PDF: {err}")
    pdf_btn.config(state="normal")
    btn.config(state="normal")


def run_analysis():
    state = input_box.get("1.0", tk.END).strip()
    instructions = question_entry.get().strip()
    qtype = qtype_var.get()

    if not state or not instructions:
        status_var.set("Wpisz tekst i pytanie.")
        return

    q_def = {"type": qtype, "instructions": instructions}
    if qtype == "choice":
        criteria = parse_criteria(options_box.get("1.0", tk.END))
        if len(criteria) < 2:
            status_var.set("Podaj co najmniej 2 opcje odpowiedzi (po jednej w linii).")
            return
        q_def["criteria"] = criteria

    questions = {"wynik": q_def}

    btn.config(state="disabled")
    pdf_btn.config(state="disabled")
    status_var.set("Analizuję...")
    output_box.config(state="normal")
    output_box.delete("1.0", tk.END)
    output_box.config(state="disabled")

    def worker():
        try:
            res = client.decide(state, questions)
            formatted = format_results(res)
            root.after(0, lambda: show_result(formatted, "Gotowy"))
        except Exception as e:
            root.after(0, lambda err=e: show_result(f"Błąd: {err}", "Błąd"))

    threading.Thread(target=worker, daemon=True).start()


def show_result(text: str, status: str):
    output_box.config(state="normal")
    output_box.insert(tk.END, text)
    output_box.config(state="disabled")
    status_var.set(status)
    btn.config(state="normal")
    pdf_btn.config(state="normal")


# --- OKNO APLIKACJI ---
root = tk.Tk()
root.title("Basal – lokalny tester decyzji + PDF")
root.geometry("760x760")
root.configure(padx=12, pady=12)

pdf_frame = ttk.LabelFrame(root, text="Źródło PDF (PyMuPDF / Biodex)", padding=(8, 6))
pdf_frame.pack(fill="x", pady=(0, 8))

pdf_top = ttk.Frame(pdf_frame)
pdf_top.pack(fill="x")

pdf_btn = ttk.Button(pdf_top, text="Wczytaj PDF...", command=load_pdf)
pdf_btn.pack(side="left")

ttk.Label(pdf_top, text="Tryb:").pack(side="left", padx=(10, 4))
pdf_mode_var = tk.StringVar(value="Tekst z układem (PyMuPDF)")
pdf_mode_combo = ttk.Combobox(
    pdf_top,
    textvariable=pdf_mode_var,
    values=list(PDF_MODES.keys()),
    state="readonly",
    width=26,
)
pdf_mode_combo.pack(side="left")

ttk.Label(pdf_top, text="Strony:").pack(side="left", padx=(10, 4))
pages_entry = ttk.Entry(pdf_top, width=10)
pages_entry.pack(side="left")

clear_btn = ttk.Button(pdf_top, text="Wyczyść", command=clear_input)
clear_btn.pack(side="right")

pdf_info_var = tk.StringVar(value="Brak wczytanego pliku PDF (puste pole Strony = cały dokument)")
ttk.Label(pdf_frame, textvariable=pdf_info_var, foreground="#555555").pack(anchor="w", pady=(4, 0))

state_header = ttk.Frame(root)
state_header.pack(fill="x")
ttk.Label(state_header, text="1. Tekst / kontekst do analizy (state):").pack(side="left")
stats_var = tk.StringVar()
stats_label = ttk.Label(state_header, textvariable=stats_var, foreground="#555555")
stats_label.pack(side="right")

input_box = scrolledtext.ScrolledText(root, height=8, font=("Segoe UI", 10))
input_box.pack(fill="x", pady=(3, 10))
input_box.insert(tk.END, "Klient: od wczoraj nie mogę zalogować się do bankowości internetowej, system pokazuje błąd hasła.")
input_box.bind("<KeyRelease>", update_context_stats)
update_context_stats()

type_frame = ttk.Frame(root)
type_frame.pack(fill="x", pady=(0, 8))
ttk.Label(type_frame, text="2. Typ pytania:").pack(side="left")
qtype_var = tk.StringVar(value="choice")
ttk.Radiobutton(type_frame, text="Wybór z listy (choice)", variable=qtype_var, value="choice", command=toggle_options).pack(side="left", padx=10)
ttk.Radiobutton(type_frame, text="Tak / Nie (noul)", variable=qtype_var, value="noul", command=toggle_options).pack(side="left")

ttk.Label(type_frame, text="Szablon:").pack(side="right", padx=(6, 0))
preset_var = tk.StringVar(value="Domyślny (bankowość)")
preset_combo = ttk.Combobox(
    type_frame,
    textvariable=preset_var,
    values=list(PRESETS.keys()),
    state="readonly",
    width=28,
)
preset_combo.pack(side="right")
preset_combo.bind("<<ComboboxSelected>>", apply_preset)

ttk.Label(root, text="3. Pytanie / instrukcja:").pack(anchor="w")
question_entry = ttk.Entry(root, font=("Segoe UI", 10))
question_entry.pack(fill="x", pady=(3, 10))
question_entry.insert(0, "Do którego działu skierować zgłoszenie?")

ttk.Label(root, text="4. Możliwe odpowiedzi (po jednej w linii, format: etykieta: opis lub sama etykieta):").pack(anchor="w")
options_box = scrolledtext.ScrolledText(root, height=5, font=("Consolas", 10))
options_box.pack(fill="x", pady=(3, 10))
options_box.insert(tk.END, PRESETS["Domyślny (bankowość)"]["options"])

bar_frame = ttk.Frame(root)
bar_frame.pack(fill="x", pady=(0, 10))
btn = ttk.Button(bar_frame, text="Analizuj", command=run_analysis)
btn.pack(side="left")
status_var = tk.StringVar(value="Gotowy")
ttk.Label(bar_frame, textvariable=status_var).pack(side="left", padx=12)

ttk.Label(root, text="Wynik:").pack(anchor="w")
output_box = scrolledtext.ScrolledText(root, height=10, font=("Consolas", 10), state="disabled")
output_box.pack(fill="both", expand=True, pady=(3, 0))

root.mainloop()
