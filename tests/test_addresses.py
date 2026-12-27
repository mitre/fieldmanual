"""Every address of Caldera in the manual and in the files of this plugin is one of today, and something answers there. Only the part about the
older API names addresses that are gone, and it has the new one for each. So does a table for somebody who has a plugin (UPDATE), in its last cell.

The tests find the files, the addresses in them and the routes by themselves. They do not see an address that is put together from parts."""
import json
import re
import shutil

import pytest
from aiohttp.test_utils import make_mocked_request

from plugins.fieldmanual import hook
from plugins.fieldmanual.tests.core import CALDERA, PLUGIN, Core, plugins_to_start

FEWEST_ADDRESSES = 40  # so many are there. A few less: the search below does not see them any more
LEFT_OUT = ('tests/', 'sphinx-docs/_build/', 'sphinx-docs/_generated/', 'sphinx-docs/plugins/')  # the tests, and what the build makes
API, METHODS = '/api/v2', ('GET', 'POST', 'PUT', 'PATCH', 'DELETE')
OF_PEOPLE = re.compile(r'%s/plugins/(abilities/|<name>$)|/plugin/<name>(/gui)?$' % API)  # the plugin that the reader writes, see test_example_plugin.py
OUTSIDE = {hook.address: 'opens the manual, which is the same for everybody'}  # the only one of its kind that is left
PLACES = {API, '/docs'}  # where other addresses are
OLD = re.compile(r'/(plugin|file/download_exfil|api(?!/(v2|docs)(/|$)))(/|$)')
KNOWN = r'(?:api|plugins?|file|beacon|weather|docs|enter|login|logout)'  # the first part of the addresses that Caldera has or had
REST = r"""(?:(?<=/)<[\w-]+>|\{[^{}\s]*\}|[^\s'"`?#,;)<>|\\*])*"""
FIRST = re.compile(r"""([^\s'"`(]*?)(/%s(?![\w.-])%s)""" % (KNOWN, REST))
SERVER = re.compile(r"""(^|[(=\[]|[})>]|%s|\$\w+|(//|^)(localhost|[\d.]+|[^/]*:\d+))$""")  # what is in front of an address: nothing, or the name of the server
AT_SERVER = re.compile(r"""(?:localhost|127\.0\.0\.1|0\.0\.0\.0|server_ip|//[\w.-]+):\d+(/%s)""" % REST)
NO_SLASH = re.compile(r"""(?<=['"`])(?:api|plugin|file)/%s""" % REST)  # a text can lack the first slash
CALL = re.compile(r"""\$api\s*\.(\w+)\(\s*['"`]|\b(GET|POST|PUT|PATCH|DELETE)`? `?(?=/)|curl .*?(?:-X|--request) (\w+) .*?(?=/%s/)""" % KNOWN)
FILLED_IN = re.compile(r'[$#]?\{[^{}]*\}|%s|\$\w+|<[\w-]+>')
SERVED, IS_OLD, LOST = 'something answers', 'an old address', 'nothing answers'
PAGE, HEADING = 'sphinx-docs/The-REST-API.md', '\n## From the older API to this one\n'
UPDATE = 'sphinx-docs/Update-Your-Own-Plugin.md'  # what its tables say about older addresses: test_update_your_own_plugin.py
SAME, IS_A_PAGE = 'The same address', 'A page of the web interface'  # what a row of the table has in place of a new address
RELEASE = json.loads((CALDERA / 'tests' / 'api' / 'v2' / 'old_api_routes.json').read_text(encoding='utf-8'))  # what the older API had


@pytest.fixture
async def core(aiohttp_client, monkeypatch, tmp_path):
    yield await Core().start(aiohttp_client, monkeypatch, tmp_path, plugins_to_start())
    shutil.rmtree(tmp_path / 'plugins')  # the copies are large


def read_files():
    """{path: text}, without the part about the older API, and of the tables for somebody who has a plugin only the last cell."""
    files = {}
    for path in sorted(PLUGIN.rglob('*')):
        name = path.relative_to(PLUGIN).as_posix()
        if path.is_file() and not name.startswith(LEFT_OUT) and not any(part.startswith('.') or part == '__pycache__' for part in name.split('/')):
            try:
                files[name] = path.read_text(encoding='utf-8')
            except UnicodeDecodeError:
                continue  # a picture or a film
    files[PAGE], heading, _ = files[PAGE].partition(HEADING)
    assert heading
    files[UPDATE], tables = re.subn(r'^\|.*\|(.*)\|$', r'\1', files[UPDATE], flags=re.M)
    assert tables
    return files


def find_addresses(files):
    """{(file, method, address)}. The method is None where the text does not tell it."""
    found = set()
    for file, text in files.items():
        methods = {call.end(): (call[1] or call[2] or call[3]).upper() for call in CALL.finditer(text)}
        places = {address.start(2): address[2] for address in FIRST.finditer(text) if SERVER.search(address[1])}
        places.update({address.start(1): address[1] for address in AT_SERVER.finditer(text)})
        places.update({address.start(): '/' + address[0] for address in NO_SLASH.finditer(text)})
        found |= {(file, methods.get(place), re.sub(r'(?<=.)[/.:]+$', '', address)) for place, address in places.items()}
    return found


async def judge(core, method, address):
    if address.replace('{name}', PLUGIN.name) in OUTSIDE or address in PLACES or OF_PEOPLE.match(address):
        return SERVED
    if OLD.match(address):
        return IS_OLD
    address = FILLED_IN.sub('x', address)
    if await _has_a_route(core, method, address) or address in _routes_in_the_text():
        return SERVED
    return SERVED if re.match(r'/docs/[\w-]+\.html$', address) and _is_a_page(address) else LOST


async def _has_a_route(core, method, address):
    matches = [await core.app.router.resolve(make_mocked_request(way, address)) for way in ([method] if method else METHODS)]
    return any(match.http_exception is None and match.route.resource.canonical != '/{tail}' for match in matches)  # that one answers whatever is asked


def _is_a_page(address):
    return any((PLUGIN / 'sphinx-docs').glob(address.removeprefix('/docs/').removesuffix('.html') + '.*'))


def _routes_in_the_text():
    """The addresses of the plugins that `core` does not start."""
    hooks = [hook for hook in CALDERA.glob('plugins/*/hook.py') if hook.parent.name not in plugins_to_start()]
    return {address for file in hooks for address in re.findall(r"add_route\('[\w*]+', '(%s/plugins/%s/[\w/-]+)'" % (API, file.parent.name), file.read_text(encoding='utf-8'))}


async def test_every_address_is_one_of_today_and_answers(core):
    found = {address: await judge(core, *address[1:]) for address in find_addresses(read_files())}
    assert len(found) >= FEWEST_ADDRESSES
    assert {address: answer for address, answer in found.items() if answer != SERVED} == {}


KINDS = [
    ("curl -H \"KEY:$API_KEY\" -X DELETE 'http://localhost:8888/api/v2/agents/$agent_paw'", {('DELETE', '/api/v2/agents/$agent_paw'): SERVED}),
    ("curl -X DELETE 'http://localhost:8888/api/v2/agents'", {('DELETE', '/api/v2/agents'): LOST}),
    ('curl -X POST localhost:8888/plugin/access/abilities', {('POST', '/plugin/access/abilities'): IS_OLD}),
    ('curl https://server:8443/api/rest', {(None, '/api/rest'): IS_OLD}),
    ('curl "$SERVER/api/rest"', {(None, '/api/rest'): IS_OLD}),
    ('curl -X POST "${SERVER}/api/v2/agent"', {('POST', '/api/v2/agent'): LOST}),
    ('curl http://server_ip:8888/files/upload', {(None, '/files/upload'): LOST}),
    ('Ask `/api/agents`, or `api/rest`.', {(None, '/api/agents'): IS_OLD, (None, '/api/rest'): IS_OLD}),
    ('Open /plugin/compass/gui.', {(None, '/plugin/compass/gui'): IS_OLD}),
    ('Open 127.0.0.1:8888/get/abilities. It answers.', {(None, '/get/abilities'): LOST}),
    ('[files](/file/download_exfil?file=x)', {(None, '/file/download_exfil'): IS_OLD}),
    ("address = '/plugin/x/gui'", {(None, '/plugin/x/gui'): IS_OLD}),
    ('$api.get("/api/v2/plugins/compass/layers")', {('GET', '/api/v2/plugins/compass/layers'): LOST}),
    ('$api.post(`/api/v2/plugins/compass/layer`)', {('POST', '/api/v2/plugins/compass/layer'): SERVED}),
    ('`GET /api/v2/operations/{id}/step`', {('GET', '/api/v2/operations/{id}/step'): LOST}),
    ('`GET /api/v2/operations/{id}/links/{link_id}/result`', {('GET', '/api/v2/operations/{id}/links/{link_id}/result'): SERVED}),
    ('the page /docs/Unknown.html, not /docs/The-REST-API.html', {(None, '/docs/Unknown.html'): LOST, (None, '/docs/The-REST-API.html'): SERVED}),
    ('app/api/rest_api.py, data/api/x, https://example.org/plugin/x, /etc/file/x, plugins/api/x, a /api/v2 b', {(None, '/api/v2'): SERVED}),
]


async def test_the_search_sees_each_kind_of_address(core):
    seen = {text: {address[1:]: await judge(core, *address[1:]) for address in find_addresses({'page.md': text})} for text, _ in KINDS}
    assert seen == dict(KINDS)


def _table():
    """[(what the older API had, what does it now, what is different)], the texts of the cells."""
    section = (PLUGIN / PAGE).read_text(encoding='utf-8').partition(HEADING)[2]
    return [tuple(cell.strip() for cell in line.split('|')[1:4]) for line in section.splitlines() if re.match(r'\| (?!Older request )', line)]


def _names(cell):
    return re.findall(r'`([^`]+)`', cell)


def _requests(cell):
    """[(method, address)], without a method where the cell has none."""
    return re.findall(r'(?:\b([A-Z]+) )?`(/[^`]+)`', cell)


async def test_every_new_request_of_the_table_is_there(core):
    asked = [(method, address) for _, *cells in _table() for cell in cells for method, address in _requests(cell) if method]
    assert len(asked) >= 45
    named = {'<name>': RELEASE['kinds'][0]}
    asked = [(method, API + ''.join(named.get(part, part) for part in re.split(r'(<\w+>)', address))) for method, address in asked]
    assert [request for request in asked if await judge(core, *request) != SERVED] == []


async def test_a_row_names_the_list_that_stands_inside_an_object(core):
    """A script that got the list itself has to know where it is now. Other changes of an answer are not seen: no file here tells what the older API answered."""
    asked, silent = 0, {}
    for old, new, different in _table():
        for method, address in _requests(new):
            if method != 'GET' or FILLED_IN.search(address) or API + address in _routes_in_the_text():
                continue
            status, answer = await core.ask(method, API + address)
            assert status == 200, address
            asked += 1
            if isinstance(answer, dict) and [type(value) for value in answer.values()] == [list] and not set(answer) <= set(_names(different)):
                silent[old] = answer.keys()
    assert asked >= 5
    assert silent == {}


def test_the_table_has_every_request_of_the_older_api():
    """A row names the method and the index of a request, or its address. What is a list has a row with all lists."""
    rows = [old for old, *_ in _table()]
    has = {'%s %s' % (row.split(' ')[0], name) for row in rows for name in _names(row)}
    lists, = (row for row in rows if '`/api/<name>`' in row)
    text = (PLUGIN / PAGE).read_text(encoding='utf-8')
    assert len(RELEASE['actions']) >= 24 and len(RELEASE['kinds']) >= 11 and len(RELEASE['kinds_of_plugins']) >= 4
    assert [action for action in RELEASE['actions'] if action not in has] == []
    assert [kind for kind in RELEASE['kinds'] if kind not in _names(lists) and 'Nothing replaces `%s`' % kind not in text] == []
    assert [kind for kinds in RELEASE['kinds_of_plugins'].values() for kind in kinds if not any('list' in row and kind in _names(row) for row in rows)] == []
    gone = [route.partition(' ')[2] for route in RELEASE['core']]
    gone = [address for address in gone if OLD.match(address) and address not in ('/api/rest', '/api/{index}')]
    assert gone
    assert [address for address in gone if not any('`%s`' % address in row for row in rows)] == []


def _fits(old, address):
    """Whether an address of the first column means this one. What `<rest>` stands for can be missing: a folder with files has none in the list."""
    return re.fullmatch(re.sub('<name>', '[^/]+', re.sub('/<rest>$', '(/.+)?', old)), address)


async def _stays(core, plugin, method, address):
    """Whether the plugin still has an older address. The program tells it for a plugin that `core` does not start."""
    if plugin in plugins_to_start():
        return await _has_a_route(core, method, FILLED_IN.sub('x', address))
    folder = CALDERA / 'plugins' / plugin
    return any(address in file.read_text(encoding='utf-8').replace('{name}', plugin) for file in (folder / 'hook.py', *folder.glob('app/**/*.py')))


async def test_the_table_is_true_for_every_older_address_of_a_plugin(core):
    """The first row that fits an address counts. It has the new address, or it says that the address stays or that a page took its place."""
    rows = [(*request, new) for old, new, _ in _table() for request in _requests(old) if request[1].startswith('/plugin/')]
    assert rows[-1] == ('', '/plugin/<name>/<rest>', '`/plugins/<name>/<rest>`')
    wrong, asked = {}, 0
    for plugin, routes in RELEASE['plugins'].items():
        for method, address in (route.split(' ') for route in routes):
            if not address.startswith('/plugin/'):
                continue
            asked += 1
            _, name, rest = address.strip('/').split('/', 2)
            way = method.replace('*', '') or None
            says = next(new for only, old, new in rows if only in ('', way) and _fits(old, address))
            requests = [(only or way, API + new.replace('<name>', name).replace('<rest>', rest)) for only, new in _requests(says)]
            if await _stays(core, plugin, way, address):
                right = says == SAME
            elif says == IS_A_PAGE:
                right = rest == 'gui' and any((CALDERA / 'plugins' / plugin / 'gui' / 'views').glob('*.vue'))
            else:
                right = requests and all([await judge(core, *request) == SERVED for request in requests])
            if not right:
                wrong[method, address] = says
    assert asked >= 45
    assert wrong == {}
