"""Exercise recovery without SSH or a real GPG agent."""
import os
import pathlib
import shutil
import socket
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / '.bin/gpg-ssh'
HELPER = SCRIPT.read_text().split("<<'REMOTE'", 1)[1].split('\n', 1)[1].split('\nREMOTE\n', 1)[0]
BASHES = list(dict.fromkeys(['/bin/bash', shutil.which('bash')]))
# Exercise the macOS fallback even on hosts that have the flock executable.
WITHOUT_FLOCK = '''
command() {
    if [[ $1 == -v && $2 == flock ]]; then return 1; fi
    builtin command "$@"
}
'''


class RecoveryTests(unittest.TestCase):
    def test_script_starts_on_each_bash(self):
        for bash in BASHES:
            with self.subTest(bash=bash):
                result = subprocess.run([bash, str(SCRIPT), '--help'],
                                        capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('Usage: gpg-ssh', result.stdout)

    def test_stale_cleanup_journals(self):
        for pid in (None, '999999999', str(__import__('os').getpid())):
            with self.subTest(pid=pid), tempfile.TemporaryDirectory() as root:
                state = pathlib.Path(root) / 'agent.gpg-ssh'
                (state / 'cleaning').mkdir(parents=True)
                (state / 'owner').write_text('gpg-ssh.test\n')
                if pid is not None:
                    (state / 'cleaning/pid').write_text(pid + '\n')
                config = pathlib.Path(root) / 'config'
                config.write_text('[commit]\n\tgpgsign = true\n')
                repo = state / 'repo.0'
                repo.mkdir()
                (repo / 'changed').touch()
                (repo / 'config').write_bytes(str(config).encode() + b'\0')
                (repo / 'values').write_bytes(b'false\0false\0')
                result = subprocess.run(['/bin/bash', '-c', WITHOUT_FLOCK + HELPER, '--', 'recover', str(state)],
                                        capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse(state.exists())
                values = subprocess.check_output(['git', 'config', '--file', str(config),
                                                  '--get-all', 'commit.gpgsign'], text=True)
                self.assertEqual(values, 'false\nfalse\n')

    def test_live_kernel_lock_is_respected(self):
        import fcntl
        with tempfile.TemporaryDirectory() as root:
            state = pathlib.Path(root) / 'agent.gpg-ssh'
            state.mkdir()
            (state / 'owner').write_text('gpg-ssh.test\n')
            with (state / 'cleanup.lock').open('w') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                result = subprocess.run(['/bin/bash', '-c', WITHOUT_FLOCK + HELPER, '--', 'recover', str(state)],
                                        capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 1)
                self.assertIn('another cleanup is still running', result.stderr)
                self.assertTrue(state.exists())
            result = subprocess.run(['/bin/bash', '-c', WITHOUT_FLOCK + HELPER, '--', 'recover', str(state)],
                                    capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(state.exists())

    def test_perl_lock_survives_child_exit_and_releases_on_sigkill(self):
        import fcntl
        definitions = HELPER.split('\ncase $action in', 1)[0]
        for bash in BASHES:
            with self.subTest(bash=bash), tempfile.TemporaryDirectory() as root:
                state = pathlib.Path(root) / 'agent.gpg-ssh'
                state.mkdir()
                process = subprocess.Popen(
                    [bash, '-c', WITHOUT_FLOCK + definitions + '''
exec 9>"$lockdir/cleanup.lock"
lock_cleanup
printf 'locked\\n'
IFS= read -r _
''', '--', 'cleanup', str(pathlib.Path(root) / 'agent'), 'gpg-ssh.test'],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                try:
                    self.assertEqual(process.stdout.readline(), 'locked\n')
                    with (state / 'cleanup.lock').open('w') as lock:
                        with self.assertRaises(BlockingIOError):
                            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        process.kill()
                        process.wait(timeout=5)
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait(timeout=5)
                    process.stdin.close()
                    process.stdout.close()

    def test_prepare_session_and_standalone_restore(self):
        for bash in BASHES:
            for already_signed in (False, True):
                with self.subTest(bash=bash, already_signed=already_signed), tempfile.TemporaryDirectory() as root:
                    root = pathlib.Path(root)
                    bin_dir = root / 'bin'
                    bin_dir.mkdir()
                    # Never touch the user's real GPG agent.
                    for tool in ('gpg', 'gpgconf', 'pkill', 'pgrep'):
                        stub = bin_dir / tool
                        stub.write_text('#!/bin/sh\nexit 1\n')
                        stub.chmod(0o755)
                    env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ['PATH'],
                               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
                    repo = root / 'repo'
                    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
                    config = repo / '.git/config'
                    original = '[user]\n\temail = test@example.com\n[commit]\n\tgpgsign = ' + ('true' if already_signed else 'false') + '\n'
                    config.write_text(original)
                    agent_socket = root / 'agent'
                    state = root / 'agent.gpg-ssh'

                    def run_helper(action, *args):
                        result = subprocess.run(
                            [bash, '-c', WITHOUT_FLOCK + HELPER, '--', action,
                             str(agent_socket), 'gpg-ssh.test', *map(str, args)],
                            env=env, input='', capture_output=True, text=True, timeout=10)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        return result

                    run_helper('prepare', root / 'control')
                    # The saved recovery script must carry its lock helper.
                    result = subprocess.run([bash, '-c', WITHOUT_FLOCK + (state / 'restore.sh').read_text()],
                                            env=env, capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertFalse(state.exists())
                    run_helper('prepare', root / 'control')
                    with socket.socket(socket.AF_UNIX) as forwarded:
                        forwarded.bind(str(agent_socket))
                        result = run_helper('session', repo, repo)
                    self.assertEqual(result.stderr.count('signing enabled in'), 0 if already_signed else 1)
                    self.assertIn('warning: could not list a remote public key matching <test@example.com>', result.stderr)
                    self.assertEqual(config.read_text(), original)
                    self.assertFalse(state.exists())

    def test_public_key_warning_uses_effective_git_identity(self):
        definitions = HELPER.split('\ncase $action in', 1)[0]
        cases = [
            ('global email', {}, '<global@example.com>', 1, 'could not list'),
            ('repo email', {'user.email': 'repo@example.com'}, '<repo@example.com>', 1, 'could not list'),
            ('explicit key', {'user.signingkey': 'ABCDEF!'}, 'ABCDEF', 1, 'could not list'),
            ('present key', {'user.signingkey': 'ABCDEF'}, 'ABCDEF', 0, None),
            ('legacy program', {'gpg.program': 'custom-gpg'}, '<global@example.com>', 0, None),
            ('openpgp program overrides legacy', {'gpg.program': 'missing-gpg', 'gpg.openpgp.program': 'custom-gpg'}, '<global@example.com>', 0, None),
            ('missing program', {'gpg.program': 'missing-gpg'}, None, 0, 'missing command'),
            ('unknown identity', {'user.email': ''}, None, 0, 'neither user.signingkey nor user.email'),
        ]
        for bash in BASHES:
            for name, settings, selector, status, warning in cases:
                with self.subTest(bash=bash, case=name), tempfile.TemporaryDirectory() as root:
                    root = pathlib.Path(root)
                    repo = root / 'repo'
                    global_config = root / 'gitconfig'
                    global_config.write_text('[user]\n\temail = global@example.com\n')
                    bin_dir = root / 'bin'
                    bin_dir.mkdir()
                    for tool in ('gpg', 'custom-gpg'):
                        stub = bin_dir / tool
                        stub.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >"$GPG_ARGS"\nexit "$GPG_STATUS"\n')
                        stub.chmod(0o755)
                    args_file = root / 'gpg-args'
                    env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ['PATH'],
                               GIT_CONFIG_GLOBAL=str(global_config), GIT_CONFIG_SYSTEM=os.devnull,
                               GPG_ARGS=str(args_file), GPG_STATUS=str(status))
                    subprocess.run(['git', 'init', '-q', str(repo)], env=env, check=True)
                    for key, value in settings.items():
                        subprocess.run(['git', '-C', str(repo), 'config', key, value], env=env, check=True)
                    result = subprocess.run(
                        [bash, '-c', definitions + '\nwarn_missing_public_key "$1"', '--',
                         'cleanup', str(root / 'agent'), 'gpg-ssh.test', str(repo)],
                        env=env, capture_output=True, text=True, timeout=5)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    if warning:
                        self.assertIn(warning, result.stderr)
                    else:
                        self.assertEqual(result.stderr, '')
                    if selector is None:
                        self.assertFalse(args_file.exists())
                    else:
                        self.assertEqual(args_file.read_text().splitlines(),
                                         ['--batch', '--list-keys', '--', selector])


if __name__ == '__main__':
    unittest.main()
