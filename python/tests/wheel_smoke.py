"""Public-fixture acceptance of the installed wheel; child CLI sockets denied."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--fixtures', required=True, type=Path)
    parser.add_argument('--work-dir', type=Path)
    args = parser.parse_args()
    fixtures = args.fixtures.resolve()
    guard = Path(__file__).resolve().parent / 'offline_guard'
    env = {'PATH': os.environ.get('PATH', ''), 'PYTHONPATH': str(guard), 'PYTHONDONTWRITEBYTECODE': '1'}
    paths = sorted([*fixtures.glob('*.xlsx'), *fixtures.glob('*.docx')])
    assert len(paths) == 5
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    count = 0
    with tempfile.TemporaryDirectory(dir=args.work_dir) as directory:
        work = Path(directory)
        def run(arguments, expected, structured=True):
            nonlocal count
            proc = subprocess.run([sys.executable, '-m', 'vendor_preflight', *arguments], cwd=work, env=env, capture_output=True, text=True)
            assert proc.returncode == expected, (proc.returncode, expected, proc.stderr)
            count += 1
            return json.loads(proc.stdout) if structured else proc.stdout
        for path in paths:
            run([str(path), '--json'], 2)
        result = run([str(fixtures / 'synthetic-five-layer-residue.xlsx'), '--old-name', 'Synthetic Former Client', '--json'], 2)
        assert result['summary']['oldNameMatches'] == 11
        assert 'Synthetic Former Client' not in json.dumps(result)
        agreement, questions = work / 'agreement.txt', work / 'questions.txt'
        agreement.write_text('Notify customer within 90 days after discovery of a security incident.\n')
        questions.write_text('Notify customer within 30 days after discovery of a security incident.\n')
        result = run(['compare-msa', str(agreement), str(questions), '--json'], 2)
        difference = result['comparisons'][0]['differences'][0]
        assert difference['agreement']['amount'] == 90
        assert difference['questionnaire']['amount'] == 30
        run(['compare-msa', str(agreement), str(agreement), '--json'], 0)
        output = work / 'private-report.json'
        run([str(paths[0]), '--json', '--output', str(output)], 2)
        assert output.stat().st_mode & 0o777 == 0o600
        saved = output.read_bytes()
        run([str(paths[0]), '--output', str(output)], 1, False)
        assert output.read_bytes() == saved
        run([str(work / 'missing.xlsx')], 1, False)
        probe = subprocess.run([sys.executable, '-c', 'import vendor_preflight, importlib.metadata, socket; assert "site-packages" in vendor_preflight.__file__; assert importlib.metadata.requires("vendor-preflight") in (None, []);\ntry: socket.socket()\nexcept PermissionError: print("OFFLINE_INSTALLED_WHEEL_CONFIRMED")\nelse: raise AssertionError("network not denied")'], cwd=work, env=env, capture_output=True, text=True, check=True)
        assert probe.stdout.strip() == 'OFFLINE_INSTALLED_WHEEL_CONFIRMED'
    assert before == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    print(json.dumps({'installedCliPassed': count, 'python': sys.version.split()[0], 'samplesByteUnchanged': 5, 'runtimeDependencies': 0, 'socketAuditDenied': True}))


if __name__ == '__main__':
    main()
