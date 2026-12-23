"""Command line entry point: ``python -m combustiveis <command>``.

Commands
--------
download   download the official semiannual files from ANP (default path)
ingest     parse raw files into Parquet and refresh the DuckDB file
sample     (re)generate the synthetic sample with the official layout
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import download, sample, storage


def _cmd_download(args: argparse.Namespace) -> int:
    urls = args.url or download.build_urls(args.years, tuple(args.kinds), args.template)
    paths = []
    for url in urls:
        try:
            paths.append(download.download_file(url, args.raw_dir, force=args.force))
        except Exception as exc:  # keep going: a missing semester should not stop the rest
            logging.error("failed to download %s: %s", url, exc)
    if args.ingest and paths:
        return _ingest(paths, args.parquet_dir)
    return 0 if paths else 1


def _ingest(paths: list[Path], parquet_dir: Path) -> int:
    total = 0
    for path in paths:
        _, rows, rejected = storage.ingest_file(path, parquet_dir)
        total += rows
        print(f"{path.name}: {rows:,} rows ({rejected:,} rejected)")
    db = storage.build_database(parquet_dir, parquet_dir.parent / "anp.duckdb")
    print(f"total: {total:,} rows | Parquet: {parquet_dir} | DuckDB: {db}")
    return 0


def _cmd_ingest(args: argparse.Namespace) -> int:
    if args.sample:
        paths = [sample.SAMPLE_FILE]
    elif args.files:
        paths = args.files
    else:
        paths = sorted(p for p in args.raw_dir.glob("*") if p.suffix in {".csv", ".gz", ".zip"})
    if not paths:
        print("no raw files found; run `download` first or pass --files / --sample", file=sys.stderr)
        return 1
    return _ingest(paths, args.parquet_dir)


def _cmd_sample(args: argparse.Namespace) -> int:
    df = sample.generate_sample(seed=args.seed)
    path = sample.write_official_csv(df, args.out)
    print(f"wrote {len(df):,} synthetic rows to {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="combustiveis", description="ANP fuel price ingestion")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("download", help="download official ANP files")
    p.add_argument("--years", type=int, nargs="+", default=[2024])
    p.add_argument("--kinds", nargs="+", default=["ca"], choices=["ca", "glp"])
    p.add_argument("--template", default=download.DEFAULT_TEMPLATE, help="URL pattern with {kind} {year} {semester}")
    p.add_argument("--url", nargs="+", help="explicit URLs (overrides --years)")
    p.add_argument("--raw-dir", type=Path, default=storage.RAW_DIR)
    p.add_argument("--parquet-dir", type=Path, default=storage.PARQUET_DIR)
    p.add_argument("--force", action="store_true", help="download again even if the file exists")
    p.add_argument("--no-ingest", dest="ingest", action="store_false", help="only download")
    p.set_defaults(func=_cmd_download)

    p = sub.add_parser("ingest", help="parse raw files into Parquet + DuckDB")
    p.add_argument("--files", type=Path, nargs="+")
    p.add_argument("--sample", action="store_true", help="ingest the bundled synthetic sample")
    p.add_argument("--raw-dir", type=Path, default=storage.RAW_DIR)
    p.add_argument("--parquet-dir", type=Path, default=storage.PARQUET_DIR)
    p.set_defaults(func=_cmd_ingest)

    p = sub.add_parser("sample", help="regenerate the synthetic sample")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", type=Path, default=sample.SAMPLE_FILE)
    p.set_defaults(func=_cmd_sample)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
