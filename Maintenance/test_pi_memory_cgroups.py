import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    'pi_memory', Path(__file__).with_name('enable-pi-memory-cgroups.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class MemoryBootTests(unittest.TestCase):
    def test_preserves_every_existing_argument_and_adds_override(self):
        original = 'console=tty1 root=PARTUUID=example rootwait quiet'
        self.assertEqual(module.enabled_cmdline(original),
                         original + ' cgroup_enable=memory\n')

    def test_one_line_and_idempotent_with_existing_newline(self):
        result = module.enabled_cmdline('root=PARTUUID=example rootwait\n')
        self.assertEqual(len(result.splitlines()), 1)
        self.assertEqual(module.enabled_cmdline(result), result)

    def test_later_enable_overrides_earlier_disable(self):
        original = 'cgroup_disable=memory root=example cgroup_enable=memory\n'
        self.assertEqual(module.enabled_cmdline(original), original)

    def test_later_disable_gets_a_new_enable_override(self):
        original = 'root=example cgroup_enable=memory cgroup_disable=memory\n'
        self.assertTrue(module.enabled_cmdline(original).endswith('cgroup_enable=memory\n'))

    def test_combined_enable_is_recognised(self):
        original = 'root=example cgroup_enable=cpu,memory\n'
        self.assertEqual(module.enabled_cmdline(original), original)

    def test_refuses_ambiguous_or_damaged_boot_line(self):
        for value in ['', 'quiet', 'root=a root=b', 'root=a\nquiet\n', 'root=a\x00 quiet']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                module.enabled_cmdline(value)


if __name__ == '__main__':
    unittest.main()
