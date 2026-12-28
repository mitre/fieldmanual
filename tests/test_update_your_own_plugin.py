"""What the page "Update your own plugin for 5.4.0" says is true for core. The tests read the tables of the page, so each new row is tried too.

What a function, a file or an answer was in 5.3.0 is not here: the tests see that it is gone, and that what stands in its place works."""
import ast
import importlib
import inspect
import json
import re
from collections import namedtuple
from enum import Enum
from importlib import metadata

import marshmallow as ma
import pytest
from aiohttp import web
from marshmallow import fields

from app.contacts.contact_websocket import Handler
from app.contacts.tunnels.tunnel_ssh import SSHServerTunnel
from app.objects.c_ability import Ability
from app.objects.c_agent import Agent
from app.objects.c_objective import Objective
from app.objects.c_operation import Operation
from app.objects.c_planner import Planner
from app.objects.c_plugin import Plugin
from app.objects.c_schedule import Schedule
from app.objects.secondclass.c_link import Link
from app.service.auth_svc import check_authorization
from app.utility import older_interface
from plugins.fieldmanual.tests.core import CALDERA, PLUGIN, Core

FOLDER = PLUGIN / 'sphinx-docs'
PAGE = (FOLDER / 'Update-Your-Own-Plugin.md').read_text(encoding='utf-8')
API_PAGE = (FOLDER / 'The-REST-API.md').read_text(encoding='utf-8')
RELEASE = json.loads((CALDERA / 'tests' / 'api' / 'v2' / 'old_api_routes.json').read_text(encoding='utf-8'))
MAGMA = CALDERA / 'plugins' / 'magma'
MINE = 'mine'  # the plugin of somebody else
OLD_PLUGIN = '''
from aiohttp import web

name, description, address, asked = 'Mine', 'x', '/plugin/mine/gui', []


async def answer(request):
    return web.json_response('mine')


async def socket(request):
    connection = web.WebSocketResponse()
    await connection.prepare(request)
    await connection.send_str('hello')
    await connection.close()
    return connection


@web.middleware
async def see(request, handler):
    asked.append(request.path)
    return await handler(request)


async def enable(services):
    app = services.get('app_svc').application
    app.middlewares.append(see)
    for place in ('/plugin/mine/gui', '/plugin/mine/data', '/api/mine', '/api/v2/mine', '/api/v2/plugins/mine/data'):
        app.router.add_route('GET', place, answer)
    app.router.add_route('GET', '/api/v2/plugins/mine/socket', socket)
'''
FAULTY = '''
%s
name, description, address = 'Old', 'x', None


class Old:
    tag = 'old'


async def enable(services):
    %s
'''


def section(heading, page=PAGE):
    """The text below a heading, up to the next one of the same level"""
    return re.split(r'^## ', page.split('\n## %s\n' % heading, 1)[1], maxsplit=1, flags=re.M)[0]


def table(first, page=PAGE):
    """The rows below a head that begins with this cell, as lists of their cells"""
    rows, = re.findall(r'^\| %s \|.*\n\|[-| ]+\|\n((?:\|.*\n)+)' % re.escape(first), page, re.M)
    return [[cell.strip() for cell in line.strip('|').split(' | ')] for line in rows.splitlines()]


def code(cell):
    return re.findall(r'`([^`]+)`', cell)


@pytest.fixture
async def core(aiohttp_client, monkeypatch, tmp_path):
    folder = tmp_path / 'plugins' / MINE
    folder.mkdir(parents=True)
    (folder / 'hook.py').write_text(OLD_PLUGIN, encoding='utf-8')
    monkeypatch.syspath_prepend(tmp_path)
    return await Core().start(aiohttp_client, monkeypatch, tmp_path, [MINE])


def test_each_link_of_the_page_has_a_target():
    links = re.findall(r'\]\(([\w-]+\.md)?(?:#([\w-]+))?\)', PAGE)
    assert len(links) >= 15
    for page, heading in links:
        text = (FOLDER / page).read_text(encoding='utf-8') if page else PAGE
        headings = {re.sub(r'[^\w -]', '', line.lower()).replace(' ', '-') for line in re.findall(r'^#+ (.+)$', text, re.M)}
        assert not heading or heading in headings, (page, heading)


# the older API

def _older_requests():
    """The first cells of the table: what still reads, `restRequest`, what is gone, the functions"""
    return [code(row[0]) for row in table('Request or function')]


def _what_still_reads():
    return {*_older_requests()[0]} - {'/api/rest', 'index'}


def test_both_pages_name_the_same_requests_that_still_read():
    line, = re.findall(r'^One part still reads.*?\n\n', API_PAGE, re.S | re.M)
    assert _what_still_reads() == set(code(line)) - {'/api/rest', 'index'}


async def test_the_older_api_reads_what_the_page_names_and_answers_410_to_the_rest(core):
    """Every request that 5.3.0 had, and each kind of object with every method"""
    kinds = {*RELEASE['kinds'], *older_interface.READS}
    requests = {*(tuple(action.split(' ')) for action in RELEASE['actions']), *((method, kind) for method in ('GET', 'POST', 'PUT', 'DELETE') for kind in kinds)}
    assert len(requests) >= 50
    answers = {request: (await core.ask(request[0], '/api/rest', json=dict(index=request[1], link_id='x')))[0] for request in requests}
    assert {request for request, status in answers.items() if status != 410} == {('POST', kind) for kind in _what_still_reads()}
    for kind in _what_still_reads() - {'result'}:
        assert answers['POST', kind] == 200, kind


async def test_the_older_addresses_beside_it_answer_410(core):
    assert [(await core.ask('GET', '/api/%s' % kind))[0] for kind in RELEASE['kinds']] == [410] * len(RELEASE['kinds'])
    assert (await core.ask('GET', '/file/download_exfil?file=x'))[0] == 410
    assert (await core.ask('POST', '/file/upload', headers={'Directory': 'payloads'}, data=b'x'))[0] == 410
    assert _older_requests()[2] == ['/api/rest', '/api/<name>', '/file/download_exfil', '/file/upload', 'Directory']


async def test_the_script_of_an_older_page_still_asks_it(core):
    status, script = await core.ask('GET', '/gui/js/shared.js')
    assert status == 200
    assert _older_requests()[1] == ['restRequest(...)'] and re.search(r"function restRequest\(requestType, data, .*?endpoint = '/api/rest'\)", script, re.S)
    assert re.search(r'^async function apiV2\(requestType, endpoint|^function apiV2\(requestType, endpoint', script, re.M)


def test_each_function_of_the_older_api_is_there_and_so_is_what_takes_its_place(core):
    """`core` is the running server. Each row of the table names a function that is still awaited, and what stands beside it is in core too."""
    owners = {**core.services, 'self': core.services['data_svc'], 'Link': Link, 'agent': Agent, 'operation': Operation, 'planner': Planner, 'ability': Ability}
    rows = table('Function of `rest_svc`')
    assert len(rows) == len({old for old, _ in rows}) >= 19
    assert {name for old, _ in rows for name in code(old)} == older_interface.FUNCTIONS.keys()
    asked = 0
    for old, new in rows:
        function = inspect.unwrap(getattr(core.services['rest_svc'], *code(old)))  # core wraps it to name who calls it
        assert inspect.iscoroutinefunction(function), old
        for owner, name in re.findall(r'\b(\w+)\.(\w+)', ' '.join(code(new))):
            asked += 1
            assert hasattr(owners[owner], name) or re.search(r'\bself\.%s\b' % name, inspect.getsource(owners[owner].__init__)), new  # a value is there once the object is made
        for name, values in re.findall(r'\b([A-Z]\w+)\((.*?)\)', ' '.join(code(new))):
            assert set(re.findall(r'(\w+)=', values)) <= inspect.signature(dict(Schedule=Schedule, Objective=Objective)[name]).parameters.keys(), new
        assert '`%s`' % code(old)[0] not in new
    assert asked >= 25


def test_the_function_of_an_agent_is_there():
    assert callable(Agent.gui_modification)


# packages

def _brought_by_core():
    """The names of the packages in core's requirements.txt, and of all that they need here"""
    asked = [re.split(r'[^\w.-]', line)[0] for line in (CALDERA / 'requirements.txt').read_text(encoding='utf-8').splitlines() if re.match(r'\w', line)]
    found = set()
    while asked:
        name = _plain(asked.pop())
        if name in found:
            continue
        found.add(name)
        try:
            asked += [re.split(r'[^\w.-]', need)[0] for need in metadata.requires(name) or () if 'extra ==' not in need]
        except metadata.PackageNotFoundError:
            continue  # only for another system
    return found


def _plain(name):
    return re.sub('[-_.]+', '-', name).lower()


def test_core_brings_none_of_the_packages():
    rows, brought = table('Your plugin imports'), _brought_by_core()
    assert len(rows) >= 23 and len(brought) >= 25
    here = metadata.packages_distributions()
    for imported, line in rows:
        (module,), (package,) = code(imported), code(line)
        assert _plain(package) not in brought, package
        assert module not in here or _plain(package) in map(_plain, here[module]), module  # the right name, if somebody has it
    for module in ('marshmallow_enum', 'pkg_resources'):
        assert '`%s`' % module in section('Python packages') and _plain(module) not in brought


# marshmallow

Part = type('Part', (ma.Schema,), dict(a=fields.String(), b=fields.String()))
GONE_WITHOUT_A_WORD = 'passed over without a word'


def _try(text):
    """Use a schema that has this field, or this function with its decorator"""
    field, decorator, function = (text, '', '') if text.startswith('fields.') else ('fields.String()', *text.split('\n'))
    names = dict(vars(ma), Part=Part, MySchema=Part)
    lines = ['class Tried(Schema):', '    a = ' + field] + (['    ' + decorator, '    ' + function, '        return data if "data" in locals() else None'] if function else [])
    exec('\n'.join(lines), names)
    schema = names['Tried']()
    schema.load({'a': 'x'} if function else {})
    getattr(schema.fields['a'], 'schema', None)  # what a Nested is made of is only looked up now


def _rows_about_marshmallow():
    """[(before, [now])] for the rows that show a field, or a function of a schema, and the first cells of the others"""
    shown, others = [], []
    for before, now in table('Before', section('marshmallow 4')):
        *decorators, old = code(before)
        if old.startswith('def '):
            shown += [('%s\n%s' % (decorator, old), ['%s\n%s' % (decorator, new) for new in code(now)]) for decorator in decorators]
        elif code(before)[0].startswith('fields.'):
            shown.append((code(before)[0], code(now)))
        else:
            others.append(before)
    return shown, others


def test_marshmallow_refuses_each_older_form_and_takes_the_new_one():
    pairs, _ = _rows_about_marshmallow()
    assert len(pairs) >= 11
    for before, now in pairs:
        with pytest.raises((TypeError, ma.exceptions.RegistryError)):
            _try(before)
        assert now
        for new in now:
            _try(new)


def test_the_other_rows_about_marshmallow():
    """Those that a snippet cannot show"""
    from marshmallow import utils
    from marshmallow.experimental.context import Context
    _, others = _rows_about_marshmallow()
    assert len(others) == 8  # each is tried below

    colours = Enum('Colour', 'red blue')
    assert fields.Enum(colours).deserialize('red') is colours.red
    with pytest.raises(TypeError):
        ma.pre_load(pass_many=True)
    ma.pre_load(pass_collection=True)
    field = fields.String()
    assert not hasattr(field, 'fail') and isinstance(field.make_error('invalid'), ma.ValidationError)
    with pytest.raises(TypeError):
        Part(context={})
    with pytest.raises(TypeError):
        type('S', (ma.Schema,), dict(a=fields.Function(lambda obj, context: 1)))().dump({})
    with Context({'x': 1}):
        assert Context.get() == {'x': 1}
    assert 'b' not in type('S', (ma.Schema,), dict(Meta=type('Meta', (), dict(additional=('b',)))))().fields
    own = namedtuple('Own', 'dumps loads')(lambda *_, **__: 'own', None)
    dumps = {name: type('S', (ma.Schema,), dict(Meta=type('Meta', (), {name: own})))().dumps({}) for name in ('json_module', 'render_module')}
    assert dumps == dict(json_module='{}', render_module='own')
    assert not [name for before in others if '`marshmallow.utils`' in before for name in code(before) if hasattr(utils, name)] and not hasattr(ma, 'pprint')
    assert {ma.EXCLUDE, ma.INCLUDE, ma.RAISE}
    assert len([before for before in others if GONE_WITHOUT_A_WORD in before]) == 2 and 'apart from the two that the table names' in section('marshmallow 4')


def _blocks(heading):
    return re.findall(r'^```python\n(.*?)^```', section(heading), re.S | re.M)


def test_a_check_has_to_raise_an_error():
    block, = _blocks('marshmallow 4')
    names = {}
    exec(block, names)
    Settings = names['SettingsSchema']
    assert Settings().load({'port': 80}) == {'port': 80}
    for wrong in (0, 65536):
        with pytest.raises(ma.ValidationError):
            Settings().load({'port': wrong})
    before = eval(re.search('# before: validate=(.*)', block)[1])
    assert before(0) is False and before(80) is True
    assert ma.Schema.from_dict({'port': fields.Integer(validate=before)})().load({'port': 0}) == {'port': 0}


# web sockets

class Connection:
    def __init__(self, path, headers):
        self.request = namedtuple('Request', 'path headers')(path, headers)
        self.sent = []

    async def send(self, text):
        self.sent.append(text)

    async def close(self, *_):
        self.sent.append(None)


async def test_the_log_has_the_words_of_the_page(core, caplog, tmp_path):
    """One plugin for each row of the table, with the fault that the row is about"""
    faults = [('import no_such_package', ''),
              ('from marshmallow import fields\na = fields.String(missing="x")', ''),
              ('', 'next(contact for contact in services.get("contact_svc").contacts if contact.name == "websocket").handler.handles.append(Old())'),
              ('', 'services.get("app_svc").loop'),
              ('', 'await services.get("rest_svc").list_payloads()')]
    rows = table('The log says')
    assert len(rows) == len(faults)
    for number, ((before, inside), (says, _)) in enumerate(zip(faults, rows)):
        caplog.clear()
        plugin = Plugin(name='old%d' % number)
        folder = tmp_path / 'plugins' / plugin.name
        folder.mkdir()
        (folder / 'hook.py').write_text(FAULTY % (before, inside or 'pass'), encoding='utf-8')
        if plugin.load_plugin():
            await core.services['app_svc'].run_plugin_hook(plugin.enable, web.Application())
        await next(contact for contact in core.services['contact_svc'].contacts if contact.name == 'websocket').handler.handle(Connection('/old', {}))
        first, *others = code(says)
        words = re.sub(re.escape('<name>'), plugin.name, first).replace('<package>', 'no_such_package')
        found = [record.getMessage() for record in caplog.records if words in record.getMessage()]
        assert found, (says, caplog.text)
        assert not others or any(other in ' '.join(found) for other in others), (says, found)


async def test_a_handle_has_to_say_who_may_use_it():
    block, = _blocks('Web sockets')
    names = {}
    exec(block, names)

    async def ask(handle, key):
        handler, connection = Handler({}), Connection('/mine/1', {'Authorization': key})
        handler.handles.append(handle)
        await handler.handle(connection)
        return connection.sent

    handle = names['Handle']('mine', 'right')
    assert await ask(handle, 'right') == ['hello']
    assert None in await ask(handle, 'wrong') and 'hello' not in await ask(handle, 'wrong')
    del names['Handle'].permits
    refused = await ask(handle, 'right')
    assert 'hello' not in refused and 'this plugin does not say who may use it' in refused[0]


async def test_core_asks_for_the_login_of_a_web_socket_of_the_plugin(core):
    address = '/api/v2/plugins/%s/socket' % MINE
    assert (await core.ask('GET', address, None))[0] == 401
    async with core.client.ws_connect(address, headers={'KEY': core.keys['red']}) as socket:
        assert await socket.receive_str() == 'hello'


# addresses, middleware

async def test_the_plugin_keeps_its_addresses_apart_from_those_of_core(core):
    statuses = {address: (await core.ask('GET', address))[0] for address in ('/plugin/mine/gui', '/plugin/mine/data', '/api/mine', '/api/v2/plugins/mine/data', '/api/v2/mine')}
    assert statuses == {'/plugin/mine/gui': 200, '/plugin/mine/data': 200, '/api/mine': 200, '/api/v2/plugins/mine/data': 200, '/api/v2/mine': 404}
    assert (await core.ask('GET', '/api/v2/plugins/mine/data', None))[0] == 401
    assert (await core.ask('GET', '/plugin/mine/data', None))[0] == 200  # there the plugin has to ask


async def test_a_middleware_sees_only_the_requests_to_its_plugin(core):
    asked = importlib.import_module('plugins.%s.hook' % MINE).asked
    asked.clear()
    for address in ('/api/v2/agents', '/plugin/mine/data', '/enter'):
        await core.ask('GET', address)
    assert asked == ['/plugin/mine/data']


# functions, pages

def test_the_functions_of_core_are_gone_and_the_new_ones_there(core):
    defined = {node.name for file in (CALDERA / 'app').rglob('*.py') for node in ast.walk(ast.parse(file.read_text(encoding='utf-8')))
               if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    rows = table('Before', section('Functions and values of core'))
    assert len(rows) >= 11 and len(defined) > 500
    for old, _ in rows:
        for name in code(old.split(' of ')[0]):
            if name.startswith('app.'):
                with pytest.raises(ImportError):
                    importlib.import_module(name)
            elif name == 'loop':
                assert not [service for service in core.services.values() if hasattr(service, 'loop')]
            else:
                assert name.split('.')[-1] not in defined, old
    import aiohttp_security
    assert not hasattr(aiohttp_security, 'login_required') and not hasattr(aiohttp_security, 'has_permission')
    from app.utility.config_util import ensure_local_config
    assert callable(ensure_local_config) and callable(check_authorization)
    assert 'contacts' in inspect.signature(SSHServerTunnel).parameters
    parameters = inspect.signature(core.services['planning_svc'].add_test_variants).parameters
    assert {'links', 'agent', 'operation', 'trim_missing_requirements'} <= parameters.keys()


def test_the_files_of_core_that_a_page_used_are_gone():
    rows = table('Before', section('Pages').split('A page in `gui/views`')[0])
    files = [name for before, _ in rows for name in code(before)]
    assert len(rows) == 5 and len(files) >= 12
    folder = '/gui/img/'
    for name in files:
        if name.startswith('/gui/') and '...' not in name:
            assert not (CALDERA / 'static' / name.removeprefix('/gui/')).exists(), name
        elif name.endswith('.png'):
            assert not (CALDERA / 'static' / folder.removeprefix('/gui/') / name).exists(), name
    templates = set(re.findall(r"'([\w.]+\.html)'", rows[0][0]))
    assert len(templates) == 2 and not [name for name in templates if list(CALDERA.glob('**/templates/' + name))]
    assert (CALDERA / 'tools' / 'fetch_webfonts.py').is_file()


@pytest.mark.skipif(not (MAGMA / 'src').is_dir(), reason='the plugin magma is not here')
def test_the_parts_of_the_web_interface_are_gone_and_the_new_ones_there():
    source, packages = MAGMA / 'src', json.loads((MAGMA / 'package.json').read_text(encoding='utf-8'))
    packages = {*packages['dependencies'], *packages['devDependencies']}
    stores = {file.stem: file.read_text(encoding='utf-8') for file in (source / 'stores').glob('*.js')}

    def has(store, function):
        return bool(re.search(r'^\s*(async )?%s\(' % function, stores[store], re.M))

    rows = table('Before', section('Pages').split('A page in `gui/views`')[1])
    assert len(rows) >= 5
    for before, now in rows:
        names = code(before)
        store = names[-1] if names[-1] in stores else None
        for name in names:
            if name.startswith('@/'):
                assert not (source / name.removeprefix('@/')).exists(), name
            elif store and name != store:
                assert not has(store, name), name
            elif not store:
                assert name not in packages, name
        for name, store in re.findall(r'`(\w+)\(\$api\)` of `(\w+)`', now):
            assert has(store, name), now
