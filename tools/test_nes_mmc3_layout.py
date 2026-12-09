# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Host-side tests for the experimental MMC3 bank layout planner."""
import unittest
from nes_mmc3_layout import BANK_BYTES, MAX_BANKS, NROM_PRG_BYTES, RESIDENT_BYTES, Chunk, plan


class Mmc3LayoutTests(unittest.TestCase):
    def test_small_games_stay_nrom(self):
        layout = plan(NROM_PRG_BYTES, 0, [Chunk('unused', 20)])
        self.assertEqual((layout.format, layout.mapper, layout.prg_bytes), ('NROM-256', 0, 32768))
        self.assertEqual(layout.placements, ())

    def test_data_only_and_banked_code_are_distinguished(self):
        data_only = plan(NROM_PRG_BYTES + 1, 15000, data_chunks=[Chunk('map', 5000)])
        self.assertEqual((data_only.format, data_only.mapper, data_only.prg_bytes), ('MMC3', 4, 32768))
        self.assertFalse(data_only.requires_banked_calls)
        layout = plan(NROM_PRG_BYTES + 1, 12000,
                      code_chunks=[Chunk('event_a', 5000), Chunk('event_b', 4000)],
                      data_chunks=[Chunk('tiles', 6000), Chunk('map', 2000)])
        self.assertTrue(layout.requires_banked_calls)
        self.assertEqual(layout.prg_bytes, 65536)
        self.assertEqual([item.bank for item in layout.placements], [0, 1, 2, 2])
        self.assertEqual(layout.placements[-1].offset, 6000)

    def test_rejects_unmovable_sections(self):
        with self.assertRaisesRegex(ValueError, 'resident'):
            plan(NROM_PRG_BYTES + 1, RESIDENT_BYTES + 1, data_chunks=[Chunk('map', 5)])
        with self.assertRaisesRegex(ValueError, '8 KiB'):
            plan(NROM_PRG_BYTES + 1, 1, data_chunks=[Chunk('map', BANK_BYTES + 1)])
        with self.assertRaisesRegex(ValueError, 'no code or data'):
            plan(NROM_PRG_BYTES + 1, 1)

    def test_mmc3_capacity_limit(self):
        chunks = [Chunk(f'data_{i}', BANK_BYTES) for i in range(MAX_BANKS - 2)]
        layout = plan(NROM_PRG_BYTES + 1, 1, data_chunks=chunks)
        self.assertEqual(layout.prg_bytes, 512 * 1024)
        with self.assertRaisesRegex(ValueError, 'maximum'):
            plan(NROM_PRG_BYTES + 1, 1, data_chunks=chunks + [Chunk('extra', BANK_BYTES)])


if __name__ == '__main__':
    unittest.main()
