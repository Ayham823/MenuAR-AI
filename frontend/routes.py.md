# Workspace HTTP entry points

Serves semantic pages and typed workspace reads. Browser scopes come from authenticated grants, and server policies apply before page and API reads.

The Research Studio thumbnail endpoint is scoped to the current authored integration session. Its successful responses use `Cache-Control: no-store`.

See the [workspace runbook](README.md) for verification commands.
The optional local generation route validates Research origin and context
before accepting a bounded photo set. Run images are digest-checked before
return. Saved run models use the same Research read guard as existing packages.

The bread photo route requires the same workspace access and matching saved package as the viewer. It serves bounded local JPEGs with private no-store caching.

Playground routes use the research access boundary and verified trial packages.

Moved Control pages redirect after the access check. `/ai/search-index` and `/control/search-index` return committed catalog entries only. `/ai/models/<id>/points?limit=` thins the points for previews.
