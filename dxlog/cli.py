from __future__ import annotations

from pathlib import Path
from typing import Optional, Literal

import typer
from rich import print as rprint
from rich.table import Table
from rich.text import Text

from dxlog.config import load_config
from dxlog.store import (
    ensure_dirs,
    load_station_cache,
    write_log_entry_md,
    default_paths_from_config,
)
from dxlog.suggest import suggest_for_frequency
from dxlog.providers.fcc_am_query import update_station_cache, DEFAULT_FCC_AMQ_URL
from dxlog.match import match_log_file, MatchError


app = typer.Typer(add_completion=False, no_args_is_help=True)

stations_app = typer.Typer(no_args_is_help=True)
app.add_typer(stations_app, name="stations")

@stations_app.command("update")
def stations_update(
    force: bool = typer.Option(
        False,
        "--force",
        help="Fetch even if cache is fresh."
    ),
    max_age_days: int = typer.Option(
        14,
        "--max-age-days",
        help="Refresh if older than N days."
    ),
    url: Optional[str] = typer.Option(
        None,
        "--url",
        help="Override FCC AM Query URL (list=4)."
    ),
) -> None:
    """
    Update local station cache (US AM via FCC AM Query export).
    """
    cfg = load_config()
    paths = default_paths_from_config(cfg)
    ensure_dirs(paths)

    result = update_station_cache(
        paths.cache_dir,
        force=force,
        max_age_days=max_age_days,
        url=(url or DEFAULT_FCC_AMQ_URL),
    )
    rprint(f"[green]OK[/green] Station cache updated: {result.cache_path}")
    rprint(f"Records: {result.records} | Fetched: {result.fetched}")


@app.command("suggest")
def suggest_cmd(
    freq_khz: int = typer.Argument(
        ..., 
        help="Frequency in kHz (e.g., 760)."
    ),
    limit: int = typer.Option(
        4,
        "--limit",
        "-n",
        help="Max candidates to show."
    ),
    when: Literal["auto", "day", "night"] = typer.Option(
        "auto",
        "--when",
        help='Candidate ranking context: "auto" (default), "day", or "night".',
    ),
    nowiki: bool = typer.Option(
        False,
        "--nowiki",
        help="Skips printing Wikipedia URLs under the table."
    ),
) -> None:
    """
    Suggest likely stations for a given frequency.
    """
    cfg = load_config()
    paths = default_paths_from_config(cfg)
    ensure_dirs(paths)

    stations = load_station_cache(paths.cache_dir)
    if not stations:
        rprint(
            "[yellow]No station cache found.[/yellow] "
            "Run: [bold]swl stations update[/bold]"
        )
        raise typer.Exit(2)

    qth = cfg.qth
    candidates = suggest_for_frequency(
        stations,
        freq_khz,
        qth_lat=qth.lat,
        qth_lon=qth.lon,
        limit=limit,
        when=when,
    )

    if not candidates:
        rprint(f"[yellow]No stations found for {freq_khz} kHz in cache.[/yellow]")
        raise typer.Exit(1)


    def _wiki_url(callsign: str) -> str:
        # Wikipedia titles for callsigns are usually just the callsign.
        # If you later want to support non-US callsigns better, you can add fallbacks.
        return f"https://en.wikipedia.org/wiki/{callsign.strip().upper()}"

    table = Table(title=f"Candidates for {freq_khz} kHz ({when})")
    table.add_column("Rank", justify="right")
    table.add_column("Call")
    table.add_column("Community")
    table.add_column("State")
    table.add_column("Dist (km)", justify="right")
    table.add_column("Bearing", justify="right")
    table.add_column("Score", justify="right")

    for i, c in enumerate(candidates, start=1):
        call = c.station.callsign.strip().upper()
        call_text = Text(call, style=f"link {_wiki_url(call)}")

        table.add_row(
            str(i),
            call_text,
            c.station.city.title(),
            c.station.state,
            f"{c.dist_km:.0f}",
            f"{c.bearing_deg:.0f}°",
            f"{c.score:.2f}",
        )

    rprint(table)
    # Optional compact wiki block for terminals without OSC-8 link support (e.g., Termux).
    if nowiki is False:
        #rprint("\n[bold]Wiki (ranked):[/bold]")
        for i, c in enumerate(candidates, start=1):
            call = c.station.callsign.strip().upper()
            rprint(f"{i:>2} {call:<6} {_wiki_url(call)}")


@app.command("log")
def log_cmd(
    freq_khz: int = typer.Argument(
        ...,
        help="Frequency in kHz (e.g., 760)."
    ),
    at: Optional[str] = typer.Option(
        None,
        "--at",
        help='Override timestamp (e.g., "2026-02-01 02:35").',
    ),
    utc: bool = typer.Option(
        False,
        "--utc",
        help="Treat --at as UTC."
    ),
    tags: list[str] = typer.Option(
        [],
        "--tag",
        "-t",
        help="Repeatable tag."
    ),
    note: Optional[str] = typer.Option(
        None,
        "--note",
        help="Note to capture (Markdown format)."
    ),
    no_conditions: bool = typer.Option(
        False,
        "--no-conditions",
        help="Skip fetching weather/space weather."
    ),
    edit: bool = typer.Option(
        False,
        "--edit",
        help="Open $EDITOR after creating the entry."
    ),
    match_callsign: Optional[str] = typer.Option(
        None,
        "--match",
        help="Immediately set match callsign (e.g., KCEO)."
    ),
    match_freq_khz: Optional[int] = typer.Option(
        None, 
        "--match-freq", 
        help="Optional freq in kHz to disambiguate match (defaults to the logged freq)."
    ),
    match_force: bool = typer.Option(
        False,
        "--match-force",
        help="Overwrite match if already set."
    ),
) -> None:
    """
    Create a new log entry Markdown file (YAML front matter + body).
    """
    cfg = load_config()
    paths = default_paths_from_config(cfg)
    ensure_dirs(paths)

    stations = load_station_cache(paths.cache_dir) or []
    qth = cfg.qth

    md_path = write_log_entry_md(
        log_dir=paths.log_dir,
        cache_dir=paths.cache_dir,
        stations=stations,
        freq_khz=freq_khz,
        qth_name=qth.name,
        qth_lat=qth.lat,
        qth_lon=qth.lon,
        at=at,
        at_is_utc=utc,
        tags=tags,
        note=note,
        include_conditions=not no_conditions,
        editor=cfg.editor if edit else None,
    )

    rprint(f"[green]OK[/green] Wrote: {md_path}")

    if match_callsign:
        try:
            res = match_log_file(
                log_path=md_path,
                stations=stations,
                callsign=match_callsign,
                freq_khz=(match_freq_khz or freq_khz),
                qth_lat=cfg.qth.lat,
                qth_lon=cfg.qth.lon,
                force=match_force,
            )
            rprint(
                f"[green]OK[/green] match set: {res.station.callsign} "
                f"{res.station.frequency_khz} kHz "
                f"({res.station.city}, {res.station.state})"
            )
        except MatchError as e:
            rprint(f"[yellow]WARN[/yellow] could not set match: {e}")



@app.command("config")
def config_cmd(show_paths: bool = typer.Option(True, "--paths/--no-paths")) -> None:
    """
    Show effective configuration.
    """
    cfg = load_config()
    rprint(cfg)
    if show_paths:
        paths = default_paths_from_config(cfg)
        rprint(paths)


@app.command("match")
def match_cmd(
    log_path: Path = typer.Argument(
        ...,
        exists=True,
        dir_okay=False,
        readable=True,
        help="Path to a log .md file."
    ),
    callsign: str = typer.Option(
        ...,
        "--callsign",
        "-c",
        help="Callsign to set as confirmed match (e.g., KCEO)."
    ),
    freq_khz: Optional[int] = typer.Option(
        None,
        "--freq",
        help="Optional frequency in kHz to disambiguate."
    ),
    force: bool = typer.Option(
        False,
        "--force",
        help="Overwrite existing match."
    ),
) -> None:
    """
    Set/overwrite the 'match' field in a log entry's YAML front matter.
    """
    cfg = load_config()
    paths = default_paths_from_config(cfg)
    ensure_dirs(paths)

    stations = load_station_cache(paths.cache_dir)
    if not stations:
        rprint(
            "[yellow]No station cache found.[/yellow] "
            "Run: [bold]swl stations update[/bold]"
        )
        raise typer.Exit(2)

    try:
        res = match_log_file(
            log_path=log_path,
            stations=stations,
            callsign=callsign,
            freq_khz=freq_khz,
            qth_lat=cfg.qth.lat,
            qth_lon=cfg.qth.lon,
            force=force,
        )
    except MatchError as e:
        rprint(f"[red]ERROR[/red] {e}")
        raise typer.Exit(2)

    rprint(
        f"[green]OK[/green] match set: {res.station.callsign} "
        f"{res.station.frequency_khz} kHz "
        f"({res.station.city.title()}, {res.station.state}) dist={res.dist_km:.1f} "
        f"km bearing={res.bearing_deg:.0f}°"
    )


def main() -> None:
    app()


if __name__ == "__main__":
    main()

