"""Download the official semiannual files from ANP's open data portal.

Portal page (dataset "Série Histórica de Preços de Combustíveis e de GLP"):
https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis

ANP publishes one file per semester for automotive fuels (``ca-YYYY-01.csv``
for January-June and ``ca-YYYY-02.csv`` for July-December) and one for LPG
(``glp-YYYY-0S.csv``). If ANP moves the files, pass the new pattern with
``--template`` or download them manually and use ``ingest --files``.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

import requests

log = logging.getLogger(__name__)

BASE_URL = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc/dsas"
DEFAULT_TEMPLATE = BASE_URL + "/{kind}/{kind}-{year}-{semester:02d}.csv"


def build_urls(years: list[int], kinds: tuple[str, ...] = ("ca",), template: str = DEFAULT_TEMPLATE) -> list[str]:
    """Every semester file URL for the given years (``kind`` is ``ca`` for fuels or ``glp``)."""
    return [
        template.format(kind=kind, year=year, semester=semester)
        for year in sorted(years)
        for kind in kinds
        for semester in (1, 2)
    ]


def _is_permanent(exc: requests.RequestException) -> bool:
    """4xx answers (e.g. a semester not published yet) will not change by asking again."""
    if exc.response is None:
        return False
    status = exc.response.status_code
    return 400 <= status < 500 and status not in {408, 429}


def download_file(
    url: str,
    dest_dir: Path,
    *,
    force: bool = False,
    retries: int = 3,
    session: requests.Session | None = None,
) -> Path:
    """Download ``url`` into ``dest_dir`` (skipped if the file already exists).

    Network errors, HTTP 5xx, 408 and 429 are retried; other 4xx answers fail right away.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / url.rstrip("/").rsplit("/", 1)[-1]
    if target.exists() and not force:
        log.info("already downloaded: %s", target.name)
        return target
    http = session or requests.Session()
    for attempt in range(1, retries + 1):
        try:
            with http.get(url, stream=True, timeout=60, headers={"User-Agent": "anp-fuel-dashboard"}) as resp:
                resp.raise_for_status()
                tmp = target.with_suffix(target.suffix + ".part")
                with tmp.open("wb") as fh:
                    for chunk in resp.iter_content(chunk_size=1 << 20):
                        fh.write(chunk)
                tmp.replace(target)
            log.info("downloaded %s", target.name)
            return target
        except requests.RequestException as exc:
            if attempt == retries or _is_permanent(exc):
                raise
            wait = 2**attempt
            log.warning("attempt %d failed for %s (%s); retrying in %ds", attempt, url, exc, wait)
            time.sleep(wait)
    raise RuntimeError("unreachable")  # pragma: no cover
