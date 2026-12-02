# Studio HTTP API

The studio serves host routes at the root and forwards native routes through a prefix for each module.

## Studio

| Endpoint | Behaviour |
| --- | --- |
| `GET /api/health` | Studio health and module status. |
| `GET /api/modules` | List native modules and their states. |
| `PUT /api/modules/{key}` | Enable or stop a module with `enabled`. The library and Daedalus also accept `automatic`. |
| `POST /api/modules/stop-all` | Stop every module. |
| `GET /api/agent/tools` | List the studio's tools and input schemas. |
| `POST /api/agent/call` | Call a tool with `name` and `arguments`. Requires the studio's Bearer token. |
| `GET /api/studio/projects`, `POST /api/studio/projects` | List or create shared projects. |
| `GET /api/studio/objects/{key}` | List native objects from an enabled module. |
| `POST /api/studio/projects/{identity}/links` | Link a native object and revision. |
| `POST /api/studio/projects/{identity}/artifacts` | Retain a reference to an exported file. |
| `GET /api/studio/projects/{identity}/artifacts/{index}/file` | Download the retained file after checking its revision. |
| `POST /api/studio/projects/{identity}/index-artifact` | Index a retained artifact in the enabled library and link its model. |

## Native modules

The editor prefixes are `/library/`, `/gepetto/`, `/daedalus/`, `/plato/`, `/heron/` and `/gulliver/`. Use the same prefix before a module's native API paths. For example, the library has `GET /library/api/status`, `GET /library/api/roots`, `GET /library/api/models`, `GET /library/api/search`, `POST /library/api/model-comparison` and `GET /library/api/folder-listings/catalog`. Native API requests to a disabled module return HTTP 409. See [the studio guide](STUDIO.md) and [compatibility connections](NATIVE-CONNECTIONS.md).

## Faustus copilot

The studio and library both serve the relay. The library also provides domain context.

| Studio | Library | Behaviour |
| --- | --- | --- |
| `GET /api/copilot/info` | `GET /library/api/copilot/info` | App identity and panel and proxy information. |
| `GET /api/copilot/panel.js` | `GET /library/api/copilot/panel.js` | Shared panel component. |
| `GET /api/copilot/launcher.js` | `GET /library/api/copilot/launcher.js` | Shared launcher. |
| `POST /api/copilot/proxy` | `POST /library/api/copilot/proxy` | Relay for JSON, uploads and streamed responses. |
|  | `POST /library/api/copilot/context` | Resolve native IDs and the current editor snapshot. |

The MCP tool `copilot_context_get` exposes the same library context. See [the copilot contract](copilot.md).
