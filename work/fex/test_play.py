"""Steam이나 게임을 열지 않고 전용 실행 경로와 주행 집계를 검사한다."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from frames import benchmark, low1, measure, memory_windows
from display_latency import long_gaps, phases, summarize


class Motorfest(unittest.TestCase):
    def test_display_window_requires_complete_unique_presentations(self):
        log = ['input: guest focus game(2698940)', 'perf: active-us 1 foreground=1']
        for i in range(13):
            at = 1_000_000 + i * 5_000_000
            log += ['perf: flush n=1 | shown n=1 p50',
                    f'perf: display-us 1 2 3 {at-3} {at-2} {at-1} {at} {at}',
                    'perf: intervals-us 5000000',
                    f'perf: presented n=1 zero={int(i == 2)} interval p5/p50/p95=1/1/1 last-us={at}']
        self.assertEqual(next(summarize(log, 1, 0))[1], 8)
        gaps = summarize(log, 1, 0, gaps=True)
        self.assertEqual(len(gaps), 8)
        self.assertEqual(gaps[0], (21000000, 0, 5000000, 5000000))
        mismatch = [s.replace('16000000', '15999000') if 'display-us' in s else s for s in log]
        with self.assertRaisesRegex(ValueError, 'unmatched'):
            summarize(mismatch, 1, 0, gaps=True)
        enabled = ['perf: sync-link-us 1 on']
        self.assertEqual(next(summarize(enabled+log, 2, 0, sync_link=True))[1], 8)
        for events in ([], enabled+['perf: sync-link-us 18000000 off'],
                       enabled+['perf: sync-link-us 30000000 replaced'],
                       enabled+['perf: sync-link-us 30000000 off', 'perf: sync-link-us 31000000 on']):
            with self.assertRaises(ValueError):
                summarize(events+log, len(events)+1, 0, sync_link=True)
        for i, old, new in [(-1, 'zero=0', 'zero=1'), (-7, '56000000', '0'),
                            (-7, '56000000', '51000000'), (1, 'foreground=1', 'foreground=0')]:
            invalid = log.copy()
            invalid[i] = invalid[i].replace(old, new)
            with self.assertRaises(ValueError):
                list(summarize(invalid, 1, 0))

    def test_display_callbacks_may_lag_and_gpu_time_can_be_missing(self):
        result = {k: (n, mid) for k, n, mid, _, _ in phases([
            (1000, 1100, 1200, 1300, 1400, 1500, 2100, 2000),
            (3000, 3100, 3200, 3300, 0, 0, 4100, 4000)])}
        self.assertEqual(result['gpu_screen'], (1, 0.5))
        self.assertEqual(result['callback_screen'], (2, -0.1))
        self.assertEqual(result['flush_screen'], (2, 1.0))
        frames = [(3000, 3100, 3200, 3300, 0, 0, 4100, 42999),
                  (44000, 44100, 44200, 44300, 44400, 44500, 44600, 83999)]
        first = (1000, 1100, 1200, 1300, 1400, 1500, 2100, 2000)
        self.assertEqual(long_gaps(first, frames, [40999, 41000], 1000),
                         [(82999, 41000, None, 41000)])
        with self.assertRaises(ValueError):
            list(phases([(1000, 900, 1200, 1300, 1400, 1500, 1600, 2000)]))

    def test_steam_ui_layer(self):
        script = Path(__file__).parents[1] / 'wine/proton/steam-ui-layer.py'
        stock = Path('/Applications/FX Steam Launcher.app/Contents/Resources/steamac-layer.img')
        with tempfile.TemporaryDirectory() as tmp:
            def layer(path, *args):
                return subprocess.run(['python3', '-I', script, path, tmp, *args], capture_output=True, text=True)

            unknown = Path(tmp) / 'unknown.img'
            unknown.write_bytes(b'other version')
            self.assertEqual(layer(unknown).stdout.strip(), str(unknown))
            if not stock.is_file():
                return
            before = stock.read_bytes()
            result = layer(stock)
            self.assertEqual(result.returncode, 0, result.stderr)
            copy = Path(result.stdout.strip())
            if copy == stock:
                self.skipTest('FX 1.11.1 layer unavailable')
            self.assertEqual(copy.parent, Path(tmp))
            self.assertFalse(copy.samefile(stock))
            data = copy.read_bytes()
            self.assertEqual(len(data), len(before))
            self.assertEqual(data.count(b'Environment=STEAM_EXTRA_ARGS=-cef-disable-gpu'), 1)
            self.assertEqual(layer(stock).stdout, result.stdout)
            quick = Path(layer(stock, '--quick').stdout.strip())
            self.assertNotEqual(quick, copy)
            self.assertEqual(len(quick.read_bytes()), len(before))
            self.assertIn(b'Environment="STEAM_EXTRA_ARGS=-cef-disable-gpu -applaunch 2698940"', quick.read_bytes())
            self.assertEqual(layer(unknown, '--quick').stdout.strip(), str(unknown))
            self.assertEqual(copy.read_bytes(), data)
            copy.write_bytes(b'changed')
            self.assertNotEqual(layer(stock).returncode, 0)
            self.assertEqual(copy.read_bytes(), b'changed')
            self.assertEqual(stock.read_bytes(), before)

    def test_only_motorfest_uses_checked_copy(self):
        with tempfile.TemporaryDirectory() as home:
            stock = Path(home) / '.local/share/Steam/steamapps/common/FEX-Emu/fex-compat-tool'
            copy = Path(home) / 'mf32/FEX-Emu/fex-compat-tool'
            for tool in (stock, copy):
                tool.parent.mkdir(parents=True)
                tool.touch()
            copy.write_text('#!/bin/bash\n[[ $FEX_DYNAMICL1CACHEINCREASECOUNTHEURISTIC == 125 ]] || exit 18\n'
                            '[[ $2 == "two words" && $FEX_DISKCACHE == 0 ]] && exit 17\nprintf "%s\\n" "$@"\n')
            copy.chmod(0o700)
            directory = copy.parent.parent
            with (directory / 'checked').open('w') as manifest:
                subprocess.run(['sha256sum', stock, copy], stdout=manifest, check=True)
            args = ['bash', Path(__file__).with_name('play.sh'), stock, 'run', 'two words']
            env = dict(os.environ, HOME=home, SteamAppId='2698940')
            self.assertEqual(subprocess.run(args, env=env).returncode, 17)
            self.assertEqual(subprocess.run(args, env=dict(env, SteamAppId='1')).returncode, 1)
            proton = Path(home) / '.local/share/Steam/compatibilitytools.d/fx_x64_fex/proton'
            launch = ['waitforexitandrun', '--', str(proton), 'waitforexitandrun', '/The Crew/TheCrewMotorfest.exe']
            seen = subprocess.check_output(args[:3] + launch, env=env, text=True).splitlines()
            self.assertEqual(seen, launch)
            launcher = stock.parents[2] / 'compatdata/2698940-fx-x64/pfx/drive_c/Program Files (x86)/Ubisoft/Ubisoft Game Launcher'
            launcher.mkdir(parents=True)
            (launcher / 'upc.exe').touch()
            uptime = Path(home) / 'uptime'
            script = Path(home) / 'test.sh'
            script.write_text('sleep() { echo "sleep $1"; }\n' +
                              args[1].read_text().replace('/proc/uptime', '"$HOME/uptime"'))
            for seconds, expected in [(69, 'sleep 13\n'), (82, '')]:
                uptime.write_text(f'{seconds}.50 9.0\n')
                result = subprocess.run(['bash', script, stock, 'waitforexitandrun', 'two words'],
                                        env=env, capture_output=True, text=True)
                self.assertEqual((result.returncode, result.stdout), (17, expected))
                if expected:
                    self.assertIn('warmed=1', result.stderr)
            stock.write_text('update')
            self.assertEqual(subprocess.run(args, env=env, stderr=subprocess.PIPE).returncode, 1)

    def test_probe_is_opt_in_and_isolated(self):
        source = Path(__file__).parents[1] / 'wine/proton/fx-dev-run.sh'
        # 설정 분기까지만 읽고 실행 파일 검사와 호스트 접근 전에 끝낸다.
        prefix, marker, _ = source.read_text().partition('\n[[ "$bin" == /*')
        self.assertTrue(marker)
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            script = home / 'work/wine/proton/fx-dev-run.sh'
            script.parent.mkdir(parents=True)
            script.write_text(prefix + '\necho "$bin" "${MVK_CONFIG_SYNCHRONOUS_QUEUE_SUBMITS-unset}" '
                              '"${MVK_CONFIG_PERFORMANCE_TRACKING-unset}" "${vm_args[@]}"\n')
            root = home / '.superpowers/p01'
            live = home / '.local/share/fx-u1111/t32'
            for path in (live, root / 'trial'):
                path.mkdir(parents=True)
                (path / 'official-trial.img').touch()
            binary = root / 'fx/work/out/steamac-vm'

            def run(mode='p01', directory=None, exe=binary, driver='moltenvk', **options):
                env = dict(HOME=str(home), PATH=os.environ['PATH'], FX_MOTORFEST_TRIAL=mode, **options)
                directory = directory or (root / 'trial' if mode == 'p01' else live)
                return subprocess.check_output(['/bin/bash', script, directory, exe, driver],
                                               env=env, text=True).strip()

            args = '--display 1280x800 --mem 24576 --cpus 12 --refresh 120'
            kernel = '--cmdline console=hvc0 loglevel=4 rootwait virtio_snd.msg_timeout_ms=5000'
            self.assertEqual(run(), f'{binary} 0 0 {args} --perf-stats {kernel}')
            options = dict(FX_QUEUE_CACHE='1', FX_MVK_SYNC='1', FX_MVK_STATS='1', FX_MEM='20480')
            self.assertEqual(run(**options), f'{root}/probe/work/out/steamac-vm 1 1 '
                             + args.replace('24576', '20480') + f' --perf-stats {kernel}')
            self.assertEqual(run(FX_P34='1', FX_QUEUE_CACHE='1'),
                             f'{root.parent}/p34/work/out/steamac-vm 0 0 {args} --perf-stats {kernel}')
            self.assertEqual(run('play', FX_P34='1', **options), f'{binary} unset unset {args} {kernel}')
            local = root.parent / 'tcm-play'
            trial = local / 'trial'
            trial.mkdir(parents=True)
            exe = local / 'work/out/steamac-vm'
            tuned = args.replace('--cpus 12', '--cpus 8')
            self.assertEqual(run('play', trial, exe), f'{exe} 0 unset {tuned} {kernel}')
            self.assertEqual(run('play', trial, exe, MVK_CONFIG_SYNCHRONOUS_QUEUE_SUBMITS='1'),
                             f'{exe} 1 unset {tuned} {kernel}')
            self.assertEqual(run('play', live, exe), f'{exe} unset unset {args} {kernel}')
            self.assertEqual(run('play', trial, binary), f'{binary} unset unset {args} {kernel}')
            self.assertEqual(run('play', trial, exe, 'kosmickrisp'), f'{exe} unset unset {args} {kernel}')
            with self.assertRaises(subprocess.CalledProcessError):
                run(FX_P34='1')
            with self.assertRaises(subprocess.CalledProcessError):
                run(FX_MEM='32768')

    def test_road_requires_uninterrupted_game_focus(self):
        pair = ['perf: flush n=199 | shown n=190 p50', 'perf: presented n=189 zero=1 interval p5/p50/p95=16/25/33']
        log = ['input: guest focus game(2698940)', pair[0], pair[1].replace('189', '2')] + pair * 12
        rows, last = measure(log, 2)
        self.assertEqual((last, sum(r[2] for r in rows)), (len(log), 12 * 189))
        with self.assertRaises(SystemExit):
            measure(log[:-1], 2)
        log.insert(12, 'input: guest focus steam')
        with self.assertRaises(SystemExit):
            measure(log, 2)

    def test_metal_intervals(self):
        pair = ['perf: flush n=2 | shown n=2 p50', 'perf: intervals-us 20000,30000',
                'perf: presented n=2 zero=0 interval p5/p50/p95=20/25/30']
        log = ['input: guest focus game(2698940)'] + pair * 13
        samples = []
        measure(log, 2, intervals=samples)
        self.assertEqual(samples, [20000, 30000] * 12)
        self.assertEqual(low1([10000] * 198 + [30000, 50000]), 25)
        log[-2] = 'perf: intervals-us 20000'
        with self.assertRaises(SystemExit):
            measure(log, 2)

    def test_benchmark_uses_exact_window_and_host_activity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / 'marks').write_text('1700000000 100')
            (path / 'startline').write_text('1')
            log = ['input: guest focus game(2698940)', 'perf: active-us 99000000 foreground=1']
            for i in range(13):
                if i == 6:
                    log += ['perf: active-us 122000000 foreground=0', 'perf: active-us 123000000 foreground=1',
                            'perf: slow-flush-us 120000000 gap-us=51000',
                            'perf: mvk-us 122000000 ms=12.300 Wait for command buffer encoding',
                            'perf: gpu-us 124000000 wait-ms=2.000 run-ms=14.000']
                log += ['perf: flush n=200 | shown n=200 p50', 'perf: intervals-us ' + ','.join(['25000'] * 200),
                        f'perf: presented n=200 zero=0 interval p5/p50/p95=25/25/25 last-us={101000000+i*5000000}']
            stderr = path / 'vm.stderr'
            stderr.write_text('\n'.join(log))
            with redirect_stdout(io.StringIO()) as output:
                benchmark(path)
            text = output.getvalue()
            self.assertIn('20-60s host=background frames=1600 avg=40.00', text)
            self.assertIn('45-55s host=foreground frames=400', text)
            self.assertNotIn('flush slow_events', text)
            self.assertIn('mvk Wait for command buffer encoding slow_events=1 max_ms=12.30', text)
            self.assertIn('longest_wait_plus_run_ms=2.00+14.00', text)
            stderr.write_text('\n'.join(log).replace('zero=0', 'zero=1'))
            with self.assertRaises(SystemExit):
                benchmark(path)

    def test_memory_uses_presentation_time_not_log_order(self):
        samples = [(i * 1000000, c, d) for i, c, d in
                   [(0, 10, 0), (1, 20, 0), (2, 20, 3), (3, 10, 4), (5, 30, 4)]]
        reports = [(1000000, [20000] * 50), (5000000, [60000] + [20000] * 197)]
        self.assertEqual(list(memory_windows(samples, reports)), [(10, 0, 20000), (0, 3, 60000)])
        with self.assertRaises(SystemExit):
            list(memory_windows(samples, [reports[0], (6000000, reports[1][1])]))

        log = ['input: guest focus game(2698940)']
        for i in range(13):
            log += [f'perf: memory-us {i * 1000000} compressed-lifetime={i * 16384} decompressions={i}',
                    'perf: flush n=2 | shown n=2 p50', 'perf: intervals-us 20000,980000',
                    f'perf: presented n=2 zero=0 interval p5/p50/p95=20/20/980 last-us={(i + 1) * 1000000}']
        pairs = []
        measure(log, 2, memory=pairs)
        self.assertEqual(pairs, [(16384, 1, 980000)] * 11)
        log[-1] = log[-1].replace('zero=0', 'zero=1')
        pairs = []
        measure(log, 2, memory=pairs)
        self.assertEqual(pairs, [])
