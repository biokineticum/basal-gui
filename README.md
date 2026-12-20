# Basal GUI + PDF / Biodex Extractor

Lokalny interfejs desktopowy (Tkinter) dla silnika decyzyjnego **[rkinas/basal](https://github.com/rkinas/basal)** (autor: Remek Kinas, modele na [Hugging Face](https://huggingface.co/Remek)) z wbudowanym wczytywaniem plików PDF oraz parserem raportów izokinetycznych **Biodex** (*Comprehensive* oraz *ACLR Return to Play*), inspirowanym rozwiązaniem [biokineticum/kinesiology_analyzer_center](https://github.com/biokineticum/kinesiology_analyzer_center).

Wszystko działa **w 100% lokalnie** (bez wysyłania dokumentów ani danych pacjentów do chmury).

> **Projekt bazowy:** Cały silnik inferencji, API `/v1/systemone` oraz modele decyzyjne pochodzą z oficjalnego repozytorium **[github.com/rkinas/basal](https://github.com/rkinas/basal)** — to repozytorium dostarcza wyłącznie lekkie lokalne GUI i ekstraktor PDF.

## Funkcje

- **Dwa tryby wczytywania PDF (`PyMuPDF`)**:
  - **Tekst z układem (PyMuPDF)** — grupowanie słów po współrzędnych `Y`/`X` zachowujące strukturę tabel i kolumn.
  - **Raport Biodex (strukturalny)** — automatyczne wykrywanie raportów **Biodex Comprehensive** (`60 / 180 / 300 deg/s`, *Peak Torque*, *Deficit (%)* z obsługą wartości ujemnych, *CV (%)*, *AGON/ANTAG Ratio (%)*) oraz **Biodex ACLR Return to Play (RTP)** (*Quadriceps / Hamstring Symmetry Ratio*, *HS Mixed Ratio*, *CV (%)*) wraz z sekcją **Podsumowania klinicznego** opartego o progi referencyjne (`<10%` norma, `10–15%` uwaga, `>15%` ryzyko).
- **Zakres stron** — możliwość wczytania wybranego zakresu (np. `1-3,5`) lub całego dokumentu.
- **Licznik znaków i tokenów** — podgląd szacowanej liczby tokenów względem limitu kontekstu serwera `basal` (`4095`).
- **Gotowe szablony pytań** — m.in. *Raport Biodex (asymetria / ryzyko)* oraz *Dokument PDF (klasyfikacja)*.

---

## 1. Instalacja silnika `basal`

> **Ważne:** Pakiet serwera nazywa się **`basal-engine`**, a klienta Python **`basal-sdk`**. Nie instaluj pakietu `basal` (`pip install basal` instaluje inny, niepowiązany projekt).

Utwórz świeże środowisko wirtualne (Python 3.10–3.13), np. przez `uv` lub `venv`:

```bash
python -m venv basal-env
# Windows (PowerShell):
.\basal-env\Scripts\Activate.ps1
# Linux / macOS:
source basal-env/bin/activate
```

Zainstaluj silnik oraz klienta + zależności GUI:

```bash
pip install basal-engine
pip install -r requirements.txt
```

*(Na Windows z GPU NVIDIA możesz też zainstalować odpowiednią wersję PyTorch CUDA przed `basal-engine`, lub uruchomić model w trybie Ollama — patrz niżej.)*

### Uruchomienie serwera `basal`

**Wariant A — bezpośrednio przez `basal-serve`** (np. model `basal-3.0-mini` lub `basal-omni-2.0-nano` z Hugging Face):

```bash
basal-serve --model Remek/basal-3.0-mini --mode fast --llama-graph on --template-prefix off
```

**Wariant B — lokalnie z Ollama (GGUF, np. `basal-omni-2.0-nano-GGUF`)**:

1. Pobierz plik `.gguf` modelu z [Hugging Face (Remek)](https://huggingface.co/Remek) i dopasuj ścieżkę w pliku `Modelfile` (lub użyj własnego modelu Ollama).
2. Utwórz model w Ollama i uruchom serwer `basal-serve` wskazujący na Ollama na porcie `8000`:

```bash
ollama create basal-omni-nano -f Modelfile
basal-serve --model basal-omni-nano --mode ollama
```

Serwer domyślnie nasłuchuje pod adresem `http://127.0.0.1:8000`.

---

## 2. Uruchomienie `basal_gui.py`

Gdy serwer `basal` działa na `http://127.0.0.1:8000`, uruchom GUI w tym samym środowisku wirtualnym:

```bash
python basal_gui.py
```

### Jak używać

1. Kliknij **Wczytaj PDF...** i wybierz plik (opcjonalnie podaj zakres w polu **Strony**, np. `1-2`).
2. Wybierz tryb ekstrakcji:
   - **Raport Biodex (strukturalny)** dla raportów izokinetycznych Biodex (*Comp* lub *RTP*),
   - **Tekst z układem (PyMuPDF)** dla dowolnych innych dokumentów PDF.
3. Wybierz **Szablon** (np. *Raport Biodex (asymetria / ryzyko)*) albo wpisz własne pytanie (`choice` / `noul`) i kryteria.
4. Kliknij **Analizuj** — `basal` zwróci decyzję wraz z rozkładem prawdopodobieństw.

## Pliki w repozytorium

- `basal_gui.py` — aplikacja okienkowa Tkinter.
- `pdf_extractor.py` — moduł ekstrakcji PDF (`PyMuPDF`) oraz parsery raportów Biodex (*Comprehensive* i *RTP*).
- `test.py` — minimalny przykład użycia klienta `Basal` w Pythonie.
- `requirements.txt` — wymagane pakiety (`basal-sdk`, `pymupdf`).
- `.gitignore` — wyklucza pliki `*.pdf` (dane chronione) oraz lokalne środowiska wirtualne.
