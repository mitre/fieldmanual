"""What the manual says about data files, rules, settings, requests and versions is true for core.

Run from the caldera root, e.g. ``python -m pytest plugins/fieldmanual/tests``.
"""
import argparse
import ast
import inspect
import json
import re
import shlex
from collections import defaultdict
from pathlib import Path

import marshmallow as ma
import pytest
import yaml
from aiohttp import FormData

import server as server_module
from app.contacts.tunnels.tunnel_ssh import TEMPORARY_HOST_KEY
from app.objects.c_ability import Ability
from app.objects.c_adversary import Adversary
from app.objects.c_agent import Agent
from app.objects.c_objective import Objective
from app.objects.c_obfuscator import Obfuscator
from app.objects.c_operation import Operation, OperationSchema
from app.objects.c_planner import Planner
from app.objects.c_plugin import Plugin
from app.objects.c_source import Source
from app.objects.secondclass.c_executor import Executor, ExecutorSchema
from app.objects.secondclass.c_fact import Fact
from app.objects.secondclass.c_link import Link
from app.objects.secondclass.c_visibility import Visibility
from app.service.auth_svc import HEADER_API_KEY
from app.service.data_svc import DataService
from app.service.file_svc import FileSvc
from app.service.knowledge_svc import KnowledgeService
from app.service.planning_svc import PlanningService
from app.utility.base_service import BaseService
from app.utility.base_world import BaseWorld
from app.utility.config_util import SECRET_OPTIONS, make_secure_config
from app.utility.rule_set import RuleSet
from plugins.fieldmanual.tests.core import EXAMPLE, Core, plugins_to_start, write_example

PLUGIN = Path(__file__).resolve().parents[1]
CORE = PLUGIN.parents[1]
PAGES = {str(page.relative_to(PLUGIN)): page.read_text(encoding='utf-8') for page in sorted((PLUGIN / 'sphinx-docs').glob('*.md'))}
# a key that only this kind of data file has -> what core loads the file as
KINDS = dict(atomic_ordering=Adversary, goals=Objective, rules=Source, adjustments=Source, module=Planner)
BLOCK = re.compile(r'^ *```[^\n]*\n(.*?)^ *```', re.S | re.M)


def _examples():
    """Every data file, or part of one, that a page shows -> its place, what it is loaded as, and its content."""
    for page, text in PAGES.items():
        for block in BLOCK.finditer(text):
            place = '%s:%d' % (page, text.count('\n', 0, block.start()) + 1)
            try:
                content = yaml.safe_load(block[1])
            except yaml.YAMLError:
                continue
            entries = [entry for entry in (content if isinstance(content, list) else [content]) if isinstance(entry, dict)]
            if entries and all('action' in entry for entry in entries):
                yield place, Source, dict(rules=entries)
            for entry in entries:
                if 'platforms' in entry and 'tactic' in entry:
                    yield place, None, entry
                for kind in {KINDS[key] for key in KINDS if key in entry}:
                    yield place, kind, entry


EXAMPLES = list(_examples())


def _rules_of(heading):
    """The rules in the example below a heading."""
    page = next(text for text in PAGES.values() if '\n%s\n' % heading in text)
    line = page[:page.index('\n%s\n' % heading)].count('\n')
    return next(Source.load(Source.convert_file_data(content)).rules for place, kind, content in EXAMPLES
                if kind is Source and PAGES[place.rsplit(':', 1)[0]] is page and int(place.rsplit(':', 1)[1]) > line)


class TestExamples:

    def test_subjects_are_found(self):
        assert len(EXAMPLES) >= 24
        assert {kind for _, kind, _ in EXAMPLES} == {None, *KINDS.values()}

    @pytest.mark.parametrize('kind, content', [example[1:] for example in EXAMPLES], ids=[example[0] for example in EXAMPLES])
    async def test_every_example_can_be_loaded(self, kind, content, tmp_path, monkeypatch, caplog):
        if kind:
            assert kind.load(kind.convert_file_data(content))
            return
        monkeypatch.setattr(BaseService, '_services', {})
        monkeypatch.setattr(BaseWorld, '_app_configuration', {})
        monkeypatch.chdir(CORE)
        for name, settings in (('main', 'default'), ('payloads', 'payloads')):
            BaseWorld.apply_config(name, BaseWorld.strip_yml('conf/%s.yml' % settings)[0])
        file = tmp_path / content['tactic'] / ('%s.yml' % content.get('id', 'example'))
        file.parent.mkdir()
        file.write_text(yaml.safe_dump([content]), encoding='utf-8')
        data_svc = DataService()
        FileSvc()
        await data_svc.load_ability_file(str(file), BaseWorld.Access.RED)
        assert [record.getMessage() for record in caplog.records if record.levelname == 'ERROR'] == []
        ability, = await data_svc.locate('abilities')
        assert ability.technique_id and list(ability.executors)
        assert ability.additional_info == {}  # the names that core does not know
        # Core says nothing about such a name in a platform block
        assert {name for executors in content['platforms'].values() for executor in executors.values() for name in executor} <= set(ExecutorSchema().fields)


def test_parts_of_a_platform_block_are_those_that_core_reads():
    listed = re.search(r'Each platform block consists of a:\n((?:\* .*\n)+)', PAGES['sphinx-docs/Basic-Usage.md'])[1]
    names = re.findall(r'^\* (\w+) \(', listed, re.M)
    assert len(names) >= 6
    assert set(names) <= set(ExecutorSchema().fields)


class TestRules:
    """The results that the text below each example names."""

    @pytest.mark.parametrize('heading, value, allowed', [
        ('### Subnets', '10.245.112.1', True), ('### Subnets', '10.245.112.254', True), ('### Subnets', '10.245.113.1', False),
        ('### IP Addresses', '10.245.112.10', True), ('### IP Addresses', '10.245.112.100', False), ('### IP Addresses', '10.245.112.101', False),
        ('### IP Addresses', '10.245.112.10/32', True), ('### IP Addresses', '10.245.112.8/29', False),
        ('### IP Addresses', '10.245.112.10:445', True), ('### IP Addresses', '10.245.112.100:445', False),
    ])
    async def test_example(self, heading, value, allowed):
        rules = _rules_of(heading)
        assert await RuleSet(rules).is_fact_allowed(Fact(trait=rules[0].trait, value=value)) is allowed

    @pytest.mark.parametrize('match, value, matches', [
        ('127.0.0.1', '127.0.0.10', False), ('127.0.0.1', '127.0.0.1/32', True), (r'127\.0\.0\.1\d*', '127.0.0.10', True),
        ('127.0.0.1', '127.0.0.0/30', True), (r'10\.245\.112\.10$', '10.245.112.10', True),
        (r'10\.245\.112\.10$', '10.245.112.10/32', False), (r'10\.245\.112\.10$', '10.245.112.10:445', False),
    ])
    async def test_match_in_the_text(self, match, value, matches):
        rules = Source.load(dict(rules=[dict(action='DENY', trait='my.host.ip', match=match)])).rules
        assert match in ''.join(PAGES.values())
        assert await RuleSet(rules).is_fact_allowed(Fact(trait='my.host.ip', value=value)) is not matches


def test_default_obfuscator_is_the_one_that_core_has():
    """Each line that names the obfuscator used when a request has none."""
    named = [name for text in PAGES.values() for line in text.splitlines() if 'obfuscator' in line and 'default' in line
             for name in re.findall(r'\*([\w-]+)\*', line)]
    assert len(named) >= 1  # a command for one agent has no default any more
    assert set(named) == {Operation(name='').obfuscator}


def test_temporary_host_key_is_of_the_kind_that_core_makes():
    named = [kind for text in PAGES.values() for kind in re.findall(r'temporary (\w+) host key', text)]
    assert named
    assert {kind.lower() for kind in named} == {TEMPORARY_HOST_KEY.split('-')[0]}


def test_default_planner_is_the_one_that_core_has():
    named = [name for text in PAGES.values() for names in re.findall(r'default _(\w+)_ planner|default planner, _(\w+)_', text) for name in names if name]
    assert len(named) >= 3
    assert set(named) == {BaseWorld.strip_yml(CORE / 'conf' / 'default.yml')[0]['objects.planners.default']}


def test_visibility_is_the_one_that_an_operation_starts_with():
    page = PAGES['sphinx-docs/Basic-Usage.md']
    from_page, from_request, ability = re.search(r'web interface starts with (\d+), and one from a request that does not name it with (\d+)\. '
                                                 r'Each ability starts with (\d+)', page).groups()
    assert int(from_request) == inspect.signature(Operation.__init__).parameters['visibility'].default
    assert int(ability) == Visibility().score
    windows = [file.read_text(encoding='utf-8') for file in CORE.glob('plugins/magma/src/components/*/Create*Modal.vue')]
    if not windows:
        pytest.skip('The plugin magma is not here, so there are no pages to compare with.')
    starts = [start for text in windows for start in re.findall(r'\bvisibility = ref\((\d+)\)', text)]
    assert len(starts) >= 2
    assert set(starts) == {from_page}


def test_sample_report_encodes_the_commands_of_an_agent_as_core_does(monkeypatch):
    monkeypatch.setattr(BaseWorld, '_app_configuration', {})
    BaseWorld.apply_config('agents', BaseWorld.strip_yml(CORE / 'conf' / 'agents.yml')[0])
    page = PAGES['sphinx-docs/Operation-Results.md']
    sample = json.loads(BLOCK.search(page, page.index('### Sample Operation Report'))[1])
    agent, command = Agent(paw='abcdef'), BaseWorld.encode_string('whoami')
    agent.links.append(Link(command=command, plaintext_command=command, paw=agent.paw))
    fields = [name for name, value in agent.display['links'][0].items() if value == command]
    shown = [link[name] for agent in sample['host_group'] for link in agent['links'] for name in fields]
    assert len(fields) >= 2 and len(shown) >= 2
    assert [text for text in shown if BaseWorld.encode_string(BaseWorld.decode_bytes(text)) != text] == []


def test_sample_report_names_only_the_example_user():
    users = re.findall(r'/Users/(\w+)', PAGES['sphinx-docs/Operation-Results.md'])
    assert len(users) >= 30
    assert set(users) == {'foo'}


def test_settings_file_is_the_one_that_core_has(monkeypatch):
    """Each setting shown has the value in conf/default.yml, or a placeholder where the first start writes its own value."""
    monkeypatch.chdir(CORE)
    shipped, written = BaseWorld.strip_yml('conf/default.yml')[0], make_secure_config()
    placeholder = shipped['crypt_salt']
    expected = {name: value if written[name] == value else placeholder for name, value in shipped.items()}
    expected['users'] = {group: dict.fromkeys(users, placeholder) for group, users in written['users'].items()}
    blocks = [yaml.safe_load(block) for text in PAGES.values() for block in re.findall(r'^```yaml\n(.*?)^```', text, re.S | re.M)]
    files = [block for block in blocks if isinstance(block, dict) and len(block.keys() & shipped.keys()) > 0]

    assert files and max(len(file) for file in files) >= 20
    assert [(name, value) for file in files for name, value in file.items() if expected.get(name) != value] == []


def test_no_page_gives_a_value_that_each_server_makes_itself():
    """The first start writes a random value for each of these settings, so the one in conf/default.yml is not the one to
    use. Lines of a settings file show how a setting is written. A value that is an ordinary word counts beside its setting."""
    shipped = yaml.safe_load((CORE / 'conf' / 'default.yml').read_text(encoding='utf-8'))
    values = {option: shipped[option] for option in SECRET_OPTIONS}
    found = [(page, number, option) for page, text in PAGES.items() for number, line in enumerate(text.splitlines(), 1)
             for option, value in values.items()
             if value in line and (option in line or not value.isalpha()) and not re.match(r' *[\w.]+: ', line)]
    assert len(values) >= 6
    assert len([option for option in values if any(option in text for text in PAGES.values())]) >= 5
    assert found == []


class Curl(argparse.ArgumentParser):
    """The options of curl that the pages use. Another one is an error."""

    def __init__(self):
        super().__init__(allow_abbrev=False)
        for names in (('-s',), ('-k',)):
            self.add_argument(*names, action='store_true')
        for names in (('-X', '--request'), ('-d', '--data'), ('-F', '--form')):
            self.add_argument(*names)
        self.add_argument('-H', '--header', action='append', default=[])
        self.add_argument('url')

    def error(self, message):
        raise ValueError(message)


def _requests():
    """Every request that a page shows -> its place, the command without what the shell does with the answer, and the texts
    that the lines before it put into variables."""
    for page, text in PAGES.items():
        for block in BLOCK.finditer(text):
            first = text.count('\n', 0, block.start()) + 2
            variables = dict(re.findall(r"^(\w+)=\$\(echo '(.*)' \| base64\)$", block[1], re.M))
            for number, line in enumerate(block[1].splitlines(), first):
                line = line.strip().removeprefix('$ ')
                if line.startswith('curl '):
                    yield '%s:%d' % (page, number), re.split(r' [|>] |;', line)[0], variables


REQUESTS = list(_requests())
NOT_LISTED = {'id', 'name', 'objective'}  # what a request for an operation can also have: core makes the first, has no operation without the second, and leaves out the third
OBFUSCATORS = {'plain-text': 'plain_text', 'base64': 'base64_basic'}  # those that the pages use, and the module of each


@pytest.fixture
async def server(aiohttp_client, tmp_path, monkeypatch):
    """Core with its API and the plugins that answer a request of a page. No operation runs, and there is one object of each kind that a page names."""
    async def do_nothing(*_):
        pass

    monkeypatch.setattr(Operation, 'run', do_nothing)
    asked = set(re.findall(r'/api/v2/plugins/(\w+)/', ' '.join(line for _, line, _ in REQUESTS)))
    write_example(tmp_path, monkeypatch)
    server = await Core().start(aiohttp_client, monkeypatch, tmp_path, sorted(asked & {*plugins_to_start(), EXAMPLE}))

    ability = Ability(ability_id='an-ability', name='an ability', tactic='discovery', technique_id='T1033', technique_name='a technique',
                      executors=[Executor(name='sh', platform='linux', command='whoami')])
    adversary = Adversary(adversary_id='a-profile', name='a profile', atomic_ordering=[ability.ability_id])
    planner = Planner(planner_id='a-planner', name=server.settings['objects.planners.default'], description='', module='app.planners.atomic')
    source, objective = Source(id='a-source', name='basic'), Objective(id='495a9828-cab1-44dd-a0ca-66e58177d8cc', name='default')
    link = Link(command=BaseWorld.encode_string('whoami'), paw='abcdef', id='a-link', ability=ability, executor=next(ability.executors))
    agent = Agent(paw=link.paw, group='red', host='a-host', platform='linux', executors=['sh'])
    agent.links.append(link)
    operation = Operation(id='an-operation', name='an operation', group=agent.group, agents=[agent], adversary=adversary, planner=planner, source=source)
    operation.set_start_details()
    obfuscators = [Obfuscator(name=name, description='', module='app.obfuscators.' + module) for name, module in OBFUSCATORS.items()]
    for stored in (ability, adversary, planner, source, objective, agent, operation, *obfuscators):
        stored.access = BaseWorld.Access.RED
        await server.data_svc.store(stored)
    server.exfil_dir = tmp_path / server.settings['exfil_dir']
    server.agent, server.link, server.operation, server.source = agent, link, operation, source
    return server


class TestRequests:
    """What the pages say about requests, sent to core."""

    @staticmethod
    async def _upload(server, sender, content='text'):
        data = FormData()
        data.add_field('data', content, filename='file.txt')
        return await server.client.post('/file/upload', data=data, headers={'X-Request-Id': sender})

    @staticmethod
    def _get_files(server):
        return {str(file.parent.relative_to(server.exfil_dir)) for file in server.exfil_dir.rglob('file.txt')}

    def test_subjects_are_found(self):
        assert len(REQUESTS) >= 26

    @pytest.mark.parametrize('line, variables', [request[1:] for request in REQUESTS], ids=[request[0] for request in REQUESTS])
    async def test_every_request_is_accepted(self, server, line, variables, tmp_path, caplog):
        """With real values in the places that the reader fills in. A name that is not known here is an error."""
        operation, paw = server.operation, server.agent.paw
        assert (await self._upload(server, '%s-%s' % (server.agent.host, paw))).status == 200
        (agent, folders), = (await server.ask('GET', '/api/v2/exfil_files'))[1].items()
        (folder, files), = folders.items()
        ability, profile, planner = operation.adversary.atomic_ordering[0], operation.adversary.adversary_id, operation.planner.planner_id
        names = dict(API_KEY=server.keys['red'], operation_id=operation.id, adversary_id=profile, ability_id=ability, planner_id=planner, link_id=server.link.id,
                     source_id=server.source.id, agent=agent, operation=folder, file=next(iter(files)), payload='a-payload.txt', id='a-command',
                     **dict.fromkeys(('paw', 'agent_paw'), paw), **dict.fromkeys(('output', 'stderr'), 'dGV4dA=='), **dict.fromkeys(('exit_code', 'status', 'pid'), 0))

        def fill_in(text):
            text = text.replace('`hostname`', server.agent.host).replace('#{paw}', paw)
            return re.sub(r'\$(\w+)', lambda name: str(names[name[1]]), text)

        def fill_in_json(text):
            return re.sub(r'"\$(\w+)"|\$(\w+)', lambda name: json.dumps(names[name[1] or name[2]]), text)

        curl = Curl().parse_args(shlex.split(line)[1:])
        path = fill_in(re.sub(r'^(https?://)?[^/]+', '', curl.url))
        headers = dict(re.split(': ?', fill_in(header), maxsplit=1) for header in curl.header)
        if 'file' in headers:
            (tmp_path / 'data' / 'payloads' / headers['file']).write_text('text', encoding='utf-8')
        assert not curl.form or re.fullmatch(r'\w+=@.*', curl.form)

        def body():
            if curl.form:
                form = FormData()
                form.add_field(curl.form.partition('=')[0], 'text', filename='file.txt')
                return form
            if curl.data and curl.data[1:] in variables:
                return BaseWorld.encode_string(fill_in_json(variables[curl.data[1:]]))
            return json.dumps(json.loads(fill_in_json(curl.data))) if curl.data else None

        if curl.data:
            headers.setdefault('Content-Type', 'application/x-www-form-urlencoded')  # what curl says of a text
        method = curl.request or ('POST' if curl.data or curl.form else 'GET')
        assert (HEADER_API_KEY in headers) == path.startswith('/api/')
        if HEADER_API_KEY in headers:  # The page says that each of these needs a key, also with this address.
            without = {**headers, 'Host': 'localhost'}
            del without[HEADER_API_KEY]
            assert (await server.ask(method, path, None, without, data=body()))[0] == 401
        before = {name: list(stored) for name, stored in server.data_svc.ram.items()}

        status, answer = await server.ask(method, path, None, headers, data=body())

        assert status == (204 if method == 'DELETE' else 200), answer
        assert [record.getMessage() for record in caplog.records if record.levelname == 'ERROR'] == []
        if method == 'DELETE':
            assert [name for name, stored in server.data_svc.ram.items() if len(stored) < len(before[name])] == [path.split('/')[3]]

    async def test_defaults_of_an_operation(self, server):
        """An operation that is made from its name has each value that the page lists."""
        status, made = await server.ask('POST', '/api/v2/operations', json=dict(name='test'))
        assert status == 200, made
        listed = dict(re.findall(r'^\d+\) (\w+) \(defaults to (.+?)\)', PAGES['sphinx-docs/The-REST-API.md'], re.M))
        assert len(listed) >= 11
        assert made['adversary']['atomic_ordering'] == []
        texts = dict(adversary='an empty profile', planner='*%s*' % made['planner']['name'], source='*%s*' % made['source']['name'])
        given = {name: texts.get(name, '*%s*' % json.dumps(made[name]).strip('"') if made[name] != '' else 'empty string') for name in listed}
        assert listed == given
        assert listed.keys() == set(OperationSchema().load_fields) - NOT_LISTED

    @pytest.mark.parametrize('sender', ['', 'a-host', 'a-host-unknown'])
    async def test_header_of_an_upload_has_to_name_an_agent(self, server, sender):
        """Each page that describes the header names the status of the answer."""
        lines = {page: line for page, text in PAGES.items() for line in text.splitlines() if re.search('X-Request-Id.*status', line)}
        assert len(lines) >= 3
        answer = await self._upload(server, sender)
        assert {page: re.findall(r'\bstatus (\d+)', line) for page, line in lines.items()} == dict.fromkeys(lines, [str(answer.status)])
        assert not self._get_files(server)

    async def test_folder_of_an_upload(self, server):
        agent, text = '%s-%s' % (server.agent.host, server.agent.paw), PAGES['sphinx-docs/Exfiltration.md']
        name, = set(re.findall(r'(\w+)_<time>`', text))
        for content in ('first', 'second'):
            assert (await self._upload(server, agent, content)).status == 200
        during = self._get_files(server)
        assert len(during) == 1 and during.pop().startswith('%s/%s_' % (agent, server.operation.name))
        server.operation.state = server.operation.states['FINISHED']
        for content in ('first', 'second'):
            assert (await self._upload(server, agent, content)).status == 200
        after = self._get_files(server)
        assert len([folder for folder in after if folder.startswith('%s/%s_' % (agent, name))]) == 2


@pytest.mark.parametrize('field', ['atomic_ordering', 'phases'])
def test_message_names_the_field_with_the_bad_step(field):
    line = next(line for text in PAGES.values() for line in re.split(r'(?<=\.)\s', text) if 'bad step is refused' in line)
    steps = [{'ability_id': 123}]
    with pytest.raises(ma.ValidationError) as error:
        Adversary.schema.load(dict(name='test', **{field: steps if field == 'atomic_ordering' else {'1': steps}}))
    assert list(error.value.messages) == [field]
    assert '`%s`' % field in line


# a program that Caldera needs, and the versions behind its name
PROGRAM = re.compile(r'\b(python|node(?:\.?js)?|go(?:lang)?) +(?:version +)?((?:v?\d[\d.]*\+?(?:, | or | and )?)+)', re.I)


def _named_versions(text):
    """The versions of programs in a text -> pairs of the program and a version"""
    return [(program[1].lower()[:2], version) for program in PROGRAM.finditer(text) for version in re.findall(r'\d+(?:\.\d+)*', program[2])]


def test_versions_are_those_of_core():
    """Each version of a program is one that core's README asks for, and is written on one page only."""
    asked, named = defaultdict(set), defaultdict(lambda: defaultdict(set))
    for program, version in _named_versions((CORE / 'README.md').read_text(encoding='utf-8')):
        asked[program].add(version)
    for page, text in PAGES.items():
        for program, version in _named_versions(text):
            named[program][page].add(version)
    assert len(asked) == len(named) == 3
    assert {program: list(pages.values()) for program, pages in named.items()} == {program: [versions] for program, versions in asked.items()}


def test_commands_name_no_release():
    """The reader puts in the release, so no page has to change with a new one."""
    releases = [release for text in PAGES.values() for release in re.findall(r'git clone .*--branch (\S+)', text)]
    assert len(releases) >= 3
    assert set(releases) == {'x.x.x'}


def test_no_command_installs_packages_for_the_whole_system():
    """With sudo the packages do not go into the virtual environment that the page recommends."""
    commands = [(page, line.strip()) for page, text in PAGES.items() for line in text.splitlines() if re.search(r'\bpip3? install\b', line)]
    assert len(commands) >= 3
    assert [command for command in commands if 'sudo' in command[1]] == []


# a name in bold beside a word that says it is something to click, choose or open
CONTROL = re.compile(r'\b(?:click(?:ing)?|press|choos(?:e|ing)|select|open|under|with) (?:the )?\*\*([^*]+?):?\*\*(?! *:)'
                     r'|\*\*([^*]+?)\*\* (?:page|button|window|menu|adds?|removes?|works?|writes|reads|sends)\b', re.I)


def test_names_of_buttons_and_pages_are_those_of_the_web_interface():
    """A name in bold stands in a page of core's web interface or of a plugin: alone on its line or in quotes. The name of a
    page is an entry of the menu."""
    views = [file for folder in (CORE / 'plugins' / 'magma' / 'src', *CORE.glob('plugins/*/gui')) for file in folder.rglob('*')
             if file.suffix in ('.vue', '.js') and not {'node_modules', 'tests'} & set(file.relative_to(CORE).parts)]
    if not views:
        pytest.skip('The plugin magma is not here, so there are no pages to compare with.')
    shown = {name for file in views for line in file.read_text(encoding='utf-8').splitlines() for name in _shown_names(line)}
    named = {(page, name[1] or name[2]) for page, text in PAGES.items() for name in CONTROL.finditer(text)}
    menu = {name.lower() for file in views for name in re.findall(r'router-link\S*\(to="[^"]+"\) (.+)', file.read_text(encoding='utf-8'))}
    pages = {(page, name) for page, text in PAGES.items() for name in re.findall(r'\*\*([^*]+)\*\* page\b', text)}
    assert len(views) >= 60 and len(menu) >= 13
    assert len({name for _, name in pages}) >= 9
    assert sorted((page, name) for page, name in pages if name.lower() not in menu) == []
    assert len({name for _, name in named}) >= 30
    built = re.compile('|'.join(re.sub(r'\\\$\\\{.*?\\\}', r'\\w+', re.escape(name)) for name in shown if re.match(r'\w+ \$\{[^}]*\}$', name)))
    assert sorted((page, name) for page, name in named if name.lower() not in shown and not built.fullmatch(name.lower())) == []
    assert [page for page, text in PAGES.items() if re.search(r'Advanced\W+(->|>)', text)] == []  # a menu of the older pages


def _shown_names(line):
    """The texts of a line of a page: what stands in quotes, and each end of the line that begins after a space."""
    words = line.strip().split(' ')
    yield from (text.strip().lower() for text in re.findall(r'"([^"]+)"|\'([^\']+)\'|`([^`]+)`', line) for text in text)
    yield from (' '.join(words[start:]).lower() for start in range(max(0, len(words) - 6), len(words)))


def test_start_options_are_those_of_the_server():
    """The list of options has each option of server.py, and no other."""
    section = re.search(r'\n#+ Startup parameters\n(.*?)\n#', PAGES['sphinx-docs/Server-Configuration.md'], re.S)[1]
    listed = [option for line in section.splitlines() if line.startswith('- `-') for option in re.findall(r'(?<![\w-])--?[A-Za-z][\w-]*', line.partition('`:')[0])]
    options = [set(action.option_strings) for action in server_module._get_parser()._actions if '--help' not in action.option_strings]
    known = set().union(*options)
    assert len(options) >= 7
    assert set(listed) <= known
    assert [names for names in options if not names & set(listed)] == []
    used = {option for text in PAGES.values() for line in re.findall(r'server\.py((?: +[\w./-]+)+)', text) for option in re.findall(r'(?<!\S)--?[\w-]+', line)}
    assert len(used) >= 3
    assert used <= known


def test_live_line_names_each_change_that_core_knows():
    line = re.search(r'^live = (.+)$', PAGES['sphinx-docs/How-to-Build-Plugins.md'], re.M)[1]
    assert Plugin.read_live(ast.literal_eval(line)) == Plugin.LIVE_ACTIONS


def test_build_arguments_are_those_of_the_dockerfile():
    known = set(re.findall(r'^ARG (\w+)', (CORE / 'Dockerfile').read_text(encoding='utf-8'), re.M))
    used = {name for text in PAGES.values() for name in re.findall(r'--build-arg (\w+)', text)}
    builds = [line for text in PAGES.values() for line in re.findall(r'docker build .*', text)]
    assert len(known) >= 4 and len(builds) >= 1
    assert used <= known


def test_files_that_the_pages_name_exist():
    """Each file of core or of a plugin that is named with its folder. The reader makes the others."""
    made = {'conf/local.yml': 'the first start writes it', 'conf/foo.yml': 'an example of a name',
            'plugins/stockpile/app/privileged_persistence.py': 'the reader writes it',
            'plugins/stockpile/data/planners/80efdb6c-bb82-4f16-92ae-6f9d855bfb0e.yml': 'the reader writes it'}
    named = {(page, path) for page, text in PAGES.items() for path in re.findall(r'(?<![\w./-])/?((?:app|conf|plugins)/[\w./-]+\.(?:py|yml|vue|go))\b', text)}
    paths = {path for _, path in named}
    assert len(paths) >= 12
    assert made.keys() <= paths
    here = {path for path in paths if not path.startswith('plugins/') or any((CORE / Path(*Path(path).parts[:2])).glob('*'))}
    assert sorted((page, path) for page, path in named if path in here and path not in made and not (CORE / path).is_file()) == []


@pytest.mark.parametrize('heading, owners', [('Planning Service Utilities', (PlanningService,)), ('Operation Utilities', (Operation, PlanningService)),
                                             ('Knowledge Service', (KnowledgeService,))])
def test_functions_that_a_planner_can_call_exist(heading, owners):
    section = re.search(r'\n#+ %s\n(.*?)(?=\n#|\Z)' % heading, PAGES['sphinx-docs/How-to-Build-Planners.md'], re.S)[1]
    names = re.findall(r'^\s*[*-] +`(?:\w+\.)*(\w+)\(', section, re.M)
    assert len(names) >= 3
    assert [name for name in names if not any(hasattr(owner, name) for owner in owners)] == []


async def test_example_planner_runs_each_of_its_buckets():
    """The planner of the page asks for tactics that abilities have, and every branch of it is run."""
    page = PAGES['sphinx-docs/How-to-Build-Planners.md'].partition('### Creating the Planner Object')[0]
    code = ''.join(block[1] for block in BLOCK.finditer(page) if re.match(r'\s*class |    async def ', block[1]))
    tactics = {file.parent.name for file in CORE.glob('plugins/stockpile/data/abilities/*/*.yml')}
    if not tactics:
        pytest.skip('The plugin stockpile is not here, so there are no abilities to compare with.')
    space, asked, run = {}, set(), set()
    exec(compile(code, 'the example planner', 'exec'), space)

    class Planning:
        async def get_links(self, operation, buckets=None, **_):
            asked.update(buckets or ())
            return [Agent(paw='abcdef')] if set(buckets or ()) <= tactics else []  # only the paw is read

        async def exhaust_bucket(self, planner, bucket, operation, **_):
            asked.add(bucket)
            run.add(bucket)

        async def execute_planner(self, planner):
            for _ in range(20):
                if planner.next_bucket is None:
                    return
                await getattr(planner, planner.next_bucket)()

        async def default_next_bucket(self, current_bucket, state_machine):
            return state_machine[(state_machine.index(current_bucket) + 1) % len(state_machine)]

    class Running:
        def __init__(self, found):
            self.found = found
            self.agents = [Agent(paw='abcdef')]

        async def apply(self, link):
            return link

        async def wait_for_links_completion(self, links):
            run.add('privilege-escalation')

        async def has_fact(self, trait, value):
            return self.found

    runs = []
    for found in (True, False):
        run.clear()
        await space['LogicalPlanner'](Running(found), Planning()).execute()
        runs.append(set(run))
    assert len(asked) >= 5
    assert asked <= tactics
    assert runs == [asked, asked - {'persistence'}]  # the page leaves this one out when nothing was found
