import { useMemo, useState } from 'react';
import { Check, Copy, Terminal } from 'lucide-react';
import {
  BARBARIAN_PRINCE_BENCHMARKS,
  KEY_METRICS,
  PROJECTS,
  REPOSITORY_MODULES,
  SCRIPT_ENTRIES,
  STAR_SMUGGLER_BENCHMARKS,
  type ProjectId,
  type ScriptEntry,
} from './data/projectOverview';

type BuilderMode = 'benchmark' | 'watch' | 'terminal' | 'desktop';
type BenchmarkTab = 'star_smuggler' | 'barbarian_prince';
type ScriptFilter = 'All' | ScriptEntry['category'];

const HERO_IMAGE = '/src/assets/images/hero_tabletop_chronicle_1798302599941.jpg';

export function App() {
  const [selectedProject, setSelectedProject] = useState<ProjectId>('star_smuggler');
  const [builderMode, setBuilderMode] = useState<BuilderMode>('benchmark');
  const [seed, setSeed] = useState<number>(1000);
  const [games, setGames] = useState<number>(25);
  const [maxDays, setMaxDays] = useState<number>(100);
  const [strategy, setStrategy] = useState<'heuristic_v2' | 'heuristic_v1' | 'random_baseline' | 'heuristic'>('heuristic_v2');
  const [noviceMode, setNoviceMode] = useState<boolean>(true);
  const [saveStats, setSaveStats] = useState<boolean>(true);
  const [watchDelay, setWatchDelay] = useState<number>(0);
  const [packPath, setPackPath] = useState<'packs/ashen_road'>('packs/ashen_road');
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const [benchmarkTab, setBenchmarkTab] = useState<BenchmarkTab>('star_smuggler');
  const [scriptFilter, setScriptFilter] = useState<ScriptFilter>('All');

  const handleProjectChange = (pid: ProjectId) => {
    setSelectedProject(pid);
    if (pid === 'star_smuggler') {
      setSeed(1000);
      setGames(25);
      setStrategy('heuristic_v2');
    } else if (pid === 'barbarian_prince') {
      setSeed(1981);
      setGames(25);
      if (strategy === 'heuristic_v1' || strategy === 'heuristic') {
        setStrategy('heuristic_v2');
      }
    } else {
      setSeed(1);
      setGames(25);
      setStrategy('heuristic');
      if (builderMode === 'watch') {
        setBuilderMode('benchmark');
      }
    }
  };

  const generatedCommands = useMemo(() => {
    if (selectedProject === 'star_smuggler') {
      const stratFlag = strategy === 'heuristic' ? 'heuristic_v2' : strategy;
      const noviceBin = noviceMode ? 'ss-autoplay-novice' : 'ss-autoplay';
      if (builderMode === 'desktop') {
        return {
          uv: 'uv run ss-game',
          python: 'PYTHONPATH=src python3 -m star_smuggler',
          description: 'Starts the Arcade 3.3 Star Smuggler desktop app with Sector, System, and Surface maps and in-game Autoplay Watch.',
        };
      }
      if (builderMode === 'terminal') {
        const flags = [`--seed ${seed}`, noviceMode ? '--novice' : ''].filter(Boolean).join(' ');
        return {
          uv: `uv run ss-cli play ${flags}`.trim(),
          python: `PYTHONPATH=src python3 -m star_smuggler.tools.cli play ${flags}`.trim(),
          description: 'Launches an interactive terminal campaign with numbered choices and prompt history.',
        };
      }
      if (builderMode === 'watch') {
        const flags = [
          '--watch',
          `--seed ${seed}`,
          `--max-days ${maxDays}`,
          `--strategy ${stratFlag}`,
          watchDelay > 0 ? `--delay ${watchDelay}` : '',
        ]
          .filter(Boolean)
          .join(' ');
        return {
          uv: `uv run ${noviceBin} ${flags}`.trim(),
          python: `PYTHONPATH=src python3 -m star_smuggler.tools.cli autoplay ${noviceMode ? '--novice ' : ''}${flags}`.trim(),
          description: 'Streams a single headless automated campaign turn-by-turn with narrative event logs to stdout.',
        };
      }
      const flags = [
        `--games ${games}`,
        `--seed ${seed}`,
        `--max-days ${maxDays}`,
        `--strategy ${stratFlag}`,
        saveStats ? '--save-stats' : '',
      ]
        .filter(Boolean)
        .join(' ');
      return {
        uv: `uv run ${noviceBin} ${flags}`.trim(),
        python: `PYTHONPATH=src python3 -m star_smuggler.tools.cli autoplay ${noviceMode ? '--novice ' : ''}${flags}`.trim(),
        description: 'Runs headless multi-seed simulations using stdlib Python and summarizes wins, wealth, and failure reasons.',
      };
    }

    if (selectedProject === 'barbarian_prince') {
      const stratFlag = strategy === 'random_baseline' ? 'random_baseline' : 'heuristic_v2';
      if (builderMode === 'desktop') {
        return {
          uv: 'uv run bp-game',
          python: 'PYTHONPATH=src python3 -m barbarian_prince',
          description: 'Starts the Arcade 3.3 Northlands desktop app, map viewport, chronicle viewer, and live Autoplay Watch.',
        };
      }
      if (builderMode === 'terminal') {
        return {
          uv: `uv run bp-cli --seed ${seed}`,
          python: `PYTHONPATH=src python3 -m barbarian_prince.tools.cli --seed ${seed}`,
          description: 'Starts interactive terminal play for Barbarian Prince with undo and save support.',
        };
      }
      if (builderMode === 'watch') {
        const flags = [
          `--seed ${seed}`,
          `--strategy ${stratFlag}`,
          watchDelay > 0 ? `--delay ${watchDelay}` : '',
        ]
          .filter(Boolean)
          .join(' ');
        return {
          uv: `uv run bp-autoplay ${flags}`.trim(),
          python: `PYTHONPATH=src python3 -m barbarian_prince.tools.cli --autoplay ${flags}`.trim(),
          description: 'Runs a single headless Barbarian Prince campaign in the terminal with full daily event narration.',
        };
      }
      const flags = [`--games ${games}`, `--seed ${seed}`, `--strategy ${stratFlag}`].join(' ');
      return {
        uv: `uv run bp-benchmark ${flags}`,
        python: `PYTHONPATH=src python3 -m barbarian_prince.tools.cli --benchmark ${games} --seed ${seed} --strategy ${stratFlag}`,
        description: 'Benchmarks N headless campaigns across consecutive seeds and persists aggregate outcomes to bot_stats.json.',
      };
    }

    const beStrat = strategy === 'random_baseline' ? 'random' : 'heuristic';
    if (builderMode === 'desktop') {
      return {
        uv: 'uv run boardengine-ui',
        python: 'PYTHONPATH=src python3 -m boardengine.ui.app',
        description: 'Launches the generic Arcade 3.3 pack launcher interface (experimental companion module).',
      };
    }
    if (builderMode === 'terminal') {
      return {
        uv: `uv run boardengine play ${packPath} --seed ${seed}`,
        python: `PYTHONPATH=src python3 -m boardengine.cli play ${packPath} --seed ${seed}`,
        description: 'Starts a terminal session using any validated pack directory.',
      };
    }
    const flags = [packPath, `--games ${games}`, `--seed ${seed}`, `--strategy ${beStrat}`, saveStats ? '--save-stats' : '']
      .filter(Boolean)
      .join(' ');
    return {
      uv: `uv run boardengine-autoplay ${flags}`,
      python: `PYTHONPATH=src python3 -m boardengine.cli autoplay ${flags}`,
      description: 'Executes automated runs against the generic rules VM for a target game pack.',
    };
  }, [builderMode, games, maxDays, noviceMode, packPath, saveStats, seed, selectedProject, strategy, watchDelay]);

  const filteredScripts = useMemo(() => {
    if (scriptFilter === 'All') {
      return SCRIPT_ENTRIES;
    }
    return SCRIPT_ENTRIES.filter((entry) => entry.category === scriptFilter);
  }, [scriptFilter]);

  const copyText = async (text: string, id: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      window.setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 1600);
    } catch {
      setCopiedId(null);
    }
  };

  return (
    <div id="top" className="min-h-screen bg-[#FAF9F6] text-zinc-900">
      {/* Sticky Top Bar — Strict 3-Zone Contract */}
      <header className="sticky top-0 z-30 border-b border-[#E5E2DA] bg-[#FAF9F6]/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-[1200px] items-center justify-between gap-8 px-6 py-4">
          <a
            href="#top"
            className="font-display text-lg font-semibold tracking-tight text-zinc-900 whitespace-nowrap shrink-0"
          >
            Heritage Tabletop Conversions
          </a>

          <nav className="hidden md:flex items-center gap-7 text-sm font-medium text-zinc-600" aria-label="Primary">
            <a href="#projects" className="hover:text-zinc-900 transition-colors whitespace-nowrap shrink-0">
              Projects
            </a>
            <a href="#commands" className="hover:text-zinc-900 transition-colors whitespace-nowrap shrink-0">
              Commands
            </a>
            <a href="#benchmarks" className="hover:text-zinc-900 transition-colors whitespace-nowrap shrink-0">
              Benchmarks
            </a>
            <a href="#architecture" className="hover:text-zinc-900 transition-colors whitespace-nowrap shrink-0">
              Architecture
            </a>
            <a href="/docs/overview.html" className="hover:text-zinc-900 transition-colors whitespace-nowrap shrink-0">
              Static Docs
            </a>
          </nav>

          <div className="flex items-center shrink-0">
            <a
              href="#commands"
              className="rounded-lg bg-blue-700 px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-blue-800 whitespace-nowrap shrink-0"
            >
              Configure Run
            </a>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1200px] px-6">
        {/* Hero Section */}
        <section className="py-16 md:py-20 border-b border-[#E5E2DA]">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-stretch">
            <div className="lg:col-span-6 flex flex-col justify-between gap-8">
              <div className="space-y-5">
                <p className="text-xs font-medium tracking-wide text-zinc-500">
                  Python 3.11 · Arcade 3.3 · Pydantic v2 · uv
                </p>
                <h1 className="font-display text-[clamp(2.25rem,4vw,3.5rem)] leading-[1.08] tracking-tight text-zinc-900 [text-wrap:balance]">
                  Classic Solitaire Strategy, Rebuilt in Python
                </h1>
                <p className="max-w-xl text-base leading-relaxed text-zinc-600">
                  Dedicated headless rule engines and Arcade desktop editions of the 1981 and 1982 Heritage USA
                  solitaire classics <strong className="font-semibold text-zinc-900">Barbarian Prince</strong> and{' '}
                  <strong className="font-semibold text-zinc-900">Star Smuggler</strong>, shipped with one-command{' '}
                  <code className="font-mono text-sm text-zinc-800">uv run</code> headless autoplay bots.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-5 pt-2">
                <a
                  href="#commands"
                  className="rounded-lg bg-zinc-900 px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-zinc-800 whitespace-nowrap shrink-0"
                >
                  Open Autoplay Builder
                </a>
                <a
                  href="#benchmarks"
                  className="text-sm font-medium text-blue-700 hover:text-blue-800 hover:underline whitespace-nowrap shrink-0"
                >
                  Inspect 20-Game Benchmarks
                </a>
              </div>
            </div>

            <div className="lg:col-span-6">
              <div className="relative h-full min-h-[280px] overflow-hidden rounded-xl border border-[#E5E2DA] bg-[#EFECE4]">
                <img
                  src={HERO_IMAGE}
                  alt="Editorial flat-lay photograph of hex-crawl wilderness map, space sector chart, brass dice, and tokens"
                  referrerPolicy="no-referrer"
                  className="h-full w-full object-cover"
                />
              </div>
            </div>
          </div>

          {/* 4-Column Quantitative KPI Strip */}
          <div className="mt-12 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 border border-[#E5E2DA] rounded-xl bg-white divide-y sm:divide-y-0 sm:divide-x divide-[#E5E2DA]">
            {KEY_METRICS.map((metric) => (
              <div key={metric.label} className="p-6 space-y-1.5">
                <div className="text-xs font-medium text-zinc-500">{metric.label}</div>
                <div className="font-mono text-3xl font-semibold tracking-tight text-zinc-900 tabular-nums">
                  {metric.value}
                </div>
                <div className="text-xs leading-relaxed text-zinc-500">{metric.detail}</div>
              </div>
            ))}
          </div>
        </section>

        {/* Section 01: Projects Showcase */}
        <section id="projects" className="py-16 md:py-20 border-b border-[#E5E2DA] space-y-10">
          <div className="max-w-2xl space-y-3">
            <h2 className="font-display text-3xl tracking-tight text-zinc-900">
              01. Included Engines &amp; Desktop Editions
            </h2>
            <p className="text-base leading-relaxed text-zinc-600">
              Both flagship titles separate pure standard-library simulation state from the Arcade rendering layer, so
              every ruleset runs identically in desktop windows, interactive terminals, and headless batch benchmarks.
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            {PROJECTS.slice(0, 2).map((project) => (
              <article
                key={project.id}
                className="flex flex-col overflow-hidden rounded-xl border border-[#E5E2DA] bg-white"
              >
                {project.image && (
                  <div className="aspect-[16/10] w-full overflow-hidden border-b border-[#E5E2DA] bg-[#EFECE4]">
                    <img
                      src={project.image}
                      alt={project.imageAlt ?? project.title}
                      referrerPolicy="no-referrer"
                      className="h-full w-full object-cover"
                    />
                  </div>
                )}
                <div className="flex flex-1 flex-col justify-between p-6 md:p-8 space-y-6">
                  <div className="space-y-4">
                    <div className="flex items-center gap-2 text-xs text-zinc-500">
                      <span>{project.index}</span>
                      <span aria-hidden="true">·</span>
                      <span>{project.yearAndAuthor}</span>
                      <span aria-hidden="true">·</span>
                      <span>{project.statusNote}</span>
                    </div>
                    <h3 className="font-display text-2xl font-semibold tracking-tight text-zinc-900">
                      {project.title}
                    </h3>
                    <p className="text-sm leading-relaxed text-zinc-600">{project.lead}</p>
                    <ul className="space-y-2.5 pt-1 text-sm leading-relaxed text-zinc-700">
                      {project.highlights.map((item) => (
                        <li key={item} className="flex gap-3">
                          <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-zinc-400" aria-hidden="true" />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div className="space-y-2 border-t border-[#E5E2DA] pt-5">
                    <div className="text-xs font-medium text-zinc-500">Quick Launch Commands</div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <button
                        type="button"
                        onClick={() => copyText(project.autoplayCmd, `${project.id}-auto`)}
                        className="flex items-center justify-between gap-2 rounded-lg border border-[#E5E2DA] bg-[#FAF9F6] px-3 py-2 text-left font-mono text-xs text-zinc-800 transition-colors hover:border-zinc-400"
                      >
                        <span className="truncate">{project.autoplayCmd}</span>
                        {copiedId === `${project.id}-auto` ? (
                          <Check className="h-3.5 w-3.5 shrink-0 text-blue-700" />
                        ) : (
                          <Copy className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => copyText(project.benchmarkCmd, `${project.id}-bench`)}
                        className="flex items-center justify-between gap-2 rounded-lg border border-[#E5E2DA] bg-[#FAF9F6] px-3 py-2 text-left font-mono text-xs text-zinc-800 transition-colors hover:border-zinc-400"
                      >
                        <span className="truncate">{project.benchmarkCmd}</span>
                        {copiedId === `${project.id}-bench` ? (
                          <Check className="h-3.5 w-3.5 shrink-0 text-blue-700" />
                        ) : (
                          <Copy className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
                        )}
                      </button>
                    </div>
                  </div>
                </div>
              </article>
            ))}
          </div>

          {/* Deprioritized Companion Note */}
          {PROJECTS[2] && (
            <div className="rounded-xl border border-[#E5E2DA] bg-[#F3F1EC] p-6 md:p-7 flex flex-col md:flex-row md:items-center justify-between gap-6">
              <div className="space-y-2 max-w-2xl">
                <div className="flex items-center gap-2 text-xs text-zinc-500">
                  <span>{PROJECTS[2].index}</span>
                  <span aria-hidden="true">·</span>
                  <span>{PROJECTS[2].yearAndAuthor}</span>
                  <span aria-hidden="true">·</span>
                  <span>{PROJECTS[2].statusNote}</span>
                </div>
                <h3 className="font-display text-xl font-semibold text-zinc-900">{PROJECTS[2].title}</h3>
                <p className="text-sm leading-relaxed text-zinc-600">{PROJECTS[2].lead}</p>
              </div>
              <div className="shrink-0">
                <button
                  type="button"
                  onClick={() => copyText(PROJECTS[2].autoplayCmd, 'boardengine-auto')}
                  className="inline-flex items-center gap-2.5 rounded-lg border border-[#D8D4CA] bg-white px-4 py-2.5 font-mono text-xs text-zinc-800 transition-colors hover:border-zinc-400 whitespace-nowrap shrink-0"
                >
                  <span>{PROJECTS[2].autoplayCmd}</span>
                  {copiedId === 'boardengine-auto' ? (
                    <Check className="h-3.5 w-3.5 text-blue-700" />
                  ) : (
                    <Copy className="h-3.5 w-3.5 text-zinc-400" />
                  )}
                </button>
              </div>
            </div>
          )}
        </section>

        {/* Section 02: Interactive uv Run & Headless Autoplay Composer + Reference */}
        <section id="commands" className="py-16 md:py-20 border-b border-[#E5E2DA] space-y-10">
          <div className="max-w-2xl space-y-3">
            <h2 className="font-display text-3xl tracking-tight text-zinc-900">
              02. Headless Autoplay &amp; <code className="font-mono text-2xl">uv run</code> Options
            </h2>
            <p className="text-base leading-relaxed text-zinc-600">
              Dedicated script entry points defined in <code className="font-mono text-sm text-zinc-800">pyproject.toml</code>{' '}
              run single watched terminal campaigns or multi-seed headless benchmarks directly via{' '}
              <code className="font-mono text-sm text-zinc-800">uv run</code> after{' '}
              <code className="font-mono text-sm text-zinc-800">uv sync --extra dev</code>.
            </p>
          </div>

          {/* Interactive Command Builder */}
          <div className="rounded-xl border border-[#E5E2DA] bg-white p-6 md:p-8 space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E5E2DA] pb-5">
              <div className="flex flex-wrap items-center gap-2">
                {(
                  [
                    ['star_smuggler', 'Star Smuggler'],
                    ['barbarian_prince', 'Barbarian Prince'],
                    ['boardengine', 'BoardEngine'],
                  ] as const
                ).map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => handleProjectChange(id)}
                    className={`rounded-lg px-3.5 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 ${
                      selectedProject === id
                        ? 'bg-zinc-900 text-white'
                        : 'bg-[#F3F1EC] text-zinc-700 hover:bg-[#E7E4DC]'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-1.5 rounded-lg bg-[#F3F1EC] p-1">
                {(
                  [
                    ['benchmark', 'Headless Benchmark'],
                    ...(selectedProject !== 'boardengine' ? [['watch', 'Headless Watch']] : []),
                    ['terminal', 'Terminal Play'],
                    ['desktop', 'Desktop Arcade'],
                  ] as Array<[BuilderMode, string]>
                ).map(([mode, label]) => (
                  <button
                    key={mode}
                    type="button"
                    onClick={() => setBuilderMode(mode)}
                    className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 ${
                      builderMode === mode
                        ? 'bg-white text-zinc-900 shadow-xs'
                        : 'text-zinc-600 hover:text-zinc-900'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            {/* Option Controls */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
              <label className="space-y-1.5 block">
                <span className="text-xs font-medium text-zinc-600">Starting Seed</span>
                <input
                  type="number"
                  min={1}
                  max={999999}
                  value={seed}
                  onChange={(e) => setSeed(Math.max(1, Number(e.target.value) || 1))}
                  className="w-full rounded-lg border border-[#E5E2DA] bg-[#FAF9F6] px-3 py-2 font-mono text-sm text-zinc-900 tabular-nums focus:border-blue-700 focus:outline-none"
                />
              </label>

              {builderMode === 'benchmark' && (
                <label className="space-y-1.5 block">
                  <span className="text-xs font-medium text-zinc-600">Games Count (--games)</span>
                  <input
                    type="number"
                    min={1}
                    max={1000}
                    value={games}
                    onChange={(e) => setGames(Math.max(1, Number(e.target.value) || 1))}
                    className="w-full rounded-lg border border-[#E5E2DA] bg-[#FAF9F6] px-3 py-2 font-mono text-sm text-zinc-900 tabular-nums focus:border-blue-700 focus:outline-none"
                  />
                </label>
              )}

              {(builderMode === 'benchmark' || builderMode === 'watch') && (
                <label className="space-y-1.5 block">
                  <span className="text-xs font-medium text-zinc-600">Policy Strategy (--strategy)</span>
                  <select
                    value={strategy}
                    onChange={(e) =>
                      setStrategy(e.target.value as 'heuristic_v2' | 'heuristic_v1' | 'random_baseline' | 'heuristic')
                    }
                    className="w-full rounded-lg border border-[#E5E2DA] bg-[#FAF9F6] px-3 py-2 font-mono text-sm text-zinc-900 focus:border-blue-700 focus:outline-none"
                  >
                    {selectedProject === 'star_smuggler' && (
                      <>
                        <option value="heuristic_v2">heuristic_v2 (Daring Smuggler)</option>
                        <option value="heuristic_v1">heuristic_v1 (Legacy Baseline)</option>
                        <option value="random_baseline">random_baseline</option>
                      </>
                    )}
                    {selectedProject === 'barbarian_prince' && (
                      <>
                        <option value="heuristic_v2">heuristic_v2 (EV Optimal)</option>
                        <option value="random_baseline">random_baseline</option>
                      </>
                    )}
                    {selectedProject === 'boardengine' && (
                      <>
                        <option value="heuristic">heuristic</option>
                        <option value="random_baseline">random</option>
                      </>
                    )}
                  </select>
                </label>
              )}

              {selectedProject === 'star_smuggler' && (builderMode === 'benchmark' || builderMode === 'watch') && (
                <label className="space-y-1.5 block">
                  <span className="text-xs font-medium text-zinc-600">Day Horizon (--max-days)</span>
                  <input
                    type="number"
                    min={10}
                    max={500}
                    value={maxDays}
                    onChange={(e) => setMaxDays(Math.max(10, Number(e.target.value) || 80))}
                    className="w-full rounded-lg border border-[#E5E2DA] bg-[#FAF9F6] px-3 py-2 font-mono text-sm text-zinc-900 tabular-nums focus:border-blue-700 focus:outline-none"
                  />
                </label>
              )}

              {builderMode === 'watch' && (
                <label className="space-y-1.5 block">
                  <span className="text-xs font-medium text-zinc-600">Step Delay Seconds (--delay)</span>
                  <input
                    type="number"
                    min={0}
                    max={5}
                    step={0.05}
                    value={watchDelay}
                    onChange={(e) => setWatchDelay(Math.max(0, Number(e.target.value) || 0))}
                    className="w-full rounded-lg border border-[#E5E2DA] bg-[#FAF9F6] px-3 py-2 font-mono text-sm text-zinc-900 tabular-nums focus:border-blue-700 focus:outline-none"
                  />
                </label>
              )}

              {selectedProject === 'boardengine' && (builderMode === 'benchmark' || builderMode === 'terminal') && (
                <label className="space-y-1.5 block">
                  <span className="text-xs font-medium text-zinc-600">Pack Path</span>
                  <select
                    value={packPath}
                    onChange={(e) => setPackPath(e.target.value as 'packs/ashen_road')}
                    className="w-full rounded-lg border border-[#E5E2DA] bg-[#FAF9F6] px-3 py-2 font-mono text-sm text-zinc-900 focus:border-blue-700 focus:outline-none"
                  >
                    <option value="packs/ashen_road">packs/ashen_road (Validated)</option>
                  </select>
                </label>
              )}
            </div>

            {/* Boolean Flags */}
            {(selectedProject === 'star_smuggler' ||
              (selectedProject === 'boardengine' && builderMode === 'benchmark')) && (
              <div className="flex flex-wrap items-center gap-6 text-sm text-zinc-700">
                {selectedProject === 'star_smuggler' && builderMode !== 'desktop' && (
                  <label className="inline-flex items-center gap-2.5 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={noviceMode}
                      onChange={(e) => setNoviceMode(e.target.checked)}
                      className="h-4 w-4 rounded border-zinc-300 text-blue-700 focus:ring-blue-700"
                    />
                    <span>Novice Mortgage (25,000 S loan, 3,500 S starting cash)</span>
                  </label>
                )}
                {builderMode === 'benchmark' && (
                  <label className="inline-flex items-center gap-2.5 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={saveStats}
                      onChange={(e) => setSaveStats(e.target.checked)}
                      className="h-4 w-4 rounded border-zinc-300 text-blue-700 focus:ring-blue-700"
                    />
                    <span>Persist results to <code className="font-mono text-xs">bot_stats.json</code> (--save-stats)</span>
                  </label>
                )}
              </div>
            )}

            {/* Generated Output */}
            <div className="rounded-lg bg-zinc-900 p-5 text-zinc-100 space-y-4">
              <div className="flex items-start justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 text-xs font-medium text-zinc-400">
                    <Terminal className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Primary uv Command</span>
                  </div>
                  <p className="text-xs text-zinc-400">{generatedCommands.description}</p>
                </div>
                <button
                  type="button"
                  onClick={() => copyText(generatedCommands.uv, 'builder-uv')}
                  className="inline-flex items-center gap-2 rounded-md bg-blue-700 px-3.5 py-2 text-xs font-semibold text-white transition-colors hover:bg-blue-600 whitespace-nowrap shrink-0"
                >
                  {copiedId === 'builder-uv' ? (
                    <>
                      <Check className="h-3.5 w-3.5" />
                      <span>Copied</span>
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" />
                      <span>Copy Command</span>
                    </>
                  )}
                </button>
              </div>
              <pre className="overflow-x-auto rounded-md bg-zinc-950/70 px-4 py-3 font-mono text-sm text-zinc-100">
                <code>{generatedCommands.uv}</code>
              </pre>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-400">
                <span>
                  Direct Python module equivalent:{' '}
                  <code className="font-mono text-zinc-200">{generatedCommands.python}</code>
                </span>
                <button
                  type="button"
                  onClick={() => copyText(generatedCommands.python, 'builder-py')}
                  className="text-zinc-300 underline-offset-2 hover:text-white hover:underline whitespace-nowrap shrink-0"
                >
                  {copiedId === 'builder-py' ? 'Copied Python fallback' : 'Copy Python fallback'}
                </button>
              </div>
            </div>
          </div>

          {/* Complete pyproject.toml Script Reference Table */}
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <h3 className="font-display text-xl font-semibold text-zinc-900">
                Complete <code className="font-mono text-lg">[project.scripts]</code> Entry Points
              </h3>
              <div className="flex flex-wrap items-center gap-1 rounded-lg bg-[#F3F1EC] p-1">
                {(['All', 'Headless Autoplay', 'Terminal CLI', 'Desktop UI', 'Validation'] as ScriptFilter[]).map(
                  (category) => (
                    <button
                      key={category}
                      type="button"
                      onClick={() => setScriptFilter(category)}
                      className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 ${
                        scriptFilter === category
                          ? 'bg-white text-zinc-900 shadow-xs'
                          : 'text-zinc-600 hover:text-zinc-900'
                      }`}
                    >
                      {category}
                    </button>
                  ),
                )}
              </div>
            </div>

            <div className="overflow-x-auto rounded-xl border border-[#E5E2DA] bg-white">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-[#E5E2DA] bg-[#F6F4EE] text-xs font-medium text-zinc-600">
                    <th className="px-4 py-3 font-medium">Command</th>
                    <th className="px-4 py-3 font-medium">Project</th>
                    <th className="px-4 py-3 font-medium">Example Usage</th>
                    <th className="px-4 py-3 font-medium">Behavior</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E2DA]">
                  {filteredScripts.map((entry) => (
                    <tr key={entry.command} className="hover:bg-[#FAF9F6]">
                      <td className="px-4 py-3.5 font-mono text-xs font-semibold text-zinc-900 whitespace-nowrap">
                        {entry.command}
                      </td>
                      <td className="px-4 py-3.5 text-xs text-zinc-600 whitespace-nowrap">{entry.project}</td>
                      <td className="px-4 py-3.5 font-mono text-xs text-zinc-700 whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => copyText(entry.example, entry.command)}
                          title="Copy example command"
                          className="inline-flex items-center gap-2 hover:text-blue-700 transition-colors"
                        >
                          <span>{entry.example}</span>
                          {copiedId === entry.command ? (
                            <Check className="h-3 w-3 text-blue-700" />
                          ) : (
                            <Copy className="h-3 w-3 text-zinc-400" />
                          )}
                        </button>
                      </td>
                      <td className="px-4 py-3.5 text-xs leading-relaxed text-zinc-600 min-w-[260px]">
                        {entry.summary}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        {/* Section 03: Benchmark Proof */}
        <section id="benchmarks" className="py-16 md:py-20 border-b border-[#E5E2DA] space-y-8">
          <div className="flex flex-wrap items-end justify-between gap-6">
            <div className="max-w-2xl space-y-3">
              <h2 className="font-display text-3xl tracking-tight text-zinc-900">
                03. Empirical Autoplay Heuristic Benchmarks
              </h2>
              <p className="text-base leading-relaxed text-zinc-600">
                Measured headlessly across identical deterministic seed sequences, comparing baseline heuristics against
                the tuned <code className="font-mono text-sm text-zinc-800">heuristic_v2</code> agents.
              </p>
            </div>

            <div className="flex items-center gap-1 rounded-lg bg-[#F3F1EC] p-1">
              <button
                type="button"
                onClick={() => setBenchmarkTab('star_smuggler')}
                className={`rounded-md px-3.5 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 ${
                  benchmarkTab === 'star_smuggler'
                    ? 'bg-white text-zinc-900 shadow-xs'
                    : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                Star Smuggler (20 Seeds)
              </button>
              <button
                type="button"
                onClick={() => setBenchmarkTab('barbarian_prince')}
                className={`rounded-md px-3.5 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 ${
                  benchmarkTab === 'barbarian_prince'
                    ? 'bg-white text-zinc-900 shadow-xs'
                    : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                Barbarian Prince (500 Seeds)
              </button>
            </div>
          </div>

          {benchmarkTab === 'star_smuggler' ? (
            <div className="space-y-6">
              <div className="overflow-x-auto rounded-xl border border-[#E5E2DA] bg-white">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E5E2DA] bg-[#F6F4EE] font-medium text-zinc-600">
                      <th className="px-4 py-3">Strategy</th>
                      <th className="px-4 py-3">Difficulty</th>
                      <th className="px-4 py-3">W / D / T</th>
                      <th className="px-4 py-3">Win Rate</th>
                      <th className="px-4 py-3">Avg Days</th>
                      <th className="px-4 py-3">Avg Wealth (Peak)</th>
                      <th className="px-4 py-3">Unique Nodes</th>
                      <th className="px-4 py-3">Unique Systems</th>
                      <th className="px-4 py-3">Avg Trades</th>
                      <th className="px-4 py-3">Wagers (20g)</th>
                      <th className="px-4 py-3">Event Refs</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5E2DA] tabular-nums">
                    {STAR_SMUGGLER_BENCHMARKS.map((row) => (
                      <tr
                        key={`${row.strategy}-${row.mode}`}
                        className={row.isFeatured ? 'bg-blue-50/40 font-medium text-zinc-900' : 'text-zinc-700'}
                      >
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.strategy}</td>
                        <td className="px-4 py-3 whitespace-nowrap">{row.mode}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.record}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.winRate}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.avgDays}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">
                          {row.avgWealth} ({row.peakWealth})
                        </td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.uniqueNodes}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.uniqueSystems}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.avgTrades}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.wagers}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.uniqueEvents}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-6 text-sm leading-relaxed text-zinc-600">
                <div className="rounded-xl border border-[#E5E2DA] bg-white p-5 space-y-2">
                  <h4 className="font-semibold text-zinc-900">Gambling Caps &amp; Cooldowns</h4>
                  <p>
                    Enforces an 8-wager career ceiling, 3-day cooldown, 4-day post-loss moratorium, and strict bankroll
                    checks, cutting wagers by 49–70% and ending multi-day casino loops.
                  </p>
                </div>
                <div className="rounded-xl border border-[#E5E2DA] bg-white p-5 space-y-2">
                  <h4 className="font-semibold text-zinc-900">Broad Sector Exploration</h4>
                  <p>
                    Scores unvisited systems and surface hubs while blocking empty asteroid sweeps and immediate
                    backtracks, averaging 41.7–43.5 unique locations across 6.5+ star systems per campaign.
                  </p>
                </div>
                <div className="rounded-xl border border-[#E5E2DA] bg-white p-5 space-y-2">
                  <h4 className="font-semibold text-zinc-900">Ship Reclaim &amp; Refueling</h4>
                  <p>
                    Uses intra-system BFS homing to reunite Duke with a parked ship after walking into restricted
                    districts, and prioritizes orbital stations on systems like Byzantium that lack surface spaceports.
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <div className="space-y-6">
              <div className="overflow-x-auto rounded-xl border border-[#E5E2DA] bg-white">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E5E2DA] bg-[#F6F4EE] font-medium text-zinc-600">
                      <th className="px-4 py-3">Strategy</th>
                      <th className="px-4 py-3">Wins / 500 Seeds</th>
                      <th className="px-4 py-3">Win Rate</th>
                      <th className="px-4 py-3">Relative Lift</th>
                      <th className="px-4 py-3">Avg Days</th>
                      <th className="px-4 py-3">Fastest Win</th>
                      <th className="px-4 py-3">Avg Final Gold</th>
                      <th className="px-4 py-3">Peak Gold</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5E2DA] tabular-nums">
                    {BARBARIAN_PRINCE_BENCHMARKS.map((row) => (
                      <tr
                        key={row.strategy}
                        className={row.isFeatured ? 'bg-blue-50/40 font-medium text-zinc-900' : 'text-zinc-700'}
                      >
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.strategy}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.winsOf500}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.winRate}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.vsBaseline}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.avgDays}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.bestWin}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.avgGold}</td>
                        <td className="px-4 py-3 font-mono whitespace-nowrap">{row.bestGold}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-6 text-sm leading-relaxed text-zinc-600">
                <div className="rounded-xl border border-[#E5E2DA] bg-white p-5 space-y-2">
                  <h4 className="font-semibold text-zinc-900">Alternate Victory Sprints</h4>
                  <p>
                    Prioritizes sprinting to Huldra Castle with the True Heir, Ogon/Weshor with the Royal Helm, or
                    crossing north of the Tragoth River with the Staff of Command.
                  </p>
                </div>
                <div className="rounded-xl border border-[#E5E2DA] bg-white p-5 space-y-2">
                  <h4 className="font-semibold text-zinc-900">Anti-Lingering &amp; Castle Routing</h4>
                  <p>
                    Forbids 0-hex stop-travel dead days, caps town news/audience/ruins loops per stay, enforces
                    post-visit cooldowns, and prioritizes temples and major castles over Cumry boomerang loops.
                  </p>
                </div>
                <div className="rounded-xl border border-[#E5E2DA] bg-white p-5 space-y-2">
                  <h4 className="font-semibold text-zinc-900">Spectre &amp; Farmland Traps</h4>
                  <p>
                    Retreats automatically from Spectre combat unless carrying magical gear or blessings, and skips risky
                    farmland hunting when food rations already cover daily upkeep.
                  </p>
                </div>
              </div>
            </div>
          )}
        </section>

        {/* Section 04: Architecture & Licensing */}
        <section id="architecture" className="py-16 md:py-20 space-y-10">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10">
            <div className="lg:col-span-7 space-y-5">
              <h2 className="font-display text-3xl tracking-tight text-zinc-900">
                04. Repository Map &amp; Verification
              </h2>
              <p className="text-base leading-relaxed text-zinc-600">
                Headless rule engines inside <code className="font-mono text-sm text-zinc-800">engine/</code> stay pure
                Python standard library with deterministic seeded RNG and JSON round-trip serialization.
              </p>

              <div className="rounded-xl border border-[#E5E2DA] bg-white divide-y divide-[#E5E2DA]">
                {REPOSITORY_MODULES.map((mod) => (
                  <div key={mod.path} className="p-4 flex flex-col sm:flex-row sm:items-baseline gap-2 sm:gap-5">
                    <code className="font-mono text-xs font-semibold text-zinc-900 sm:w-44 shrink-0">
                      {mod.path}
                    </code>
                    <span className="text-sm leading-relaxed text-zinc-600">{mod.role}</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="lg:col-span-5 flex flex-col justify-between gap-6 rounded-xl border border-[#E5E2DA] bg-white p-6 md:p-7">
              <div className="space-y-4">
                <h3 className="font-display text-2xl font-semibold text-zinc-900">Test Suite &amp; Licensing</h3>
                <p className="text-sm leading-relaxed text-zinc-600">
                  Run the full unit, combat-bound, save-slot, and seeded fuzz test suites with either{' '}
                  <code className="font-mono text-xs text-zinc-800">uv</code> or standard-library Python 3.11:
                </p>
                <div className="space-y-2">
                  <button
                    type="button"
                    onClick={() => copyText('uv run pytest', 'test-pytest')}
                    className="flex w-full items-center justify-between gap-2 rounded-lg border border-[#E5E2DA] bg-[#FAF9F6] px-3.5 py-2.5 text-left font-mono text-xs text-zinc-800 hover:border-zinc-400"
                  >
                    <span>uv run pytest</span>
                    {copiedId === 'test-pytest' ? (
                      <Check className="h-3.5 w-3.5 text-blue-700" />
                    ) : (
                      <Copy className="h-3.5 w-3.5 text-zinc-400" />
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      copyText(
                        'PYTHONPATH=src python3 -m unittest tests/test_star_smuggler.py tests/test_autoplay.py',
                        'test-unittest',
                      )
                    }
                    className="flex w-full items-center justify-between gap-2 rounded-lg border border-[#E5E2DA] bg-[#FAF9F6] px-3.5 py-2.5 text-left font-mono text-xs text-zinc-800 hover:border-zinc-400"
                  >
                    <span className="truncate">
                      PYTHONPATH=src python3 -m unittest tests/test_star_smuggler.py ...
                    </span>
                    {copiedId === 'test-unittest' ? (
                      <Check className="h-3.5 w-3.5 text-blue-700" />
                    ) : (
                      <Copy className="h-3.5 w-3.5 text-zinc-400" />
                    )}
                  </button>
                </div>
              </div>

              <div className="border-t border-[#E5E2DA] pt-5 space-y-2 text-xs leading-relaxed text-zinc-500">
                <div className="font-semibold text-zinc-800">Dwarfstar Distribution Agreement</div>
                <p>
                  Original Heritage USA / Dwarfstar rules and event text remain copyright Reaper Miniatures and are
                  distributed strictly free of charge under the April 21, 2003 Dwarfstar Distribution Agreement (
                  <code className="font-mono">docs/DWARFSTAR_AGREEMENT.txt</code>).
                </p>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-[#E5E2DA] bg-[#F3F1EC]">
        <div className="mx-auto flex max-w-[1200px] flex-col sm:flex-row items-start sm:items-center justify-between gap-4 px-6 py-8 text-xs text-zinc-600">
          <div className="space-y-1">
            <div className="font-medium text-zinc-900">Heritage Tabletop Conversions</div>
            <div>Python 3.11 &amp; Arcade 3.3 editions of Barbarian Prince (1981) and Star Smuggler (1982).</div>
          </div>
          <div className="flex flex-wrap items-center gap-6">
            <a href="#projects" className="hover:text-zinc-900">
              Projects
            </a>
            <a href="#commands" className="hover:text-zinc-900">
              uv Commands
            </a>
            <a href="#benchmarks" className="hover:text-zinc-900">
              Benchmarks
            </a>
            <a href="/docs/overview.html" className="hover:text-zinc-900">
              Static HTML Overview
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}

export default App;
