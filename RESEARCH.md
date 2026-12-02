# Research handoff

Reproducible satellite scene search placed second in the retrieval portfolio research, at 91/100. The research score ranked the proposal. It is separate from measured software performance.

Earth-observation analysts select imagery by acquisition time, footprint and cloud cover. They need a way to explain differences when another analyst repeats a search after catalog revisions. Existing STAC search, imagery tools and GeoParquet exports cover data discovery and storage. SceneLedger tests a narrower contract: a bounded local capture, exact footprint intersection, stable pagination across publications, and evidence for changes between result sets. [OGC STAC API](https://docs.ogc.org/cs/25-005/25-005.html) · [Element 84 Earth Search](https://github.com/Element84/earth-search) · [IBM STAC MCP](https://github.com/IBM/chuk-mcp-stac) · [GeoParquet tooling](https://github.com/stac-utils/stac-geoparquet)

Use [Sentinel-2 L2A metadata](https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a), beginning with two bounded captures in one inland region. Retain upstream page hashes locally. A captured set reflects what the client observed during a crawl. It cannot establish upstream deletion, a globally complete catalog, or transactional upstream consistency.

The original plan compares full-scan exact geometry, envelope-only lookup, and R-tree with exact refinement. Use independently specified geometry cases, including holes, and demonstrate an old cursor reading a stable result after newer data publishes. Limit the first release to valid non-antimeridian shapes and instant acquisition times. Label any injected changes as synthetic.
