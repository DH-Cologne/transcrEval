#!/usr/bin/env python3
"""Projektkonfiguration für transcrEval.

Lädt eine JSON-Config (eine je Korpus: config_<korpus>.json im Projektwurzelverzeichnis)
und stellt alle projektspezifischen Einstellungen bereit: Pfade, OCR-Systeme,
Normalisierung, Alignment-Schwellwerte, Labels. Der übrige Code ist dadurch generisch
und für weitere OCR-Auswertungsprojekte nutzbar -- ein neues Korpus = neue Config.

Ohne --config laufen die Tools über alle config_*.json (for_each_config).

JSON wurde gewählt, weil R (jsonlite) es nativ liest; Kommentare ersetzt das
Feld "_about" und die Schema-Doku im README.
"""

from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from uniseg.graphemecluster import grapheme_clusters

ROOT = Path(__file__).resolve().parent.parent


def all_configs() -> list[Path]:
    """Alle Korpus-Configs im Projektwurzelverzeichnis (config_*.json), sortiert."""
    return sorted(ROOT.glob("config_*.json"))


def for_each_config(main) -> None:
    """Ruft main() einmal je Korpus auf: mit --config nur für diese Config,
    sonst für jede config_*.json (sys.argv wird dafür jeweils ergänzt)."""
    if "--config" in sys.argv:
        main()
        return
    base = list(sys.argv)
    try:
        for p in all_configs():
            print(f"### {p.name}", file=sys.stderr)
            sys.argv = base + ["--config", str(p)]
            main()
    finally:
        sys.argv = base


@dataclass
class NormalizeCfg:
    unicode: str | None = "NFC"
    collapse_whitespace: bool = True
    replace: dict[str, str] = field(default_factory=dict)


@dataclass
class AlignCfg:
    gap: float = 0.35
    split_penalty: float = 0.10
    match_cutoff: float = 0.60
    rescue_cutoff: float = 0.50
    min_block: int = 2


@dataclass
class SystemCfg:
    name: str                       # Kurzname -> CSV-Suffix
    file: str = "{doc}_ocr_{name}.txt"  # Dateimuster im Seitenordner; {doc} wird ersetzt
    label: str = ""                 # Anzeigename im Review (Default: name)
    source: str = ""                # Provenienz (OCR-Engine/Modell/Jahr), frei
    strip_header: re.Pattern | None = None  # Zeilen, die als Header verworfen werden
    spurious_last: bool = False     # Review: Zeilen ohne Goldentsprechung ans Seitenende
    exclude: dict = field(default_factory=dict)  # doc -> Begründung; Seite wird wie fehlend behandelt

    def __post_init__(self):
        if not self.label:
            self.label = self.name


@dataclass
class Config:
    root: Path
    project: str
    data_dir: Path
    results_dir: Path
    viz_dir: Path
    page_glob: str          # Glob für die Seitenordner unter data_dir
    doc_key: re.Pattern     # Regex, Gruppe 1 = Dokumentschlüssel (aus Ordnername)
    gold_file: str          # Dateimuster des Goldstandards im Seitenordner
    systems: list[SystemCfg]
    norm: NormalizeCfg
    align: AlignCfg
    labels: dict[str, str]
    # Metrik-Tokenisierung (WER). "punct_ignore" = dinglehopper/OCR-D-Konvention.
    word_tokenizer: str = "punct_ignore"
    # Darstellungs-Tokenisierung im Viewer. Bewusst NICHT identisch: Satzzeichen
    # sollen sichtbar markiert werden, auch wenn sie nicht in die WER eingehen.
    display_tokenizer: str = "punct_separate"
    # Kurzname für den Korpus-Schalter in den Viewern (z. B. "AZ")
    short: str = ""
    # Configs, zwischen denen die Viewer umschalten (inkl. dieser), in Reihenfolge
    switch: list[Path] = field(default_factory=list)

    # --- Normalisierung ------------------------------------------------
    def normalize(self, line: str) -> str:
        if self.norm.unicode:
            line = unicodedata.normalize(self.norm.unicode, line)
        for src, dst in self.norm.replace.items():
            line = line.replace(src, dst)
        if self.norm.collapse_whitespace:
            line = " ".join(line.split())
        return line

    _TOKEN_PATTERNS = {
        "whitespace": r"\S+",       # Interpunktion klebt am Wort (strengste Variante)
        "punct_ignore": r"\w+",     # Satzzeichen bleiben unberücksichtigt (ISRI-Praxis)
        "punct_separate": r"\w+|[^\w\s]",   # Satzzeichen als eigene Token (OCR-D-Praxis)
    }

    def token_pattern(self, mode: str | None = None) -> str:
        return self._TOKEN_PATTERNS.get(mode or self.word_tokenizer,
                                        self._TOKEN_PATTERNS["punct_separate"])

    def tokenize(self, line: str, mode: str | None = None) -> list[str]:
        """Wörter für die WER; Konvention konfigurierbar über word_tokenizer."""
        return re.findall(self.token_pattern(mode), line, re.UNICODE)

    def tokenize_spans(self, line: str, mode: str | None = None):
        """Wie tokenize(), zusätzlich mit (Token, Start, Ende).

        Erlaubt der Visualisierung, Abweichungen exakt auf Tokengrenzen zu markieren
        und trotzdem die Originalschreibung inkl. Abstände zu zeigen.
        """
        return [(m.group(0), m.start(), m.end())
                for m in re.finditer(self.token_pattern(mode), line, re.UNICODE)]

    def graphemes(self, text: str) -> list[str]:
        """Zeichen für die CER als Graphemcluster (wie dinglehopper/OCR-D).

        Ein Graphemcluster ist, was Leser als EIN Zeichen wahrnehmen -- auch wenn es
        aus mehreren Codepoints besteht (z.B. historisches uͤ = u + kombinierendes e,
        für das es keinen vorkomponierten Codepoint gibt).
        """
        return list(grapheme_clusters(unicodedata.normalize("NFC", text)))

    def is_content(self, line: str, header: re.Pattern | None) -> bool:
        return bool(line.strip()) and not (header and header.match(line))

    def load_lines(self, path: Path, header: re.Pattern | None = None):
        """(raw, normalisiert, block_id) je Inhaltszeile; block_id zählt an Leerzeilen."""
        raw: list[str] = []
        blocks: list[int] = []
        blk, prev_blank = 0, False
        for line in path.read_text(encoding="utf-8").splitlines():
            if self.is_content(line, header):
                if prev_blank and raw:
                    blk += 1
                raw.append(line)
                blocks.append(blk)
                prev_blank = False
            elif not line.strip():
                prev_blank = True
        return raw, [self.normalize(l) for l in raw], blocks

    # --- Dateierkennung (ein Ordner je Seite) --------------------------
    def doc_of(self, name: str) -> str | None:
        m = self.doc_key.search(name)
        return m.group(1) if m else None

    def pages(self) -> list[tuple[str, Path]]:
        """(doc, Seitenordner) für alle Ordner, die zum page_glob passen."""
        out = []
        for folder in sorted(self.data_dir.glob(self.page_glob)):
            if not folder.is_dir():
                continue
            doc = self.doc_of(folder.name)
            if doc:
                out.append((doc, folder))
        return out

    def gold_of(self, folder: Path, doc: str) -> Path | None:
        cand = sorted(folder.glob(self.gold_file.format(doc=doc)))
        return cand[0] if cand else None

    def gold_files(self) -> list[tuple[str, Path, Path]]:
        """(doc, Seitenordner, Gold-Pfad) für Seiten MIT Goldstandard."""
        out = []
        for doc, folder in self.pages():
            gold = self.gold_of(folder, doc)
            if gold:
                out.append((doc, folder, gold))
        return out

    def system(self, name: str) -> SystemCfg:
        return next(s for s in self.systems if s.name == name)

    def find_ocr(self, system: SystemCfg, folder: Path, doc: str) -> Path | None:
        if doc in system.exclude:
            return None
        cand = sorted(folder.glob(system.file.format(doc=doc, name=system.name)))
        return cand[0] if cand else None


def load_config(path: str | Path | None = None) -> Config:
    if not path:
        names = ", ".join(p.name for p in all_configs())
        raise SystemExit(f"Keine Config angegeben (--config PFAD); vorhanden: {names}")
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise SystemExit(f"Config nicht gefunden: {cfg_path}")
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    root = cfg_path.resolve().parent

    def rel(key, default):
        return root / data.get(key, default)

    data_dir = rel("data_dir", "data")
    gold = data.get("gold", {})
    norm = data.get("normalize", {})
    aln = data.get("align", {})

    systems = []
    for s in data.get("systems", []):
        systems.append(SystemCfg(
            name=s["name"],
            file=s.get("file", "{doc}_ocr_{name}.txt"),
            label=s.get("label", ""),
            source=s.get("source", ""),
            strip_header=re.compile(s["strip_header"]) if s.get("strip_header") else None,
            spurious_last=bool(s.get("spurious_last", False)),
            exclude=dict(s.get("exclude", {})),
        ))

    return Config(
        root=root,
        project=data.get("project", cfg_path.stem),
        data_dir=data_dir,
        results_dir=rel("results_dir", "results"),
        viz_dir=rel("viz_dir", "viz"),
        page_glob=data.get("page_glob", "*"),
        doc_key=re.compile(data.get("doc_key", r"(.+)")),
        gold_file=gold.get("file", "{doc}_gold_*.txt"),
        systems=systems,
        norm=NormalizeCfg(
            unicode=norm.get("unicode", "NFC"),
            collapse_whitespace=norm.get("collapse_whitespace", True),
            replace=norm.get("replace", {}),
        ),
        align=AlignCfg(
            gap=aln.get("gap", 0.35),
            split_penalty=aln.get("split_penalty", 0.10),
            match_cutoff=aln.get("match_cutoff", 0.60),
            rescue_cutoff=aln.get("rescue_cutoff", 0.50),
            min_block=aln.get("min_block", 2),
        ),
        labels=data.get("labels", {}),
        word_tokenizer=data.get("word_tokenizer", "punct_ignore"),
        display_tokenizer=data.get("display_tokenizer", "punct_separate"),
        short=data.get("short", data.get("project", cfg_path.stem)),
        switch=[root / p for p in data.get("switch", [])],
    )


def switch_links(cfg: Config, filename: str) -> list[dict]:
    """Einträge für den Korpus-Schalter: je Config aus cfg.switch Kurzname, relativer
    Link auf deren Viewer `filename` und ob es der aktuelle ist. Leer, wenn <2."""
    out = []
    for p in cfg.switch:
        other = load_config(p)
        href = Path(os.path.relpath(other.viz_dir / filename, cfg.viz_dir)).as_posix()
        out.append({"t": other.short, "href": href,
                    "on": other.viz_dir.resolve() == cfg.viz_dir.resolve()})
    return out if len(out) > 1 else []
