from click import command, echo_via_pager
from click.testing import CliRunner


def test_echo_via_pager_under_clirunner():
    @command()
    def cli():
        echo_via_pager("Hello, Click!")

    result = CliRunner().invoke(cli)
    assert result.exception is None
    assert result.output == "Hello, Click!\n"
