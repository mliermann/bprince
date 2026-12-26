export type ProjectId = 'star_smuggler' | 'barbarian_prince' | 'boardengine';

export interface ScriptEntry {
  command: string;
  project: string;
  category: 'Headless Autoplay' | 'Terminal CLI' | 'Desktop UI' | 'Validation';
  target: string;
  example: string;
  summary: string;
}

export interface ProjectOverview {
  id: ProjectId;
  index: string;
  title: string;
  yearAndAuthor: string;
  statusNote: string;
  lead: string;
  image?: string;
  imageAlt?: string;
  highlights: string[];
  desktopCmd: string;
  autoplayCmd: string;
  benchmarkCmd: string;
}

export interface StarSmugglerBenchmarkRow {
  strategy: string;
  mode: string;
  record: string;
  winRate: string;
  avgDays: string;
  avgWealth: string;
  peakWealth: string;
  uniqueNodes: string;
  uniqueSystems: string;
  avgTrades: string;
  wagers: string;
  uniqueEvents: string;
  isFeatured?: boolean;
}

export interface BarbarianPrinceBenchmarkRow {
  strategy: string;
  winsOf500: string;
  winRate: string;
  vsBaseline: string;
  avgDays: string;
  bestWin: string;
  avgGold: string;
  bestGold: string;
  isFeatured?: boolean;
}

export const KEY_METRICS = [
  { label: 'Conversion Engines', value: '3', detail: 'Barbarian Prince · Star Smuggler · BoardEngine' },
  { label: 'Digitized Map Hexes', value: '460', detail: 'Cal Arath Northlands & Pavonis Sector charts' },
  { label: 'Cataloged Event Refs', value: '140+', detail: 'Triggered across 20-game heuristic runs' },
  { label: 'uv CLI Entry Points', value: '12', detail: 'Desktop Arcade, terminal, and headless bots' },
];

export const PROJECTS: ProjectOverview[] = [
  {
    id: 'star_smuggler',
    index: '01',
    title: 'Star Smuggler',
    yearAndAuthor: '1982 Heritage USA · Pavonis Sector',
    statusNote: 'Active Flagship · Dedicated Python Engine',
    lead:
      'Decoupled campaign engine following Duke Springer across 7 star systems, orbital stations, and planetary surfaces as he trades contraband, dodges Imperial customs, upgrades his ship, and pays off a 120,000 S mortgage.',
    image: '/src/assets/images/star_smuggler_preview_1798302601366.jpg',
    imageAlt: 'Space sector node and orbit navigation chart with brass dividers and miniature spacecraft markers',
    highlights: [
      'Three-tier cartography (Sector, System, and Surface maps) with collision-free node label placement in the Arcade 3.x renderer.',
      'Pure Python stdlib rules engine separated from Arcade 3.3 UI, atomic SaveManager slots, Cunning carryover, and isolated bot_stats.json.',
      'Daring Smuggler (heuristic_v2) bot featuring capped casino cooldowns, anti-backtrack district exploration, BFS ship reclaiming, and buyer-terrain trade matching.',
    ],
    desktopCmd: 'uv run ss-game',
    autoplayCmd: 'uv run ss-autoplay --watch --seed 1982',
    benchmarkCmd: 'uv run ss-autoplay-novice --games 25 --save-stats',
  },
  {
    id: 'barbarian_prince',
    index: '02',
    title: 'Barbarian Prince',
    yearAndAuthor: '1981 Heritage USA · Arnold Hendrick',
    statusNote: 'Active Flagship · Dedicated Python Engine',
    lead:
      'Faithful conversion of the 70-day Northlands solitaire hex-crawl with exact clamped combat resolution (r220c), community errata toggle, map verification tool, condensed campaign chronicle summaries, and an EV-driven heuristic bot.',
    image: '/src/assets/images/barbarian_prince_preview_1798302601336.jpg',
    imageAlt: 'Hand-drawn fantasy wilderness hex map on warm parchment with oak tokens and brass compass',
    highlights: [
      'Complete 460-hex Northlands map (Tragoth & Nesser rivers, ruins, temples, towns, castles) plus interactive bp-map-editor verifier.',
      'Rich end-of-game chronicle generator summarizing victories, defeats, combat tallies, enemies faced, and titled event highlights.',
      '500-seed verified heuristic_v2 policy achieving a 24x win-rate lift (4.8%) via anti-lingering dwell cooldowns, per-stay action caps, castle/temple routing, and Staff/Helm/Heir sprints.',
    ],
    desktopCmd: 'uv run bp-game',
    autoplayCmd: 'uv run bp-autoplay --seed 1981',
    benchmarkCmd: 'uv run bp-benchmark --games 100',
  },
  {
    id: 'boardengine',
    index: '03',
    title: 'BoardEngine',
    yearAndAuthor: 'ADR-011 · Generic Rules VM & .bdgl Compiler',
    statusNote: 'Companion Architecture · Deprioritized',
    lead:
      'Experimental data-driven tabletop VM with AST expression evaluation, spatial topology helpers, pack preflight validation, and the playable Ashen Road pack.',
    highlights: [
      'Includes preflight pack validator, golden test scenario runner, seeded fuzz harness, and Arcade launcher.',
      'Development paused in favor of the dedicated Star Smuggler and Barbarian Prince conversions.',
    ],
    desktopCmd: 'uv run boardengine-ui',
    autoplayCmd: 'uv run boardengine-autoplay packs/ashen_road --games 25',
    benchmarkCmd: 'uv run boardengine test-pack packs/ashen_road --fuzz 20',
  },
];

export const SCRIPT_ENTRIES: ScriptEntry[] = [
  {
    command: 'uv run bp-autoplay',
    project: 'Barbarian Prince',
    category: 'Headless Autoplay',
    target: 'barbarian_prince.tools.cli:main_autoplay',
    example: 'uv run bp-autoplay --seed 1981 --strategy heuristic_v2',
    summary: 'Watches a single automated Barbarian Prince campaign in the terminal (or pass --games N to benchmark).',
  },
  {
    command: 'uv run bp-benchmark',
    project: 'Barbarian Prince',
    category: 'Headless Autoplay',
    target: 'barbarian_prince.tools.cli:main_benchmark',
    example: 'uv run bp-benchmark --games 100 --seed 1 --strategy heuristic_v2',
    summary: 'Runs N headless Barbarian Prince simulations (defaults to 25 games) and saves metrics to bot_stats.json.',
  },
  {
    command: 'uv run ss-autoplay',
    project: 'Star Smuggler',
    category: 'Headless Autoplay',
    target: 'star_smuggler.tools.cli:main_autoplay',
    example: 'uv run ss-autoplay --games 25 --max-days 100 --save-stats',
    summary: 'Runs Star Smuggler headless autoplay directly without subcommands (supports --watch for live terminal playback).',
  },
  {
    command: 'uv run ss-autoplay-novice',
    project: 'Star Smuggler',
    category: 'Headless Autoplay',
    target: 'star_smuggler.tools.cli:main_autoplay_novice',
    example: 'uv run ss-autoplay-novice --games 20 --max-days 100',
    summary: 'Runs headless Star Smuggler autoplay with --novice (25,000 S mortgage, 3,500 S starting cash) pre-enabled.',
  },
  {
    command: 'uv run boardengine-autoplay',
    project: 'BoardEngine',
    category: 'Headless Autoplay',
    target: 'boardengine.cli:main_autoplay',
    example: 'uv run boardengine-autoplay packs/ashen_road --games 25 --save-stats',
    summary: 'Runs headless pack benchmarks directly (defaults to packs/ashen_road if no pack directory is specified).',
  },
  {
    command: 'uv run bp-cli',
    project: 'Barbarian Prince',
    category: 'Terminal CLI',
    target: 'barbarian_prince.tools.cli:main',
    example: 'uv run bp-cli --seed 1981 --benchmark 50',
    summary: 'Interactive terminal play or explicit --autoplay / --benchmark / --games flag runner.',
  },
  {
    command: 'uv run ss-cli',
    project: 'Star Smuggler',
    category: 'Terminal CLI',
    target: 'star_smuggler.tools.cli:main',
    example: 'uv run ss-cli play --seed 1982 --novice',
    summary: 'Subcommand CLI with `play` (interactive terminal) and `autoplay` (benchmark or `--watch`).',
  },
  {
    command: 'uv run bp-game',
    project: 'Barbarian Prince',
    category: 'Desktop UI',
    target: 'barbarian_prince.__main__:main',
    example: 'uv run bp-game',
    summary: 'Launches the Arcade 3.3 desktop application with Title, Hex Map, Party, Chronicle, and Autoplay Watch.',
  },
  {
    command: 'uv run bp-map-editor',
    project: 'Barbarian Prince',
    category: 'Desktop UI',
    target: 'barbarian_prince.tools.map_editor:main',
    example: 'uv run bp-map-editor',
    summary: 'Interactive Northlands hex map verifier and edge editor.',
  },
  {
    command: 'uv run ss-game',
    project: 'Star Smuggler',
    category: 'Desktop UI',
    target: 'star_smuggler.__main__:main',
    example: 'uv run ss-game',
    summary: 'Launches the Arcade 3.3 Star Smuggler desktop app with Sector/System/Surface views and Autoplay Watch.',
  },
  {
    command: 'uv run boardengine',
    project: 'BoardEngine',
    category: 'Validation',
    target: 'boardengine.cli:main',
    example: 'uv run boardengine validate packs/ashen_road',
    summary: 'Full BoardEngine CLI for pack validation, BDGL compilation, golden tests, fuzzing, and terminal play.',
  },
  {
    command: 'uv run boardengine-ui',
    project: 'BoardEngine',
    category: 'Desktop UI',
    target: 'boardengine.ui.app:main',
    example: 'uv run boardengine-ui',
    summary: 'Launches the generic Arcade 3.3 pack selector UI.',
  },
];

export const STAR_SMUGGLER_BENCHMARKS: StarSmugglerBenchmarkRow[] = [
  {
    strategy: 'random_baseline',
    mode: 'Standard (120k)',
    record: '0 / 20 / 0',
    winRate: '0.0%',
    avgDays: '13.8',
    avgWealth: '432 S',
    peakWealth: '1,500 S',
    uniqueNodes: '5.9',
    uniqueSystems: '2.00',
    avgTrades: '1.1',
    wagers: '2',
    uniqueEvents: '70',
  },
  {
    strategy: 'heuristic_v1',
    mode: 'Standard (120k)',
    record: '0 / 11 / 9',
    winRate: '0.0%',
    avgDays: '64.0',
    avgWealth: '1,587 S',
    peakWealth: '3,740 S',
    uniqueNodes: '1.1',
    uniqueSystems: '1.00',
    avgTrades: '6.5',
    wagers: '0',
    uniqueEvents: '25',
  },
  {
    strategy: 'heuristic_v2',
    mode: 'Standard (120k)',
    record: '0 / 11 / 9',
    winRate: '0.0%',
    avgDays: '75.0',
    avgWealth: '6,313 S',
    peakWealth: '23,999 S',
    uniqueNodes: '41.7',
    uniqueSystems: '6.50',
    avgTrades: '30.5',
    wagers: '65',
    uniqueEvents: '137',
    isFeatured: true,
  },
  {
    strategy: 'heuristic_v1',
    mode: 'Novice (25k)',
    record: '0 / 12 / 8',
    winRate: '0.0%',
    avgDays: '71.7',
    avgWealth: '2,480 S',
    peakWealth: '5,320 S',
    uniqueNodes: '1.4',
    uniqueSystems: '1.00',
    avgTrades: '13.2',
    wagers: '0',
    uniqueEvents: '32',
  },
  {
    strategy: 'heuristic_v2',
    mode: 'Novice (25k)',
    record: '4 / 7 / 9',
    winRate: '20.0%',
    avgDays: '72.2',
    avgWealth: '8,996 S',
    peakWealth: '21,492 S',
    uniqueNodes: '43.5',
    uniqueSystems: '6.55',
    avgTrades: '33.1',
    wagers: '77',
    uniqueEvents: '140',
    isFeatured: true,
  },
];

export const BARBARIAN_PRINCE_BENCHMARKS: BarbarianPrinceBenchmarkRow[] = [
  {
    strategy: 'random_baseline',
    winsOf500: '1 / 500',
    winRate: '0.2%',
    vsBaseline: '1.0x',
    avgDays: '18.3',
    bestWin: '56d',
    avgGold: '8.7 gp',
    bestGold: '501 gp',
  },
  {
    strategy: 'heuristic_v1',
    winsOf500: '10 / 500',
    winRate: '2.0%',
    vsBaseline: '10.0x',
    avgDays: '43.9',
    bestWin: '13d',
    avgGold: '25.1 gp',
    bestGold: '737 gp',
  },
  {
    strategy: 'heuristic_v2',
    winsOf500: '24 / 500',
    winRate: '4.8%',
    vsBaseline: '24.0x',
    avgDays: '38.2',
    bestWin: '13d',
    avgGold: '26.1 gp',
    bestGold: '636 gp',
    isFeatured: true,
  },
];

export const REPOSITORY_MODULES = [
  {
    path: 'src/star_smuggler/',
    role: 'Pavonis Sector rules engine (pure stdlib), atomic saves, Daring Smuggler bot, Arcade 3.x maps & CLI.',
  },
  {
    path: 'src/barbarian_prince/',
    role: 'Northlands 70-day engine (pure stdlib), hex grid & combat tables, chronicle generator, Arcade UI & map editor.',
  },
  {
    path: 'src/boardengine/',
    role: 'Deprioritized generic rules VM (bdgl.py, vm.py, pack.py), pack validator, and Arcade host launcher.',
  },
  {
    path: 'data/star_smuggler/',
    role: 'Generated sector_map.json, tables.json, and events_catalog.json rebuilt by scripts/build_ss_data.py.',
  },
  {
    path: 'tests/',
    role: 'Stdlib unittest & pytest suite covering mechanics, combat bounds, saves, fuzzing, and autoplay invariants.',
  },
  {
    path: 'docs/',
    role: 'Autoplay strategy analyses, static HTML overview (overview.html), ADR-011, and Dwarfstar Agreement notice.',
  },
];
