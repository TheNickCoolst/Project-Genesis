# Automatische PRs (Autopr)

Stand: 21.12.2026.

## Ablauf

1. Änderungen sind im Arbeitsbaum auf `main` (uncommittet) oder auf einem Feature-Branch.
2. `tools/autopr.sh <branch> "<commit message>" "<PR title>" ["<PR body>"]` legt einen
   Branch an, committet, pusht und öffnet einen Pull Request gegen `main` mit dem Label
   `autopr`.
3. GitHub Actions (`CI`, `.github/workflows/ci.yml`) startet bei jedem PR, jedem
   Push auf `main`, täglich per Zeitplan und manuell:
   - `python3 -m compileall -q genesis tools tests`
   - `python3 tools/build.py --opt 1 --check-reproducible`
   - `python3 -m genesis test --json build/test_results.json` (vollständige Suite,
     einschließlich GUI-/3D-Tests; kein Fast-Lauf)
   - Manifest-Test `test_build_manifest_matches_artifacts`
   - Upload von `build/test_results.json` als Artefakt (14 Tage, auch bei Fehler)
4. Wenn CI grün ist, startet `Auto-merge` (`.github/workflows/auto-merge.yml`) über
   `workflow_run` und führt `gh pr merge <nr> --squash --delete-branch` aus.
   Der PR wird nur gemerged, wenn die CI für genau diesen PR-Kopf erfolgreich war.
5. Bei rotem CI wird nicht gemerged. Der PR bleibt offen und der Fehler ist im
   Actions-Log sichtbar.

## Grenzen

- Der Auto-Merge gilt nur für PRs mit Label `autopr` aus demselben Repository.
- Die CI läuft mit der vollständigen Suite (inklusive GUI-/3D-Tests); Benchmarks
  laufen weiter lokal.
- Der Workflow `Auto-merge` muss auf `main` liegen, damit `workflow_run` auslöst.
- GitHub-Token-Rechte: Der Workflow nutzt `GITHUB_TOKEN` mit `contents: write` und
  `pull-requests: write`; Branch `main` ist nicht geschützt.
- Kein automatischer Merge bei Konflikten oder fehlgeschlagenem Test.
