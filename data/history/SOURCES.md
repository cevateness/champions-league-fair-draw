# Historical UEFA Champions League league-phase fixtures

Retrieved: 2026-08-28.

The two CSV files in this directory contain directed league-phase fixtures only. A row `(home_team, away_team)` preserves the venue direction shown by UEFA. Qualifying rounds, the pre-league-phase play-offs, knockout phase play-offs, and every later knockout round are excluded.

## 2026/27 rule basis and interpretation

- [UEFA Champions League Regulations 2026/27, Article 16.03](https://documents.uefa.com/r/Regulations-of-the-UEFA-Champions-League-2026/27/Article-16-Draw-system-league-phase-Online) authorizes UEFA to determine alternative draw conditions in line with the UEFA Club Competitions Committee's principles.
- UEFA's [2026/27 Champions League league-phase draw procedure](https://www.uefa.com/uefachampionsleague/news/02a8-215821715a96-9a3b43fad585-1000--uefa-champions-league-league-phase-draw/) states the applicable condition: the same individual fixture cannot be repeated with the same home team for three consecutive seasons.

Both sources were retrieved on 2026-08-28. In code, directed fixture `A -> B` is forbidden for 2026/27 only if `A` hosted `B` in the league phase in both 2024/25 and 2025/26 and both clubs are 2026/27 participants. The reverse `B -> A` remains allowed unless that direction independently appears in both seasons. The rule concerns opponent and venue allocation; it does not add calendar or kick-off-time constraints.

## Official UEFA sources

### 2024/25

- Primary extraction source: [UEFA Champions League 2024/25 league-phase match calendar by date](https://editorial.uefa.com/resources/0290-1bbe0e98c05e-42a576b33b6d-1000/uefa_champions_league_2024-25_league_phase_draw_results_calendar_by_date.pdf). The PDF is explicitly headed “LEAGUE PHASE” and contains Matchdays One through Eight. Retrieved PDF SHA-256: `3ea28713b5fb89d85d3f4a85c351b7538a17ab77a9d9615ccd4abbb8c0839046`.
- Official cross-check: [2024/25 Champions League: All the results](https://www.uefa.com/uefachampionsleague/news/0290-1bbe6365b47a-0668db2bbcb1-1000/), league-phase section only.
- Official scope check: [Champions League league phase results by team](https://www.uefa.com/uefachampionsleague/news/0291-1bc660354c9d-f67a7d51b97d-1000--champions-league-league-phase-results-by-team/), which identifies the eight league-phase matchdays from 17 September 2024 through 29 January 2025.

### 2025/26

- Primary extraction source: [UEFA Champions League 2025/26 league-phase fixtures by matchday](https://editorial.uefa.com/resources/029c-1e9a3bf32351-6af9bd65aa7c-1000/uefa_champions_league_-_2025-26_-_league_phase_fixtures_by_matchday.pdf). The PDF is explicitly headed “LEAGUE PHASE” and contains Matchdays One through Eight. Retrieved PDF SHA-256: `2d2ee58ae5f3e86eb66792e1721c5de73a525fd3f4cfa9ebaf559125e5f9c0cc`.
- Official cross-check: [2025/26 Champions League: All the results](https://www.uefa.com/uefachampionsleague/news/029c-1e9a2f63fe2d-ebf9ad643892-1000/), league-phase section only.
- Official scope check: [Champions League league phase results by team](https://www.uefa.com/uefachampionsleague/news/029c-1e9a9e46c0e1-d4a19f742eb9-1000--champions-league-league-phase-fixtures-and-results-by-team/), which identifies the eight league-phase matchdays from 16 September 2025 through 28 January 2026.

## Extraction and validation

The matchday PDFs were converted to text without OCR. Lines containing a kick-off time and a single `home - away` pairing were extracted, venue direction was preserved, club names were normalized, and the rows were sorted by `(home_team, away_team)` for a stable file order.

Each season passes all of these structural checks:

- 144 rows and 144 unique directed pairs;
- 36 clubs;
- exactly four home and four away fixtures per club;
- 144 unique unordered pairings, so no clubs meet twice;
- no self-fixtures.

The normalized directed-set intersection contains three fixtures across all historical participants: `Inter -> Arsenal`, `Juventus -> Benfica`, and `Liverpool -> Real Madrid`. Restricting both endpoints to `data/teams_2026_27.csv` leaves two: `Inter -> Arsenal` and `Liverpool -> Real Madrid`. The affected 2026/27 clubs are Arsenal, Inter, Liverpool, and Real Madrid.

## Club-name normalization

Names matching the repository’s 2026/27 participants use the exact spelling in `data/teams_2026_27.csv`. Historical non-participants use stable short labels. The aliases below are the transformations from UEFA’s labels; UEFA labels not listed here were retained unchanged.

| UEFA label | Stored label | Naming basis |
| --- | --- | --- |
| AFC Ajax | Ajax | Historical alias |
| AC Milan | Milan | Historical alias |
| AC Sparta Praha | Sparta Praha | Historical alias |
| AS Monaco | Monaco | Historical alias |
| Arsenal FC | Arsenal | 2026/27 canonical |
| Aston Villa FC | Aston Villa | 2026/27 canonical |
| Atalanta BC | Atalanta | Historical alias |
| Atlético de Madrid | Atleti | 2026/27 canonical |
| Bayer 04 Leverkusen | Leverkusen | Historical alias |
| Bologna FC 1909 | Bologna | Historical alias |
| Borussia Dortmund | B. Dortmund | 2026/27 canonical |
| BSC Young Boys | Young Boys | Historical alias |
| Celtic FC | Celtic | Historical alias |
| Chelsea FC | Chelsea | Historical alias |
| Club Brugge KV | Club Brugge | 2026/27 canonical |
| Eintracht Frankfurt | Frankfurt | Historical alias |
| F.C. Copenhagen | Copenhagen | Historical alias |
| FC Barcelona | Barcelona | 2026/27 canonical |
| FC Bayern München | Bayern München | 2026/27 canonical |
| FC Internazionale Milano | Inter | 2026/27 canonical |
| FC Kairat Almaty | Kairat Almaty | Historical alias |
| FC Salzburg | Salzburg | Historical alias |
| FC Shakhtar Donetsk | Shakhtar | 2026/27 canonical |
| FK Bodø/Glimt | Bodø/Glimt | 2026/27 canonical |
| FK Crvena Zvezda | Crvena Zvezda | Historical alias |
| Galatasaray A.Ş. | Galatasaray | 2026/27 canonical |
| Girona FC | Girona | Historical alias |
| Liverpool FC | Liverpool | 2026/27 canonical |
| LOSC Lille | Lille | 2026/27 canonical |
| Manchester City | Man City | 2026/27 canonical |
| Newcastle United FC | Newcastle | Historical alias |
| Olympiacos FC | Olympiacos | Historical alias |
| Olympique de Marseille | Marseille | Historical alias |
| Pafos FC | Pafos | Historical alias |
| Paris Saint-Germain | Paris | 2026/27 canonical |
| PSV Eindhoven | PSV | 2026/27 canonical |
| Qarabağ FK | Qarabağ | Historical alias |
| R. Union Saint-Gilloise | Union SG | Historical alias |
| RB Leipzig | Leipzig | 2026/27 canonical |
| Real Madrid C.F. | Real Madrid | 2026/27 canonical |
| SK Slavia Praha | Slavia Praha | 2026/27 canonical |
| SK Sturm Graz | Sturm Graz | Historical alias |
| SL Benfica | Benfica | Historical alias |
| Sporting Clube de Portugal | Sporting CP | 2026/27 canonical |
| SSC Napoli | Napoli | 2026/27 canonical |
| Stade Brestois 29 | Brest | Historical alias |
| ŠK Slovan Bratislava | S. Bratislava | 2026/27 canonical |
| Tottenham Hotspur | Tottenham | Historical alias |
| VfB Stuttgart | Stuttgart | 2026/27 canonical |
| Villarreal CF | Villarreal | 2026/27 canonical |

No fuzzy matching is used: every changed label is explicitly listed above.
