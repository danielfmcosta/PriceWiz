/*
 @licstart  The following is the entire license notice for the JavaScript code in this file.

 The MIT License (MIT)

 Copyright (C) 1997-2020 by Dimitri van Heesch

 Permission is hereby granted, free of charge, to any person obtaining a copy of this software
 and associated documentation files (the "Software"), to deal in the Software without restriction,
 including without limitation the rights to use, copy, modify, merge, publish, distribute,
 sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is
 furnished to do so, subject to the following conditions:

 The above copyright notice and this permission notice shall be included in all copies or
 substantial portions of the Software.

 THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING
 BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
 NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
 DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

 @licend  The above is the entire license notice for the JavaScript code in this file
*/
var NAVTREE =
[
  [ "PriceWiz · datafetch-mod", "index.html", [
    [ "PriceWiz — Data Fetch Block", "index.html", "index" ],
    [ "PriceWiz data-fetch — consumer guide", "md_CONSUMER__GUIDE.html", [
      [ "Where the data lives", "md_CONSUMER__GUIDE.html#autotoc_md11", null ],
      [ "erse.data", "md_CONSUMER__GUIDE.html#autotoc_md12", null ],
      [ "omie.data", "md_CONSUMER__GUIDE.html#autotoc_md13", [
        [ "Checking if tomorrow is published", "md_CONSUMER__GUIDE.html#autotoc_md14", null ]
      ] ],
      [ "minmax_omie.data", "md_CONSUMER__GUIDE.html#autotoc_md15", null ],
      [ "comp.data", "md_CONSUMER__GUIDE.html#autotoc_md16", null ],
      [ "Slot index from a datetime", "md_CONSUMER__GUIDE.html#autotoc_md17", null ],
      [ "Refresh cadence", "md_CONSUMER__GUIDE.html#autotoc_md18", null ],
      [ "Building the 24h forecast window (task W6-1H)", "md_CONSUMER__GUIDE.html#autotoc_md19", null ]
    ] ],
    [ "<tt>pricewiz_fetch</tt> — API Reference", "md_API__REFERENCE.html", [
      [ "Module constants", "md_API__REFERENCE.html#autotoc_md22", null ],
      [ "Configuration", "md_API__REFERENCE.html#autotoc_md24", [
        [ "<tt>load_config(path: Path | None = None) -> dict</tt>", "md_API__REFERENCE.html#autotoc_md25", null ],
        [ "<tt>_merged(base: dict, override: dict) -> dict</tt>", "md_API__REFERENCE.html#autotoc_md26", null ],
        [ "<tt>resolve_output_dir(config: dict) -> Path</tt>", "md_API__REFERENCE.html#autotoc_md27", null ]
      ] ],
      [ "Slot arithmetic helpers", "md_API__REFERENCE.html#autotoc_md29", [
        [ "<tt>_slot(hour: int, minute: int = 0) -> int</tt>", "md_API__REFERENCE.html#autotoc_md30", null ],
        [ "<tt>_paint(intervals, default) -> list[str]</tt>", "md_API__REFERENCE.html#autotoc_md31", null ]
      ] ],
      [ "ERSE schedule builders", "md_API__REFERENCE.html#autotoc_md33", null ],
      [ "ERSE top level", "md_API__REFERENCE.html#autotoc_md35", [
        [ "<tt>build_erse_dataset() -> dict</tt>", "md_API__REFERENCE.html#autotoc_md36", null ],
        [ "<tt>validate_erse_dataset(data: dict) -> None</tt>", "md_API__REFERENCE.html#autotoc_md37", null ],
        [ "<tt>write_erse(config: dict) -> bool</tt>", "md_API__REFERENCE.html#autotoc_md38", null ]
      ] ],
      [ "Company tariffs", "md_API__REFERENCE.html#autotoc_md40", [
        [ "<tt>COMPANY_BASE_RATES</tt> *(module-level constant)*", "md_API__REFERENCE.html#autotoc_md41", null ],
        [ "<tt>CYCLE_RATIOS</tt> *(module-level constant)*", "md_API__REFERENCE.html#autotoc_md42", null ],
        [ "<tt>CYCLE_KEYS</tt> *(module-level constant)*", "md_API__REFERENCE.html#autotoc_md43", null ],
        [ "<tt>build_company_dataset() -> dict</tt>", "md_API__REFERENCE.html#autotoc_md44", null ],
        [ "<tt>validate_company_dataset(data: dict) -> None</tt>", "md_API__REFERENCE.html#autotoc_md45", null ],
        [ "<tt>write_company(config: dict) -> bool</tt>", "md_API__REFERENCE.html#autotoc_md46", null ]
      ] ],
      [ "OMIE", "md_API__REFERENCE.html#autotoc_md48", [
        [ "<tt>_hourly_to_96_slots(hourly_prices) -> list[float] | None</tt>", "md_API__REFERENCE.html#autotoc_md49", null ],
        [ "<tt>_fetch_omie_window(date_ini, date_end) -> pandas.DataFrame | None</tt>", "md_API__REFERENCE.html#autotoc_md50", null ],
        [ "<tt>_extract_day(df_pt, target_date) -> list[float] | None</tt>", "md_API__REFERENCE.html#autotoc_md51", null ],
        [ "<tt>write_omie(config: dict) -> bool</tt>", "md_API__REFERENCE.html#autotoc_md52", null ]
      ] ],
      [ "Atomic I/O", "md_API__REFERENCE.html#autotoc_md54", [
        [ "<tt>_atomic_write_json(path: Path, payload, *, pretty: bool = False) -> None</tt>", "md_API__REFERENCE.html#autotoc_md55", null ]
      ] ],
      [ "Runtime & CLI", "md_API__REFERENCE.html#autotoc_md57", [
        [ "<tt>_setup_logging(config: dict, verbose: bool) -> None</tt>", "md_API__REFERENCE.html#autotoc_md58", null ],
        [ "<tt>main(argv=None) -> None</tt>", "md_API__REFERENCE.html#autotoc_md59", null ]
      ] ],
      [ "Typical call graphs", "md_API__REFERENCE.html#autotoc_md61", null ],
      [ "Contract summary for downstream blocks", "md_API__REFERENCE.html#autotoc_md63", null ]
    ] ],
    [ "Packages", "namespaces.html", [
      [ "Package List", "namespaces.html", "namespaces_dup" ],
      [ "Package Members", "namespacemembers.html", [
        [ "All", "namespacemembers.html", null ],
        [ "Functions", "namespacemembers_func.html", null ],
        [ "Variables", "namespacemembers_vars.html", null ]
      ] ]
    ] ],
    [ "Files", "files.html", [
      [ "File List", "files.html", "files_dup" ]
    ] ]
  ] ]
];

var NAVTREEINDEX =
[
"files.html"
];

var SYNCONMSG = 'click to disable panel synchronisation';
var SYNCOFFMSG = 'click to enable panel synchronisation';