"""Cold schema discovery for API and MCP; never imports an engine."""
import json
from pathlib import Path

from ..hoard_link.fam_proposals import COMMON_TOOLS
from .family_tools import TOOLS as FAMILY_TOOLS
from .projects import TOOLS as PROJECT_TOOLS
from .specs import SPECS


LINK_HEALTH = "vulcan_link_health"
CONTROLS = [
    {'name': LINK_HEALTH, 'description': 'Check the HTTP tool connection. Comprobar la conexión HTTP de herramientas.',
     'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
     'annotations': {'readOnlyHint': True, 'idempotentHint': True, 'openWorldHint': False}},
    {'name': 'vulcan_modules', 'description': 'Read module availability without starting engines.', 'inputSchema': {'type': 'object', 'properties': {}},
     'annotations': {'readOnlyHint': True}},
    {'name': 'vulcan_set_module', 'description': 'Explicitly activate or stop a native studio module. All modules initially OFF.',
     'inputSchema': {'type': 'object', 'properties': {'module': {'type': 'string', 'enum': [spec['id'] for spec in SPECS]}, 'enabled': {'type': 'boolean'}, 'automatic': {'type': 'boolean'}}, 'required': ['module', 'enabled']}},
]


def native_catalog():
    rows = json.loads((Path(__file__).parent / 'catalog.json').read_text(encoding='utf-8'))
    return rows + json.loads((Path(__file__).parents[1] / 'printing' / 'catalog.json').read_text(encoding='utf-8'))


def tool_catalog(catalog=None):
    return CONTROLS + PROJECT_TOOLS + FAMILY_TOOLS + proposal_tools() + [{key: value for key, value in tool.items() if key not in ('module', 'native_name', 'rest')}
                                      for tool in (native_catalog() if catalog is None else catalog)]


def proposal_tools():
    """The common ``proposal_*`` tools; the library module answers them."""
    kinds = 'hoard://vulcan/model/<id>'
    return [{'name': name, 'description': text.replace('{kinds}', kinds), 'inputSchema': schema, 'x-common': 'proposals',
             'annotations': {'readOnlyHint': read, 'destructiveHint': False, 'idempotentHint': read, 'openWorldHint': False}}
            for name, (text, read, schema) in COMMON_TOOLS.items()]
