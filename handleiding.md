# Handleiding

Het cv staat in markdown in `README.md`; een script maakt er een pdf van.

- **Bron:** `README.md`. De kop van een functie is
  `### Titel | Bedrijf, plaats | periode`.
- **Opmaak:** `stijl.css`, met de lettertypen in `fonts/` (SIL Open Font License).
- **Pdf:** `Michael-Akkermans-cv.pdf`.

## Pdf maken

Vanuit de repo-root:

```bash
uv run make_pdf.py
```

Het script stopt met een fout als de pdf langer is dan twee pagina's, of als een
woord niet heel uit de pdf te lezen is.

## Tests

```bash
uv run pytest
```
