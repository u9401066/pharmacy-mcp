# Pharmacy MCP

Trace a drug interaction to its sources, inspect study conditions and keep
conflicting findings visible. The CLI, Python harness and MCP server use the
same query rules. Requires Python 3.11 or later.

Use `uv sync --locked` in the Git checkout. Offline installs require the
matching local pharmacy-mcp-evidence wheel. Keep the two audited wheels
together. Do not resolve the unpublished data package from a public index.

After installation, try a local lookup without patient data or API keys.

```sh
pharmacy-query simvastatin --source ddi-evidence --context-json '{"partner":"boceprevir"}' --format json_compact
```

This example returns `partial`. A historical EU contraindication does not
provide a measured exposure change for this specific pair. Read
`open_questions` for the missing endpoint and next step.

Check `status`, `sources`, `warnings` and `errors` alongside `data`. Missing
evidence leaves the question open. Comparisons do not establish clinical
interchangeability. Version 1.0 freezes the three-tool agent contract. Evidence is for research and requires clinical review. Legacy renal dosing tables and third-party images are excluded. Automated permit-only clients must enforce the documented permit_handoff check.

With the optional images dependency and a separately verified local photo index,
use `pharmacy-query appearance --intent appearance --photo-stdin` to process a
local image on stdin. A candidate cannot establish identity. Stop to verify
the original package even for a single result.

Run `pharmacy-mcp` for MCP over stdio. Taiwan permit queries need a separately
built TFDA index. Insurance lookup needs the NHI index. The distribution
contains curated evidence and source references, without hospital records.

[Setup and agent plugin](https://github.com/u9401066/pharmacy-mcp#readme) ·
[繁體中文](https://github.com/u9401066/pharmacy-mcp/blob/main/README.zh-TW.md) ·
[Data and limitations](https://github.com/u9401066/pharmacy-mcp/blob/main/docs/curation.md)

The code license applies to software. The required research evidence package
includes ATC references © WHO Collaborating Centre for Drug Statistics
Methodology, Oslo, Norway. [ATC terms](https://atcddd.fhi.no/copyright_disclaimer/)
restrict copying, modification and commercial distribution. Review source terms
before use. Do not commercially redistribute the combined research bundle.
