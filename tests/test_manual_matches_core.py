"""What the manual says about data files, rules, settings and versions is true for core.

Run from the caldera root, e.g. ``python -m pytest plugins/fieldmanual/tests``.
"""
import re
from collections import defaultdict
from pathlib import Path

import marshmallow as ma
import pytest
import yaml

from app.objects.c_adversary import Adversary
from app.objects.c_objective import Objective
from app.objects.c_operation import Operation
from app.objects.c_planner import Planner
from app.objects.c_source import Source
from app.objects.secondclass.c_fact import Fact
from app.service.data_svc import DataService
from app.service.file_svc import FileSvc
from app.utility.base_service import BaseService
from app.utility.base_world import BaseWorld
from app.utility.config_util import SECRET_OPTIONS, make_secure_config
from app.utility.rule_set import RuleSet

PLUGIN = Path(__file__).resolve().parents[1]
CORE = PLUGIN.parents[1]
PAGES = {str(page.relative_to(PLUGIN)): page.read_text(encoding='utf-8') for page in sorted((PLUGIN / 'sphinx-docs').glob('*.md'))}
# a key that only this kind of data file has -> what core loads the file as
KINDS = dict(atomic_ordering=Adversary, goals=Objective, rules=Source, adjustments=Source, module=Planner)


def _examples():
    """Every data file, or part of one, that a page shows -> its place, what it is loaded as, and its content."""
    for page, text in PAGES.items():
        for block in re.finditer(r'^ *```\w*\n(.*?)^ *```', text, re.S | re.M):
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
        assert len(EXAMPLES) >= 22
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


class TestRules:
    """The results that the text below each example names."""

    @pytest.mark.parametrize('heading, value, allowed', [
        ('### Subnets', '10.245.112.1', True), ('### Subnets', '10.245.112.254', True), ('### Subnets', '10.245.113.1', False),
        ('### IP Addresses', '10.245.112.10', True), ('### IP Addresses', '10.245.112.100', False), ('### IP Addresses', '10.245.112.101', False),
        ('### IP Addresses', '10.245.112.10/32', True), ('### IP Addresses', '10.245.112.100/30', True),
    ])
    async def test_example(self, heading, value, allowed):
        rules = _rules_of(heading)
        assert await RuleSet(rules).is_fact_allowed(Fact(trait=rules[0].trait, value=value)) is allowed

    @pytest.mark.parametrize('match, value, matches', [
        ('127.0.0.1', '127.0.0.10', False), ('127.0.0.1', '127.0.0.1/32', True), (r'127\.0\.0\.1\d*', '127.0.0.10', True),
        (r'10\.245\.112\.10$', '10.245.112.10', True), (r'10\.245\.112\.10$', '10.245.112.10/32', False), (r'10\.245\.112\.10$', '10.245.112.100/30', False),
    ])
    async def test_match_in_the_text(self, match, value, matches):
        rules = Source.load(dict(rules=[dict(action='DENY', trait='my.host.ip', match=match)])).rules
        assert match in ''.join(PAGES.values())
        assert await RuleSet(rules).is_fact_allowed(Fact(trait='my.host.ip', value=value)) is not matches


def test_default_obfuscator_is_the_one_that_core_has():
    """Each line that names the obfuscator used when a request has none."""
    named = [name for text in PAGES.values() for line in text.splitlines() if 'obfuscator' in line and 'default' in line
             for name in re.findall(r'\*([\w-]+)\*', line)]
    assert len(named) >= 2
    assert set(named) == {Operation(name='').obfuscator}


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


@pytest.mark.parametrize('field', ['atomic_ordering', 'phases'])
def test_message_names_the_field_with_the_bad_step(field):
    line = next(line for text in PAGES.values() for line in re.split(r'(?<=\.)\s', text) if 'bad step is refused' in line)
    steps = [{'ability_id': 123}]
    with pytest.raises(ma.ValidationError) as error:
        Adversary.schema.load(dict(name='test', **{field: steps if field == 'atomic_ordering' else {'1': steps}}))
    assert list(error.value.messages) == [field]
    assert '`%s`' % field in line


# a program that Caldera needs, and the versions behind its name
PROGRAM = re.compile(r'\b(python|node(?:\.?js)?|go(?:lang)?) +((?:v?\d[\d.]*\+?(?:, | or | and )?)+)', re.I)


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
