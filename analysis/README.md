# analysis/

R-Auswertung der OCR-Metriken. Liest `../results/<korpus>/metrics.csv` (von
`code/metrics.py` erzeugt) und baut vergleichende Boxplots (altes vs. neues OCR),
je Korpus getrennt.

## Ausführen

```bash
Rscript analysis/analyze.R          # jedes Korpus unter results/ + gesamt (vom Projektwurzelverzeichnis)
Rscript analysis/analyze.R nfp      # nur ein Korpus
Rscript analysis/analyze.R gesamt   # alle Korpora zusammen
```

`gesamt` poolt die Seitenwerte aller Korpora; in den Grafiken unterscheidet die
Punktform die Korpora (AZ Kreis, NFP Dreieck). Zulässig, weil alle Configs dieselbe
Normalisierung und dieselben Alignment-Parameter nutzen.

Benötigt nur **ggplot2** (und optional **scales** für Prozentachsen):

```r
install.packages(c("ggplot2", "scales"))
```

## Ausgabe

Je Korpus unter `analysis/<korpus>/` (`az`, `nfp`, `gesamt`):

- `figures/01_cer_wer_norm.{png,pdf}` — CER & WER (normalisiert), alt vs. neu
- `figures/02_normalisierung.{png,pdf}` — Effekt der Normalisierung (roh vs. norm.)
- `figures/03a_rler.{png,pdf}` — Zeilenverschiebung (RLER)
- `figures/03b_loc_events.{png,pdf}` — Blockverschiebungen je Seite
- `figures/04*.{png,pdf}` — drei bzw. zwei Systeme, gemeinsame/getrennte Achsen
- `metrics_long.csv` — die Metriken im Long-Format (doc, metric, system, value),
  bequem für eigene weitere Auswertungen
- `metrics_wide.csv` — nur `gesamt`: die zusammengeführten Seitenwerte mit Spalte `korpus`
- `stats.csv`, `stats_localisation.csv` — Kennwerte (Mediane, Faktoren, Wilcoxon)
- `gold_candidates.md` — Kandidaten für Fehler im Goldstandard (von `code/gold_audit.py`)

PDF ist vektoriell und damit direkt für das DHd-Poster verwendbar.

## Erweitern

`metrics_long.csv` bzw. das `long`-Objekt im Skript ist der Ausgangspunkt für
weitere Analysen (Signifikanztests, Korrelation Textmenge ↔ Fehler, Aggregate je
Jahrgang usw.). Neue Metriken aus der CSV werden automatisch mit umgeformt.
