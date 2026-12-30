#!/usr/bin/env python3
"""CLI reproductible pour importer le catalogue éditorial Chansonor dans Musicothèque.

Exemples :
  ./Musicotheque/.venv/bin/python Musicotheque/scripts/import_chansonor.py
  ./Musicotheque/.venv/bin/python Musicotheque/scripts/import_chansonor.py --match
  ./Musicotheque/.venv/bin/python Musicotheque/scripts/import_chansonor.py --catalog /chemin/custom.json --match
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.culture.importer import DEFAULT_CATALOG_PATH, import_chansonor_catalog
from backend.culture.matcher import run_library_matching
from backend.database.database import DatabaseManager


def main() -> int:
    parser = argparse.ArgumentParser(description="Importateur idempotent Chansonor -> Musicothèque (SQLite local).")
    parser.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_CATALOG_PATH,
        help="Chemin du fichier JSON canonique Chansonor.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Chemin de la base SQLite (défaut : emplacement XDG Musicothèque).",
    )
    parser.add_argument(
        "--match",
        action="store_true",
        help="Exécuter le rapprochement automatique avec la bibliothèque locale après l'import.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Afficher le rapport complet au format JSON.",
    )
    args = parser.parse_args()

    db = DatabaseManager(db_path=args.db)
    db.initialize()
    try:
        report = import_chansonor_catalog(db, catalog_path=args.catalog)
        match_stats = run_library_matching(db) if args.match else None
    finally:
        db.dispose()

    if args.json:
        print(json.dumps({"import": report, "matching": match_stats}, ensure_ascii=False, indent=2))
    else:
        totals = report["totals"]
        print(f"Import Chansonor ({report['source_project']}) — statut : {report['status']}")
        print(
            f"  Ajoutés : {totals['inserted']} | Mis à jour : {totals['updated']} | "
            f"Inchangés : {totals['unchanged']} | Médias (métadonnées) : {totals['media_inserted']}"
        )
        print(
            f"  Rejetés : {totals['rejected']} | Incomplets : {totals['incomplete']} | "
            f"Ambigus : {totals['ambiguous']}"
        )
        if match_stats:
            print(
                f"Rapprochement : {match_stats['track_links_created']} lien(s) piste créés "
                f"(certains={match_stats['track_certain']}, probables={match_stats['track_probable']}, "
                f"ambigus={match_stats['track_ambiguous']})"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
