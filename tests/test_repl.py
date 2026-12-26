from unittest.mock import Mock

import click
import pytest

import click_repl
from tests import mock_stdin


def test_simple_repl():
    @click.group()
    def cli():
        pass

    @cli.command()
    @click.option("--baz", is_flag=True)
    def foo(baz):
        print("Foo!")

    @cli.command()
    @click.option("--foo", is_flag=True)
    def bar(foo):
        print("Bar!")

    click_repl.register_repl(cli)

    with pytest.raises(SystemExit):
        cli(args=[], prog_name="test_simple_repl")


def test_repl_dispatches_subcommand(capsys):
    @click.group(invoke_without_command=True)
    @click.pass_context
    def cli(ctx):
        if ctx.invoked_subcommand is None:
            click_repl.repl(ctx)

    @cli.command()
    def foo():
        print("Foo!")

    with mock_stdin("foo\n"):
        with pytest.raises(SystemExit):
            cli(args=[], prog_name="test_repl_dispatch_subcommand")

    assert capsys.readouterr().out.replace("\r\n", "\n") == "Foo!\n"


def _run_repl_with_error(monkeypatch, error, interactive=True):
    @click.group()
    def cli():
        pass

    @cli.command()
    def fail():
        raise error

    @cli.command()
    def hello():
        click.echo("hello")

    monkeypatch.setattr("click_repl.core.ISATTY", interactive)
    monkeypatch.setattr("click_repl._repl.ISATTY", interactive)
    if interactive:
        session = Mock()
        session.prompt.side_effect = ["fail", "hello", EOFError]
        monkeypatch.setattr("click_repl.core.PromptSession", Mock(return_value=session))
        click_repl.repl(click.Context(cli))
    else:
        with mock_stdin("fail\nhello\n"):
            click_repl.repl(click.Context(cli))


def test_interactive_command_error(monkeypatch, capsys):
    _run_repl_with_error(monkeypatch, RuntimeError("boom"))

    out, err = capsys.readouterr()
    assert out.splitlines() == ["hello"]
    assert "Traceback (most recent call last)" in err
    assert "RuntimeError: boom" in err


def test_piped_command_error(monkeypatch, capsys):
    with pytest.raises(RuntimeError, match="boom"):
        _run_repl_with_error(monkeypatch, RuntimeError("boom"), interactive=False)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("error", [click.Abort, KeyboardInterrupt, EOFError])
def test_interactive_command_abort(monkeypatch, error):
    with pytest.raises(error):
        _run_repl_with_error(monkeypatch, error())


@pytest.mark.parametrize("error", [click.exceptions.Exit, SystemExit])
def test_interactive_command_exit(monkeypatch, capsys, error):
    _run_repl_with_error(monkeypatch, error())
    out, err = capsys.readouterr()
    assert out.splitlines() == ["hello"]
    assert err == ""


def test_group_command_called(capsys):
    @click.group(invoke_without_command=True)
    @click.pass_context
    def cli(ctx):
        print("cli()")
        if ctx.invoked_subcommand is None:
            click_repl.repl(ctx)

    @cli.command()
    def foo():
        print("Foo!")

    @cli.command()
    def bar():
        print("Bar!")

    with mock_stdin("foo\nbar\n"):
        with pytest.raises(SystemExit):
            cli(args=[], prog_name="test_group_called")

    assert capsys.readouterr().out.replace("\r\n", "\n") == (
        "cli()\ncli()\nFoo!\ncli()\nBar!\n"
    )


@click.group(invoke_without_command=True)
@click.argument("argument", required=False)
@click.pass_context
def cli_arg_required_false(ctx, argument):
    if ctx.invoked_subcommand is None:
        click_repl.repl(ctx)


@cli_arg_required_false.command()
def foo():
    print("Foo")


@pytest.mark.parametrize(
    "args, stdin, expected_err, expected_output",
    [
        ([], "foo\n", click_repl.exceptions.InvalidGroupFormat, ""),
        (["temp_arg"], "", SystemExit, ""),
        (["temp_arg"], "foo\n", SystemExit, "Foo\n"),
    ],
)
def test_group_argument_with_required_false(
    capsys, args, stdin, expected_err, expected_output
):
    with pytest.raises(expected_err):
        with mock_stdin(stdin):
            cli_arg_required_false(args=args, prog_name="cli_arg_required_false")

    assert capsys.readouterr().out.replace("\r\n", "\n") == expected_output


@click.group(invoke_without_command=True)
@click.argument("argument")
@click.option("--option1", default=1, type=click.STRING)
@click.option("--option2")
@click.pass_context
def cmd(ctx, argument, option1, option2):
    print(f"cli({argument}, {option1}, {option2})")
    if ctx.invoked_subcommand is None:
        click_repl.repl(ctx)


@cmd.command("foo")
def foo2():
    print("Foo!")


@pytest.mark.parametrize(
    "args, expected",
    [
        (["hi"], "cli(hi, 1, None)\ncli(hi, 1, None)\nFoo!\n"),
        (
            ["--option1", "opt1", "hi"],
            "cli(hi, opt1, None)\ncli(hi, opt1, None)\nFoo!\n",
        ),
        (["--option2", "opt2", "hi"], "cli(hi, 1, opt2)\ncli(hi, 1, opt2)\nFoo!\n"),
        (
            ["--option1", "opt1", "--option2", "opt2", "hi"],
            "cli(hi, opt1, opt2)\ncli(hi, opt1, opt2)\nFoo!\n",
        ),
    ],
)
def test_group_with_multiple_optional_args(capsys, args, expected):
    with pytest.raises(SystemExit):
        with mock_stdin("foo\n"):
            cmd(args=args, prog_name="test_group_with_multiple_args")
    assert capsys.readouterr().out.replace("\r\n", "\n") == expected


def test_inputs(capsys):
    @click.group(invoke_without_command=True)
    @click.pass_context
    def cli(ctx):
        if ctx.invoked_subcommand is None:
            ctx.invoke(repl)

    @cli.command()
    @click.pass_context
    def repl(ctx):
        click_repl.repl(ctx)

    try:
        cli(args=["repl"], prog_name="test_inputs")

    except (SystemExit, Exception) as e:
        if (
            type(e).__name__ == "prompt_toolkit.output.win32.NoConsoleScreenBufferError"
            and str(e) == "No Windows console found. Are you running cmd.exe?"
        ):
            pass

    captured_stdout = capsys.readouterr().out.replace("\r\n", "\n")
    assert captured_stdout == ""
