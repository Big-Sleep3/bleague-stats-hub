"""Stage only the reviewed web assets. This does NOT configure access control.
Run from the repo root: python3 scripts/stage_site.py
Use site-dist only after verifying private access on production and previews.
"""
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

ASSETS = """advanced-lab.html
contracts/agents.json
contracts/b-one.json
contracts/contracts.json
contracts/display-language.js
contracts/historical-payroll.json
contracts/index.html
contracts/notices-20261225.json
contracts/notices-20261228.json
contracts/official-2026-27.json
contracts/opening-bios.json
contracts/profiles.json
contracts/salary-estimate.html
contracts/salary-model.js
contracts/salary.html
contracts/staff.html
contracts/temporary-transfers.json
contracts/watch-sources.json
contracts/watch-state.json
contracts/watch.html
data/defense-games.json
data/defense.json
data/hiroshima-lineup-reference.html
data/last-data-change.json
data/lineup-team-colors.json
data/player-names-en.json
data/player-scout-profiles.json
data/rotation-verified.json
data/scout-game-boxes.json
data/stats.json
data/sync-status.json
data/tts-impactmetrics.json
data/tts.json
defense.html
hiroshima-lineup.html
hub-nav.css
hub-nav.js
index.html
lineup-game.html
lineup-preview.html
lineup-reference/club-01.html
lineup-reference/club-02.html
lineup-reference/club-03.html
lineup-reference/club-04.html
lineup-reference/club-05.html
lineup-reference/club-06.html
lineup-reference/club-07.html
lineup-reference/club-08.html
lineup-reference/club-09.html
lineup-reference/club-10.html
lineup-reference/club-11.html
lineup-reference/club-12.html
lineup-reference/club-13.html
lineup-reference/club-14.html
lineup-reference/club-15.html
lineup-reference/club-16.html
lineup-reference/club-17.html
lineup-reference/club-18.html
lineup-reference/club-19.html
lineup-reference/club-20.html
lineup-reference/club-21.html
lineup-reference/club-22.html
lineup-reference/club-23.html
lineup-reference/club-24.html
lineup-reference/club-25.html
lineup-reference/club-26.html
lineup-reference/full-game-ratings.html
lineup-reference/manifest.json
lineup-rotations.html
opponent-scout.html
recruiting/i18n.js
recruiting/index.html
recruiting/physical-profiles.json
recruiting/physical-sources.json
recruiting/players-kanto2.json
recruiting/players.json
recruiting/sources.html
recruiting/staff.html
recruiting/supabase-config.js
rotation-heatmap-data/club-01.json
rotation-heatmap-data/club-02.json
rotation-heatmap-data/club-03.json
rotation-heatmap-data/club-04.json
rotation-heatmap-data/club-05.json
rotation-heatmap-data/club-06.json
rotation-heatmap-data/club-07.json
rotation-heatmap-data/club-08.json
rotation-heatmap-data/club-09.json
rotation-heatmap-data/club-10.json
rotation-heatmap-data/club-11.json
rotation-heatmap-data/club-12.json
rotation-heatmap-data/club-13.json
rotation-heatmap-data/club-14.json
rotation-heatmap-data/club-15.json
rotation-heatmap-data/club-16.json
rotation-heatmap-data/club-17.json
rotation-heatmap-data/club-18.json
rotation-heatmap-data/club-19.json
rotation-heatmap-data/club-20.json
rotation-heatmap-data/club-21.json
rotation-heatmap-data/club-22.json
rotation-heatmap-data/club-23.json
rotation-heatmap-data/club-24.json
rotation-heatmap-data/club-25.json
rotation-heatmap-data/club-26.json
rotation-heatmap-data/manifest.json
rotation-heatmap-data/minute-scoring.json
rotation-heatmap-data/partial.json
rotation-heatmap.html
rotation-table.js
scripts/lineup_diagnostic_viewer.html
substitutions/2026-09.json
substitutions/2026-10.json
substitutions/2026-11.json
substitutions/2026-12.json
substitutions/index.json
tts.html
win-loss.html""".splitlines()


def stage(root):
    root = root.resolve()
    out = root / 'site-dist'
    if out.exists() or out.is_symlink():
        raise FileExistsError('Use a clean checkout; site-dist already exists')
    assets = set(ASSETS)
    # Monthly substitutions are added by the existing refresh process.
    for file in (root / 'substitutions').glob('????-??.json'):
        year, month = file.stem.split('-', 1)
        if year.isdecimal() and month.isdecimal() and 1 <= int(month) <= 12:
            assets.add(file.relative_to(root).as_posix())
    with TemporaryDirectory(dir=root) as temp:
        target = Path(temp) / 'site'
        for name in sorted(assets):
            src = root / name
            if src.resolve(strict=True) != src or not src.is_file():
                raise ValueError(f'Invalid web asset: {name}')
            dest = target / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            copyfile(src, dest)
        (target / '_headers').write_text(
            '/*\n  Cache-Control: private, no-store\n'
            '  X-Robots-Tag: noindex, nofollow\n'
            '  Referrer-Policy: same-origin\n', encoding='utf-8')
        target.rename(out)
    return len(assets)


if __name__ == '__main__':
    print('Staged assets:', stage(Path.cwd()))
