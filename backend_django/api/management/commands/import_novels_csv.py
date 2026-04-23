from __future__ import annotations

from pathlib import Path

import pandas as pd
from django.core.management.base import BaseCommand
from api.models import Novel


def read_csv_smart(path: str) -> pd.DataFrame:
    # 兼容常见编码（你之前遇到过 UnicodeDecodeError）
    for enc in ("utf-8", "utf-8-sig", "gb18030", "gbk"):
        try:
            return pd.read_csv(path, encoding=enc)
        except UnicodeDecodeError:
            continue
    return pd.read_csv(path)


class Command(BaseCommand):
    help = "Import novels from CSV into MySQL (Novel table)."

    def add_arguments(self, parser):
        parser.add_argument("csv_path", type=str)
        parser.add_argument("--truncate", action="store_true", help="Truncate table before import.")
        parser.add_argument("--batch", type=int, default=500)

    def handle(self, *args, **options):
        csv_path = options["csv_path"]
        truncate = bool(options["truncate"])
        batch = int(options["batch"])

        p = Path(csv_path)
        if not p.exists():
            raise FileNotFoundError(f"CSV not found: {csv_path}")

        df = read_csv_smart(str(p)).fillna("")

        required = ["title", "author", "category", "intro", "cover_url", "detail_url"]
        for c in required:
            if c not in df.columns:
                df[c] = ""

        df = df[required]

        if truncate:
            self.stdout.write(self.style.WARNING("Truncating novels table..."))
            Novel.objects.all().delete()

        # 批量 upsert：以 detail_url 唯一
        created = 0
        updated = 0

        # 先查已存在的 detail_url
        existing = set(Novel.objects.values_list("detail_url", flat=True))

        objs_create = []
        for _, row in df.iterrows():
            detail_url = str(row["detail_url"]).strip()
            if not detail_url:
                continue

            data = dict(
                title=str(row["title"]).strip(),
                author=str(row["author"]).strip(),
                category=str(row["category"]).strip(),
                intro=str(row["intro"]).strip(),
                cover_url=str(row["cover_url"]).strip(),
                detail_url=detail_url,
            )

            if detail_url in existing:
                Novel.objects.filter(detail_url=detail_url).update(**data)
                updated += 1
            else:
                objs_create.append(Novel(**data))
                existing.add(detail_url)

            if len(objs_create) >= batch:
                Novel.objects.bulk_create(objs_create, ignore_conflicts=True)
                created += len(objs_create)
                objs_create = []

        if objs_create:
            Novel.objects.bulk_create(objs_create, ignore_conflicts=True)
            created += len(objs_create)

        self.stdout.write(self.style.SUCCESS(f"Import done. created~={created}, updated={updated}"))