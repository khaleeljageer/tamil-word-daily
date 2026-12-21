import pytest

from tamil_word import cli

COMMANDS = {
    "auth": [],
    "channels": [],
    "post-test": ["--channel", "1@newsletter"],
    "fetch": [],
    "refill": [],
    "review": [],
    "upcoming": [],
    "reject": ["word"],
    "preview": [],
    "publish": [],
    "resolve": ["--published"],
    "skip": [],
    "unskip": [],
    "history": [],
    "export": ["out.csv"],
    "status": [],
    "validate": [],
    "backup": [],
    "restore": ["copy.db"],
    "check": [],
    "wake": [],
    "can-sleep": [],
    "power-off": [],
}


@pytest.mark.parametrize(("name", "extra"), COMMANDS.items())
def test_every_command_runs_its_own_function(name, extra):
    args = cli.build_parser().parse_args([name, *extra])
    assert args.run is getattr(cli, name.replace("-", "_"))


def test_no_command_is_missing_from_this_test():
    parser = cli.build_parser()
    choices = next(a for a in parser._actions if a.choices and "auth" in a.choices).choices
    assert set(choices) == set(COMMANDS)
