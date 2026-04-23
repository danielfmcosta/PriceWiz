<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>pricewiz_fetch — API Reference</title>
<style>
:root {
  --fg: #1f2328;
  --fg-muted: #656d76;
  --bg: #ffffff;
  --bg-code: #f6f8fa;
  --bg-code-block: #f6f8fa;
  --border: #d0d7de;
  --border-muted: #d8dee4;
  --link: #0969da;
  --accent: #0f6e56;
}
@media (prefers-color-scheme: dark) {
  :root {
    --fg: #e6edf3;
    --fg-muted: #8b949e;
    --bg: #0d1117;
    --bg-code: #161b22;
    --bg-code-block: #161b22;
    --border: #30363d;
    --border-muted: #21262d;
    --link: #58a6ff;
    --accent: #5dcaa5;
  }
}
* { box-sizing: border-box; }
html { font-size: 16px; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  line-height: 1.6;
  color: var(--fg);
  background: var(--bg);
  max-width: 860px;
  margin: 0 auto;
  padding: 2.5rem 1.5rem 5rem;
}
h1, h2, h3, h4 {
  margin: 2rem 0 0.75rem;
  font-weight: 600;
  line-height: 1.25;
}
h1 { font-size: 2rem; padding-bottom: 0.3em; border-bottom: 1px solid var(--border); }
h2 { font-size: 1.5rem; padding-bottom: 0.3em; border-bottom: 1px solid var(--border-muted); margin-top: 2.5rem; }
h3 { font-size: 1.2rem; color: var(--fg); }
h4 { font-size: 1.05rem; color: var(--fg-muted); }
p, ul, ol { margin: 0.75rem 0; }
a { color: var(--link); text-decoration: none; }
a:hover { text-decoration: underline; }
code {
  font-family: "SF Mono", "Menlo", "Monaco", "Consolas", "Liberation Mono", monospace;
  font-size: 0.875em;
  padding: 0.15em 0.35em;
  background: var(--bg-code);
  border-radius: 4px;
  color: var(--accent);
}
pre {
  background: var(--bg-code-block);
  border-radius: 6px;
  padding: 1rem 1.1rem;
  overflow-x: auto;
  font-size: 0.875rem;
  line-height: 1.5;
  margin: 1rem 0;
}
pre code {
  padding: 0;
  background: transparent;
  color: var(--fg);
  font-size: 1em;
}
table {
  border-collapse: collapse;
  margin: 1rem 0;
  display: block;
  overflow-x: auto;
  max-width: 100%;
}
th, td {
  border: 1px solid var(--border);
  padding: 0.5rem 0.85rem;
  text-align: left;
  vertical-align: top;
}
th {
  background: var(--bg-code);
  font-weight: 600;
}
tr:nth-child(2n) td { background: var(--bg-code); }
blockquote {
  margin: 1rem 0;
  padding: 0.25rem 1rem;
  border-left: 3px solid var(--border);
  color: var(--fg-muted);
}
ul, ol { padding-left: 1.75rem; }
li { margin: 0.2rem 0; }
li > p { margin: 0.2rem 0; }
hr { border: none; border-top: 1px solid var(--border); margin: 2rem 0; }
strong { font-weight: 600; }
em { font-style: italic; }
/* subtle header anchor for navigation */
h1:first-of-type { margin-top: 0; }
/* footer */
.doc-footer {
  margin-top: 4rem;
  padding-top: 1.5rem;
  border-top: 1px solid var(--border-muted);
  font-size: 0.82rem;
  color: var(--fg-muted);
}
</style>
</head>
<body>
<h1><code>pricewiz_fetch</code> — API Reference</h1>
<p>Reference for every public and private symbol in <code>pricewiz_fetch.py</code>.<br>
Leading underscore = private helper; everything else is part of the<br>
module's public surface.</p>
<hr>
<h2>Module constants</h2>
<table>
<thead>
<tr>
<th>Name</th>
<th>Type</th>
<th>Value</th>
<th>Purpose</th>
</tr>
</thead>
<tbody>
<tr>
<td><code>SLOTS_PER_DAY</code></td>
<td><code>int</code></td>
<td><code>96</code></td>
<td>24 h × 4 quarter-hours.</td>
</tr>
<tr>
<td><code>SLOTS_PER_HOUR</code></td>
<td><code>int</code></td>
<td><code>4</code></td>
<td>Number of 15-min slots per hour.</td>
</tr>
<tr>
<td><code>V</code>, <code>NV</code>, <code>C</code>, <code>P</code></td>
<td><code>str</code></td>
<td><code>"V"</code>, <code>"NV"</code>, <code>"C"</code>, <code>"P"</code></td>
<td>Tariff labels (Vazio, Fora-de-Vazio, Cheias, Ponta).</td>
</tr>
<tr>
<td><code>SUPPLIERS</code></td>
<td><code>dict</code></td>
<td><em>(see Suppliers section)</em></td>
<td>Hard-coded supplier → id/margin table. Update here when a retailer's rate card changes.</td>
</tr>
<tr>
<td><code>DEFAULT_CONFIG</code></td>
<td><code>dict</code></td>
<td><em>(see below)</em></td>
<td>Built-in fallback; every key a user config can override.</td>
</tr>
</tbody>
</table>
<p><code>DEFAULT_CONFIG</code> shape:</p>
<pre><code class="language-python">{
  &quot;output_folder&quot;: &quot;~/.pricewiz&quot;,
  &quot;log_file&quot;: &quot;fetch.log&quot;,
  &quot;erse&quot;: { &quot;output_file&quot;: &quot;erse.data&quot; },
  &quot;omie&quot;: {
    &quot;output_file&quot;:         &quot;omie.data&quot;,
    &quot;minmax_file&quot;:         &quot;minmax_omie.data&quot;,
    &quot;minmax_window_days&quot;:  7
  },
  &quot;suppliers&quot;: {
    &quot;output_file&quot;: &quot;suppliers.data&quot;
  }
}
</code></pre>
<hr>
<h2>Configuration</h2>
<h3><code>load_config(path: Path | None = None) -&gt; dict</code></h3>
<p>Load the runtime configuration.</p>
<p><strong>Search order</strong> when <code>path</code> is <code>None</code>:<br>
1. <code>./config.json</code> next to the script.<br>
2. <code>~/.pricewiz/config.json</code>.<br>
3. <code>DEFAULT_CONFIG</code>.</p>
<p>User files are shallow-deep merged with <code>DEFAULT_CONFIG</code>, so any key a user<br>
omits falls back to the default. A malformed file is logged as a warning and<br>
treated as missing.</p>
<p><strong>Returns:</strong> <code>dict</code> — always fully populated; callers never need to guard<br>
against <code>KeyError</code>.</p>
<h3><code>_merged(base: dict, override: dict) -&gt; dict</code></h3>
<p>Two-level merge used by <code>load_config</code>. Top level replaces, nested dicts are<br>
updated in place. Does not mutate <code>base</code> — the returned dict is fresh.</p>
<h3><code>resolve_output_dir(config: dict) -&gt; Path</code></h3>
<p>Expand <code>~</code> in <code>config["output_folder"]</code> and create the directory if it<br>
doesn't exist. Returns the absolute <code>Path</code>. Side-effect: directory creation.</p>
<hr>
<h2>Slot arithmetic helpers</h2>
<h3><code>_slot(hour: int, minute: int = 0) -&gt; int</code></h3>
<p>Convert a wall-clock <code>hh:mm</code> into a 15-minute slot index.</p>
<ul>
<li>Slot <code>0</code> covers <code>00:00–00:15</code>; slot <code>95</code> covers <code>23:45–24:00</code>.</li>
<li><code>_slot(24, 0)</code> returns <code>96</code> — valid as an <strong>exclusive</strong> upper bound for <code>range()</code>.</li>
<li>Minute resolution is truncated to 15 min (<code>_slot(9, 37)</code> → slot for 09:30).</li>
</ul>
<pre><code class="language-python">_slot(7)       # 28
_slot(9, 30)   # 38
_slot(24)      # 96    (exclusive end-of-day)
</code></pre>
<h3><code>_paint(intervals, default) -&gt; list[str]</code></h3>
<p>Build a 96-element label vector with <code>default</code> as the base, then paint<br>
half-open <code>[start, end)</code> intervals on top. <strong>Later intervals win</strong>, so put<br>
broad rules first and narrow overrides after.</p>
<table>
<thead>
<tr>
<th>Param</th>
<th>Type</th>
<th>Meaning</th>
</tr>
</thead>
<tbody>
<tr>
<td><code>intervals</code></td>
<td><code>Iterable[tuple[int, int, str]]</code></td>
<td><code>(start_slot, end_slot, label)</code>.</td>
</tr>
<tr>
<td><code>default</code></td>
<td><code>str</code></td>
<td>Label for slots not covered by any interval.</td>
</tr>
</tbody>
</table>
<p>Returns a fresh <code>list[str]</code> of length 96.</p>
<hr>
<h2>ERSE schedule builders</h2>
<p>Each returns a 96-element label vector for one (cycle, season, day-type)<br>
leaf. No parameters; no side effects.</p>
<table>
<thead>
<tr>
<th>Function</th>
<th>Cycle</th>
<th>Season</th>
<th>Day-type</th>
</tr>
</thead>
<tbody>
<tr>
<td><code>diario_bi()</code></td>
<td>Diário BI</td>
<td>both (identical)</td>
<td>all (identical)</td>
</tr>
<tr>
<td><code>diario_tri_winter()</code></td>
<td>Diário TRI</td>
<td>Winter</td>
<td>all</td>
</tr>
<tr>
<td><code>diario_tri_summer()</code></td>
<td>Diário TRI</td>
<td>Summer</td>
<td>all</td>
</tr>
<tr>
<td><code>semanal_bi_weekday()</code></td>
<td>Semanal BI</td>
<td>both (identical)</td>
<td>Mon–Fri</td>
</tr>
<tr>
<td><code>semanal_bi_saturday_winter()</code></td>
<td>Semanal BI</td>
<td>Winter</td>
<td>Saturday</td>
</tr>
<tr>
<td><code>semanal_bi_saturday_summer()</code></td>
<td>Semanal BI</td>
<td>Summer</td>
<td>Saturday</td>
</tr>
<tr>
<td><code>semanal_bi_sunday()</code></td>
<td>Semanal BI</td>
<td>both</td>
<td>Sunday <em>(24h V)</em></td>
</tr>
<tr>
<td><code>semanal_tri_weekday_winter()</code></td>
<td>Semanal TRI</td>
<td>Winter</td>
<td>Mon–Fri</td>
</tr>
<tr>
<td><code>semanal_tri_weekday_summer()</code></td>
<td>Semanal TRI</td>
<td>Summer</td>
<td>Mon–Fri</td>
</tr>
<tr>
<td><code>semanal_tri_saturday_winter()</code></td>
<td>Semanal TRI</td>
<td>Winter</td>
<td>Saturday <em>(no P)</em></td>
</tr>
<tr>
<td><code>semanal_tri_saturday_summer()</code></td>
<td>Semanal TRI</td>
<td>Summer</td>
<td>Saturday <em>(no P)</em></td>
</tr>
<tr>
<td><code>semanal_tri_sunday()</code></td>
<td>Semanal TRI</td>
<td>both</td>
<td>Sunday <em>(24h V)</em></td>
</tr>
</tbody>
</table>
<p>Labels come from <code>{V, NV}</code> for BI cycles, <code>{V, C, P}</code> for TRI cycles.</p>
<hr>
<h2>ERSE top level</h2>
<h3><code>build_erse_dataset() -&gt; dict</code></h3>
<p>Assemble the complete tariff matrix. Pure function, no I/O. Shape:</p>
<pre><code>{
  &quot;CICLO-DIARIO BI&quot;:   { &quot;WINTER&quot;: {&quot;WEEKDAY&quot;:[...], &quot;SATURDAY&quot;:[...], &quot;SUNDAY&quot;:[...]},
                         &quot;SUMMER&quot;: { ... } },
  &quot;CICLO-DIARIO TRI&quot;:  { ... },
  &quot;CICLO-SEMANAL BI&quot;:  { ... },
  &quot;CICLO-SEMANAL TRI&quot;: { ... }
}
</code></pre>
<h3><code>validate_erse_dataset(data: dict) -&gt; None</code></h3>
<p>Shape-check a matrix. For every leaf asserts:<br>
- Length is exactly <code>SLOTS_PER_DAY</code> (96).<br>
- Labels are drawn from the cycle's allowed set (<code>{V, NV}</code> for BI, <code>{V, C, P}</code> for TRI).</p>
<p><strong>Raises:</strong> <code>AssertionError</code> on the first violation, with a message that<br>
identifies the offending cycle/season/day. Intended as a pre-write guard.</p>
<h3><code>write_erse(config: dict) -&gt; bool</code></h3>
<p>End-to-end ERSE pipeline: resolve paths, build, validate, atomically write.</p>
<table>
<thead>
<tr>
<th>Param</th>
<th>Meaning</th>
</tr>
</thead>
<tbody>
<tr>
<td><code>config</code></td>
<td>Fully-populated config dict (use <code>load_config()</code>).</td>
</tr>
</tbody>
</table>
<p><strong>Side effects:</strong> creates <code>output_folder</code>, writes<br>
<code>output_folder/erse.output_file</code>, logs to the configured log file.</p>
<p><strong>Returns:</strong> <code>True</code> on success, <code>False</code> on any exception (logged via<br>
<code>logging.exception</code>, never raised to the caller).</p>
<hr>
<h2>Suppliers</h2>
<h3><code>SUPPLIERS</code> <em>(module-level constant)</em></h3>
<p>Hard-coded lookup table: supplier name → <code>{"id": int, "margin": float}</code>.<br>
The <code>margin</code> is expressed in EUR/kWh and represents the midpoint of that<br>
retailer's published margin range, to be added on top of the<br>
ERSE-regulated base tariff.</p>
<p>Current entries (IDs 1–5): Luzboa, Coopérnico, Goldenergy, EDP Comercial,<br>
Iberdrola. When a retailer updates its rate card, edit this constant and<br>
let any fetch run (or <code>--suppliers-only</code>) regenerate<br>
<code>~/.pricewiz/suppliers.data</code>.</p>
<h3><code>build_suppliers_dataset() -&gt; dict</code></h3>
<p>Return a fresh copy of the supplier table, with margins rounded to 5<br>
decimal places (avoids float-arithmetic noise like <code>0.0065000…0001</code> in<br>
the serialised JSON). Pure, no I/O.</p>
<p>Callers may safely mutate the returned dict — mutations do not leak into<br>
the module-level <code>SUPPLIERS</code> constant.</p>
<h3><code>validate_suppliers_dataset(data: dict) -&gt; None</code></h3>
<p>Shape-check a supplier table. Asserts:<br>
- The table is non-empty.<br>
- Every entry has <code>id</code> and <code>margin</code> keys.<br>
- Every <code>id</code> is a positive integer, globally unique.<br>
- Every <code>margin</code> is a non-negative float below 1 EUR/kWh (sanity bound —<br>
  real margins are in the milli-euro range).</p>
<p><strong>Raises:</strong> <code>AssertionError</code> on the first violation, with a message<br>
identifying the offending supplier.</p>
<h3><code>write_suppliers(config: dict) -&gt; bool</code></h3>
<p>End-to-end suppliers pipeline: build, validate, atomically write.</p>
<table>
<thead>
<tr>
<th>Param</th>
<th>Meaning</th>
</tr>
</thead>
<tbody>
<tr>
<td><code>config</code></td>
<td>Fully-populated config dict (use <code>load_config()</code>).</td>
</tr>
</tbody>
</table>
<p><strong>Side effects:</strong> creates <code>output_folder</code>, writes<br>
<code>output_folder/suppliers.output_file</code>, logs to the configured log file.</p>
<p><strong>Returns:</strong> <code>True</code> on success, <code>False</code> on any exception (logged via<br>
<code>logging.exception</code>, never raised to the caller).</p>
<hr>
<h2>OMIE</h2>
<h3><code>_hourly_to_96_slots(hourly_prices) -&gt; list[float] | None</code></h3>
<p>Expand hourly OMIE prices into exactly 96 quarter-hour slots.</p>
<table>
<thead>
<tr>
<th>Param</th>
<th>Type</th>
<th>Meaning</th>
</tr>
</thead>
<tbody>
<tr>
<td><code>hourly_prices</code></td>
<td><code>Iterable[float \| None]</code></td>
<td>Raw hourly values. <code>None</code> and <code>NaN</code> entries are filtered before counting.</td>
</tr>
</tbody>
</table>
<p><strong>DST handling</strong> is length-driven, decided after filtering invalid entries:</p>
<table>
<thead>
<tr>
<th>Valid entries</th>
<th>Behaviour</th>
</tr>
</thead>
<tbody>
<tr>
<td><code>24</code></td>
<td>Expand 1:4 directly → 96 slots.</td>
</tr>
<tr>
<td><code>23</code></td>
<td>Expand (92 slots) then right-pad with the last value. Typical spring-forward day.</td>
</tr>
<tr>
<td><code>25</code></td>
<td>Expand (100 slots) then truncate the tail. Typical fall-back day.</td>
</tr>
<tr>
<td>other</td>
<td>Best-effort expansion + <code>WARNING</code> log message.</td>
</tr>
</tbody>
</table>
<p>Returns <code>None</code> <strong>only</strong> when zero valid entries remain (library error,<br>
empty response).</p>
<h3><code>_fetch_omie_window(date_ini, date_end) -&gt; pandas.DataFrame | None</code></h3>
<p>One ranged request for <code>[date_ini, date_end]</code> via<br>
<code>OMIEMarginalPriceFileImporter</code>. Normalises the <code>DATE</code> column to <code>datetime64</code><br>
and sorts by date.</p>
<table>
<thead>
<tr>
<th>Param</th>
<th>Type</th>
</tr>
</thead>
<tbody>
<tr>
<td><code>date_ini</code>, <code>date_end</code></td>
<td><code>datetime.date</code></td>
</tr>
</tbody>
</table>
<p><strong>Returns:</strong><br>
- <code>pandas.DataFrame</code> on success (both Iberian zones still present).<br>
- <code>None</code> when the library is missing, the request fails, or the response<br>
  is empty. All failure paths log at <code>WARNING</code>/<code>ERROR</code> — nothing raises.</p>
<h3><code>_extract_day(df_pt, target_date) -&gt; list[float] | None</code></h3>
<p>Pull one day's 96-slot vector out of an already-filtered (<code>PRICE_PT</code>)<br>
DataFrame. Sorts hour columns <code>H1…H25</code> numerically (so <code>H10</code> doesn't come<br>
before <code>H2</code>) and delegates to <code>_hourly_to_96_slots</code>.</p>
<p><strong>Returns <code>None</code> when:</strong><br>
- <code>target_date</code> has no row in the DataFrame (D+1 before publication), or<br>
- <code>_hourly_to_96_slots</code> returned <code>None</code> (all-invalid row).</p>
<h3><code>write_omie(config: dict) -&gt; bool</code></h3>
<p>Fetch <code>[today − minmax_window_days, tomorrow]</code> in a single request, filter<br>
Portugal with <code>CONCEPT == 'PRICE_PT'</code>, and write two files atomically.</p>
<p><strong>Files written:</strong></p>
<table>
<thead>
<tr>
<th>File</th>
<th>Format</th>
<th>Notes</th>
</tr>
</thead>
<tbody>
<tr>
<td><code>omie.data</code></td>
<td>Flat <code>[float, × 192]</code></td>
<td>Slots 0–95 are today, 96–191 are tomorrow. Tomorrow's half is zero-filled when D+1 is not yet published.</td>
</tr>
<tr>
<td><code>minmax_omie.data</code></td>
<td><code>{"min": float, "max": float}</code></td>
<td>Min and max over the past <code>minmax_window_days</code> of quarter-hour prices, excluding today and tomorrow.</td>
</tr>
</tbody>
</table>
<p><strong>Returns <code>False</code> if:</strong><br>
- The window fetch returned no data, or<br>
- <code>CONCEPT == 'PRICE_PT'</code> filtered everything out, or<br>
- Today's row isn't in the response.</p>
<p>In those cases no file is overwritten; the previous snapshot stays in place.<br>
Tomorrow not being published is never fatal — the tomorrow half of<br>
<code>omie.data</code> is zero-filled and the run still returns <code>True</code>.</p>
<p>If the past <code>minmax_window_days</code> window yields zero data (rare), <code>minmax_omie.data</code><br>
is written as <code>{"min": 0.0, "max": 0.0}</code> and a warning is logged.</p>
<hr>
<h2>Atomic I/O</h2>
<h3><code>_atomic_write_json(path: Path, payload, *, pretty: bool = False) -&gt; None</code></h3>
<p>Serialise <code>payload</code> as JSON to <code>path.tmp</code>, then <code>Path.replace()</code> into place.<br>
The rename is POSIX-atomic, so readers never observe a partial file.</p>
<table>
<thead>
<tr>
<th>Param</th>
<th>Meaning</th>
</tr>
</thead>
<tbody>
<tr>
<td><code>path</code></td>
<td>Destination path.</td>
</tr>
<tr>
<td><code>payload</code></td>
<td>Anything <code>json.dump</code> can serialise.</td>
</tr>
<tr>
<td><code>pretty</code></td>
<td><code>True</code> → indent=2 + ensure_ascii=False (used for <code>erse.data</code>). <code>False</code> → compact (used for OMIE files).</td>
</tr>
</tbody>
</table>
<hr>
<h2>Runtime &amp; CLI</h2>
<h3><code>_setup_logging(config: dict, verbose: bool) -&gt; None</code></h3>
<p>Configure the root logger to write to both <code>stdout</code> and<br>
<code>output_folder/log_file</code>. Clears any pre-existing handlers installed by<br>
imported libraries so the file handler actually attaches. <code>verbose=True</code> →<br>
<code>DEBUG</code>, else <code>INFO</code>.</p>
<h3><code>main(argv=None) -&gt; None</code></h3>
<p>CLI entry-point. Parses arguments, loads config, configures logging, runs<br>
the requested operations, and exits with <code>0</code> (success) or <code>1</code> (failure).</p>
<table>
<thead>
<tr>
<th>Flag</th>
<th>Behaviour</th>
</tr>
</thead>
<tbody>
<tr>
<td><em>(no flag)</em></td>
<td>Run <code>write_erse</code>, <code>write_suppliers</code>, and <code>write_omie</code>, then exit.</td>
</tr>
<tr>
<td><code>--erse-only</code></td>
<td>Run only <code>write_erse</code>.</td>
</tr>
<tr>
<td><code>--omie-only</code></td>
<td>Run only <code>write_omie</code>.</td>
</tr>
<tr>
<td><code>--suppliers-only</code></td>
<td>Run only <code>write_suppliers</code>.</td>
</tr>
<tr>
<td><code>--config PATH</code></td>
<td>Load from <code>PATH</code> instead of auto-discovering.</td>
</tr>
<tr>
<td><code>-v</code>, <code>--verbose</code></td>
<td>Set log level to <code>DEBUG</code>.</td>
</tr>
</tbody>
</table>
<p>The three <code>--*-only</code> flags are mutually exclusive — pick one, or omit<br>
them all to run everything.</p>
<p>There is no daemon mode. Recurring execution is the job of the systemd<br>
timers (<code>pricewiz-omie.timer</code>, <code>pricewiz-erse.timer</code>) shipped alongside the<br>
script.</p>
<hr>
<h2>Typical call graphs</h2>
<p><strong>ERSE-only run</strong> (<code>--erse-only</code>):</p>
<pre><code>main() → load_config() → _setup_logging()
      → write_erse(cfg) → resolve_output_dir()
                       → build_erse_dataset()
                       → validate_erse_dataset()
                       → _atomic_write_json(pretty=True)
</code></pre>
<p><strong>OMIE-only run</strong> (<code>--omie-only</code>):</p>
<pre><code>main() → load_config() → _setup_logging()
      → write_omie(cfg) → resolve_output_dir()
                       → _fetch_omie_window(today - N, tomorrow)
                       → filter  CONCEPT == 'PRICE_PT'
                       → _extract_day(today)    → _hourly_to_96_slots()
                       → _extract_day(tomorrow) → _hourly_to_96_slots()  (or zero-fill)
                       → _atomic_write_json(omie.data)              # 192 floats
                       → min/max over past N days (excluding today/tomorrow)
                       → _atomic_write_json(minmax_omie.data)
</code></pre>
<p><strong>Suppliers-only run</strong> (<code>--suppliers-only</code>):</p>
<pre><code>main() → load_config() → _setup_logging()
      → write_suppliers(cfg) → resolve_output_dir()
                             → build_suppliers_dataset()
                             → validate_suppliers_dataset()
                             → _atomic_write_json(pretty=True)
</code></pre>
<p><strong>Full run</strong> (no flags): all three writers in sequence (ERSE, suppliers,<br>
OMIE); exit code is the AND of the three success flags.</p>
<hr>
<h2>Contract summary for downstream blocks</h2>
<p>After a successful run, the Calculation block reads:</p>
<pre><code class="language-python">import json, pathlib
erse = json.loads((pathlib.Path.home() / &quot;.pricewiz/erse.data&quot;).read_text())
omie = json.loads((pathlib.Path.home() / &quot;.pricewiz/omie.data&quot;).read_text())
#                                                 length 192: today + tomorrow

# Today
tariff_segment = erse[tariff_type][season][day_type][temporal_index]  # V / NV / C / P
spot_price     = omie[temporal_index]                                  # EUR/MWh

# Tomorrow at the same quarter-hour
spot_price_tomorrow = omie[96 + temporal_index]
# Check if tomorrow is published:
tomorrow_published = any(v != 0.0 for v in omie[96:])
</code></pre>
<p>For chart axis scaling or threshold colouring, read the past-week bounds:</p>
<pre><code class="language-python">mm = json.loads((pathlib.Path.home() / &quot;.pricewiz/minmax_omie.data&quot;).read_text())
y_min, y_max = mm[&quot;min&quot;], mm[&quot;max&quot;]   # guard against y_max - y_min == 0.0
</code></pre>
<p>For supplier margin lookup (UI selection, price computation):</p>
<pre><code class="language-python">suppliers = json.loads((pathlib.Path.home() / &quot;.pricewiz/suppliers.data&quot;).read_text())
# {&quot;Luzboa&quot;: {&quot;id&quot;: 1, &quot;margin&quot;: 0.0065}, &quot;Coopérnico&quot;: {&quot;id&quot;: 2, ...}, ...}

margin = suppliers[chosen_name][&quot;margin&quot;]   # EUR/kWh, add to ERSE base tariff
</code></pre>
<div class="doc-footer">
  PriceWiz · datafetch-mod · <a href="https://github.com/FDanielPacheco/PriceWiz">repository</a>
</div>
</body>
</html>