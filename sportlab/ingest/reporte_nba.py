"""Reporte oficial de lesiones de la NBA: el PDF que la liga publica cada 15 minutos.

Manda sobre ESPN el dia del partido: es la fuente que obliga a los equipos y la
primera en cambiar de "dudoso" a "fuera". Un equipo que no ha entregado
(`NOT YET SUBMITTED`) conserva lo que diga ESPN.

Traer (`fetch`) y entender (`parse`) van separados para probar el lector sin red.
"""
from __future__ import annotations

import io
import re
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sportlab.ingest.injuries import InjuryReport

URL = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_{stamp}.pdf"
NEW_YORK = ZoneInfo("America/New_York")
LOOK_BACK = 48      # cuartos de hora: 12 horas

# Cuantos jugaron de verdad segun el reporte de las 5:30 p. m. de Nueva York. Medido el
# 30-dic-2026 en los 67 dias de la temporada: 433 "questionable", 114 "probable",
# 62 "doubtful" y 1,997 "out". Los supuestos de antes eran 50 %, 85 %, 25 % y 0 %.
PLAYED = {"Out": 0.0, "Doubtful": 0.03, "Questionable": 0.58, "Probable": 0.92, "Available": 1.0}

HEADER = re.compile(r"^Injury Report: (\d\d/\d\d/\d\d) (\d\d:\d\d [AP]M)")
ROW = re.compile(
    r"^(?:(?P<date>\d\d/\d\d/\d{4}) )?(?:\d\d:\d\d ?\(ET\) )?(?:(?P<game>[A-Z]{3}@[A-Z]{3}) )?(?:(?P<team>[A-Z][A-Za-z0-9]+) )?"
    r"(?:(?P<pending>NOTYETSUBMITTED)|(?P<last>[^\s,]+),(?P<first>\S+) (?P<status>Out|Doubtful|Questionable|Probable|Available)\b ?(?P<reason>.*))$")
SUFFIX = re.compile(r"(?:Jr\.?|Sr\.?|III|II|IV)$")


@dataclass
class TeamReport:
    submitted: bool = True
    players: list[InjuryReport] = field(default_factory=list)


@dataclass(frozen=True)
class OfficialReport:
    published: str
    teams: dict[tuple[date, str], TeamReport]


def compact(name: str) -> str:
    """El PDF pega las palabras: 'New York Knicks' llega como 'NewYorkKnicks'."""
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())


def parse(text: str) -> OfficialReport:
    published, day, team, teams = "", None, "", {}
    for line in text.splitlines():
        line = line.strip()
        if head := HEADER.match(line):
            published = f"{head[1]} {head[2]}"
            continue
        row = ROW.match(line)
        if not row:
            continue        # la razon sigue en otro renglon, o es el pie de pagina
        if row["date"]:
            day = datetime.strptime(row["date"], "%m/%d/%Y").date()
        team = compact(row["team"]) if row["team"] else team
        if day is None or not team:
            raise ValueError(f"jugador sin fecha o sin equipo: {line}")
        entry = teams.setdefault((day, team), TeamReport())
        if row["pending"]:
            entry.submitted = False
        else:
            name = f"{row['first']} {SUFFIX.sub('', row['last'])}"
            entry.players.append(InjuryReport(name, team, "", row["status"], comment=row["reason"],
                                              measured=PLAYED[row["status"]]))
    if not published or not teams:
        raise ValueError("el PDF no tiene el formato del reporte oficial")
    return OfficialReport(published, teams)


def stamps(now: datetime):
    """Nombres posibles del archivo, del mas nuevo al mas viejo."""
    t = now.astimezone(NEW_YORK)
    t = t.replace(minute=t.minute // 15 * 15, second=0, microsecond=0)
    for k in range(LOOK_BACK):
        yield (t - timedelta(minutes=15 * k)).strftime("%Y-%m-%d_%I_%M%p")


def fetch(now: datetime) -> OfficialReport:
    import pdfplumber       # solo hace falta donde hay red

    for stamp in stamps(now):
        request = urllib.request.Request(URL.format(stamp=stamp), headers={"User-Agent": "Mozilla/5.0 (sportlab)"})
        try:
            with urllib.request.urlopen(request, timeout=30) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):    # asi responde el servidor cuando esa hora no se ha publicado
                continue
            raise
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            return parse("\n".join(page.extract_text() or "" for page in pdf.pages))
    raise LookupError("no hay reporte oficial en las ultimas 12 horas")


def game_day(day: str, time: str, local) -> date:
    """El reporte usa la fecha de Nueva York: un juego de las 11 p. m. alla ya es otro dia aqui."""
    return datetime.fromisoformat(f"{day}T{time}").replace(tzinfo=local).astimezone(NEW_YORK).date()


def _same(official: InjuryReport, known: InjuryReport) -> bool:
    """Mismo jugador aunque un lado diga 'Nic' y el otro 'Nicolas'."""
    a, b = official.player.split(" ", 1), known.player.split(" ", 1)
    last = [compact(re.sub(r"\s+(?:Jr\.?|Sr\.?|II|III|IV)$", "", x[-1])) for x in (a, b)]
    return last[0] == last[1] and compact(a[0])[:1] == compact(b[0])[:1]


def merge(known: list[InjuryReport], report: OfficialReport | None, day: date, team: str) -> tuple[list[InjuryReport], bool]:
    """Bajas del equipo para ese partido y si salieron del reporte oficial."""
    entry = report.teams.get((day, compact(team))) if report else None
    if entry is None or not entry.submitted:
        return known, False
    out = []
    for p in entry.players:
        if p.status == "Available":
            continue
        match = next((k for k in known if _same(p, k)), None)
        if match:
            out.append(replace(match, status=p.status, return_date=None, measured=p.measured))
        elif not p.comment.startswith("GLeague"):       # cedidos a la filial: no son bajas del equipo
            out.append(p)
    return out, True
