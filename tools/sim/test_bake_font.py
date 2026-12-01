# Copyright (c) 2026, CoffeeMuse
# SPDX-License-Identifier: ISC

"""The bake's rule for ink the threshold drops (bake_font.py, #57), on drawings made here."""

import os
import tempfile
import unittest

from PIL import Image

from bake_font import (GLYPH_FILES, SCALE, ZONES_10_OVER_CAPITAL, ZONES_10_OVER_LOWER, ZONES_10_PLAIN, ZONES_14,
                       GlyphFileError, NoRoom, _squeeze, overlay, pixels, read_glyphs, sheet_codes, sheet_label,
                       shorten, zones_for)


def drawing(*boxes):
    """A 160 px drawing, 6 x 6 pixels at 16 px, with each box (x0, y0, x1, y1) inked: 160 px units, x1 and y1 outside it."""
    big = Image.new('L', (6 * SCALE, 6 * SCALE), 0)
    for box in boxes:
        big.paste(255, box)
    return big


class TestBakeRule(unittest.TestCase):
    def test_a_dot_inside_a_pixel_lights_it_at_the_threshold(self):
        self.assertEqual(pixels(drawing((10, 10, 19, 19))), ({(1, 1)}, set()))  # 81% of (1, 1)

    def test_a_dot_across_a_pixel_edge_keeps_its_most_covered_pixel(self):
        # 45% of (1, 1) and 36% of (2, 1): the threshold drops both.
        self.assertEqual(pixels(drawing((15, 10, 24, 19))), ({(1, 1)}, {(1, 1)}))

    def test_each_dropped_dot_keeps_a_pixel(self):
        self.assertEqual(pixels(drawing((15, 10, 24, 19), (45, 10, 54, 19)))[1], {(1, 1), (4, 1)})

    def test_a_tie_keeps_the_leftmost_pixel_then_the_topmost(self):
        self.assertEqual(pixels(drawing((15, 10, 25, 19)))[1], {(1, 1)})  # 45% each of (1, 1) and (2, 1)
        self.assertEqual(pixels(drawing((10, 15, 19, 25)))[1], {(1, 1)})  # 45% each of (1, 1) and (1, 2)

    def test_a_blob_with_less_ink_than_the_threshold_stays_dropped(self):
        self.assertEqual(pixels(drawing((10, 10, 14, 20))), (set(), set()))  # 40% of (1, 1)
        speck = drawing()
        speck.putpixel((15, 15), 1)
        self.assertEqual(pixels(speck), (set(), set()))

    def test_a_hairline_keeps_as_many_pixels_as_its_ink_fills(self):
        # 40% of each of (1, 1) to (1, 5): two pixels of ink, all tied, so the topmost two.
        self.assertEqual(pixels(drawing((13, 10, 17, 60))), ({(1, 1), (1, 2)}, {(1, 1), (1, 2)}))

    def test_a_blob_that_lights_a_pixel_of_its_own_keeps_no_other(self):
        # 60% of (1, 1), then a tail of 40% down (1, 2) and (1, 3): the tail stays dropped.
        self.assertEqual(pixels(drawing((10, 10, 16, 20), (10, 20, 14, 40))), ({(1, 1)}, set()))

    def test_a_blob_that_only_shares_a_pixel_another_lights_keeps_its_own(self):
        # The dot puts 45% in (1, 1) and 27% in (2, 1). The stroke beside it puts 60% in (2, 1),
        # so (2, 1) is lit as the stroke's, and the dot keeps (1, 1).
        self.assertEqual(pixels(drawing((15, 10, 23, 19), (24, 10, 30, 20))), ({(1, 1), (2, 1)}, {(1, 1)}))


def glyph(*rows):
    """A 19-line glyph: rows {y: bits}."""
    found = dict(rows)
    return [found.get(y, 0) for y in range(19)]


DOTS = 0b100100     # two dots, columns 2 and 5
STEMS = 0b1000010   # two stems, columns 1 and 6
BAR = 0b11111110    # columns 1-7


class TestShortenRule(unittest.TestCase):
    """Model 3's and Model 4's cells from the 19-line glyphs (#110, #127): zones that keep capitals, x-height and
    baseline on the same lines in every glyph; inside a zone, blank rows at its outer end go first, then the
    adjacent rows most alike are ORed; a mark apart from its letter at 19 lines stays apart."""

    def test_the_zones(self):
        self.assertEqual(ZONES_14, ((0, 4, 2, 'top'), (5, 6, 2, None), (7, 13, 7, None), (14, 18, 3, 'bottom')))
        self.assertEqual(ZONES_10_PLAIN, ((0, 3, 1, 'top'), (4, 6, 2, 'top'), (7, 13, 5, None), (14, 18, 2, 'bottom')))
        self.assertEqual(ZONES_10_OVER_LOWER, ((0, 4, 1, 'top'), (5, 6, 2, None), (7, 13, 5, None), (14, 18, 2, 'bottom')))
        self.assertEqual(ZONES_10_OVER_CAPITAL, ((0, 4, 2, 'top'), (5, 6, 1, None), (7, 13, 5, None), (14, 18, 2, 'bottom')))

    def test_14_lines_cut_rows_3_to_16(self):
        rows = glyph(*((y, 1 << (y % 9)) for y in range(3, 17)))
        self.assertEqual(shorten(rows, 14), rows[3:17])

    def test_10_lines_ink_from_row_4_stands_on_line_1(self):
        rows = glyph(*((y, STEMS) for y in range(4, 15)))
        self.assertEqual(zones_for(rows, 10), ZONES_10_PLAIN)
        self.assertEqual(shorten(rows, 10)[:2], [0, STEMS])

    def test_10_lines_a_capital_from_row_5_stands_on_line_1(self):
        # An E: without the capitals zone's outer top, its row 5 ORs into row 6 and it starts on line 2.
        rows = glyph((5, BAR), *((y, 0b10) for y in range(6, 13)), (13, BAR))
        self.assertEqual(shorten(rows, 10), [0, BAR, 0b10, 0b10, 0b10, 0b10, 0b10, BAR, 0, 0])

    def test_10_lines_a_mark_over_a_capital_keeps_two_lines(self):
        rows = glyph((3, 0b0010100), (4, 0b0101010), *((y, STEMS) for y in range(5, 15)))
        self.assertEqual(zones_for(rows, 10), ZONES_10_OVER_CAPITAL)
        self.assertEqual(shorten(rows, 10)[:2], [0b0010100, 0b0101010])

    def test_10_lines_a_mark_alone_takes_the_capitals_layout(self):
        self.assertEqual(zones_for(glyph((2, BAR), (3, BAR)), 10), ZONES_10_OVER_CAPITAL)

    def test_10_lines_a_mark_over_lower_case_gets_one_line(self):
        rows = glyph((3, 0b0001000), *((y, STEMS) for y in range(7, 15)))
        self.assertEqual(zones_for(rows, 10), ZONES_10_OVER_LOWER)
        self.assertEqual(shorten(rows, 10)[:4], [0b0001000, 0, 0, STEMS])

    def test_identical_rows_merge_before_a_curves(self):
        # An o's rows 7-13 to 5 lines: two of its three identical sides go; its curves stay.
        rows = glyph((7, 0b0011100), (8, 0b0100010), (9, 0b1000001), (10, 0b1000001), (11, 0b1000001),
                     (12, 0b0100010), (13, 0b0011100))
        self.assertEqual(shorten(rows, 10)[3:8], [0b0011100, 0b0100010, 0b1000001, 0b0100010, 0b0011100])

    def test_blank_rows_at_a_zones_outer_end_go_first(self):
        # A descender on rows 14-15: its rows become lines 8 and 9 as they are, not ORed.
        rows = glyph(*((y, STEMS) for y in range(7, 14)), (14, 0b0000110), (15, 0b0000010))
        self.assertEqual(shorten(rows, 10)[8:], [0b0000110, 0b0000010])

    def test_a_gap_row_isnt_spent_while_another_pair_will_do(self):
        # Row 8, blank between ink, differs from row 7 by one pixel, the least of any pair; ORing them would
        # join the dot to what's below it.
        rows = glyph((7, 1), (9, 0b111111110), (10, 1), (11, 0b111111110), (12, 1), (13, 0b111111110))
        self.assertEqual(shorten(rows, 10)[3:5], [1, 0])

    def test_a_mark_that_touches_takes_a_line_from_the_capitals(self):
        # Dots on row 0 over a blank row: two mark lines can't keep them apart at 14 lines, three can.
        rows = glyph((0, DOTS), *((y, STEMS) for y in range(2, 15)))
        self.assertEqual(shorten(rows, 14)[:3], [DOTS, 0, STEMS])

    def test_a_mark_with_no_room_stops_the_bake(self):
        # Two parts apart only inside the descenders zone: no line from the capitals can help.
        with self.assertRaises(NoRoom):
            shorten(glyph((14, DOTS), (16, STEMS)), 10)

    def test_the_capitals_zone_keeps_a_line_for_its_ink(self):
        # A mark over a capital whose rows 5-6 hold a bar: the capitals zone's one line can't go to the mark, or
        # the bar would be lost.
        rows = glyph((0, DOTS), (2, DOTS), (4, DOTS), (5, BAR), (6, BAR), *((y, STEMS) for y in range(7, 14)))
        with self.assertRaises(NoRoom):
            shorten(rows, 10)

    def test_a_gap_merge_goes_by_what_differs_not_by_a_rows_value(self):
        # Every pair ORs a gap: the one-dot row takes it, not the row whose bits are the smallest number.
        (one, two, low) = (0b100000000, 0b110000000, 0b000000011)
        self.assertEqual(_squeeze([one, 0, two, 0, low], 4, {1, 3}, None), [one, two, 0, low])

    def test_a_height_with_no_zones_is_refused(self):
        with self.assertRaises(ValueError):
            shorten(glyph(*((y, STEMS) for y in range(7, 15))), 12)

    def test_19_lines_are_as_they_are(self):
        rows = glyph((5, DOTS), *((y, STEMS) for y in range(7, 15)))
        self.assertEqual(shorten(rows, 19), rows)


HEADER = ('// Copyright 2011-2021 The 3270font Project Authors (https://github.com/rbanffy/3270font)\n'
          '// Copyright 2022 The 3270font Authors (https://github.com/rbanffy/3270font)\n'
          '// Copyright (c) 2026, CoffeeMuse\n'
          '// SPDX-License-Identifier: OFL-1.1\n')
E_10 = ['.........', '.#######.', '.#.......', '.#.......', '.#####...', '.#.......', '.#.......', '.#######.',
        '.........', '.........']
E_10_ROWS = [0, 0xFE, 0x02, 0x02, 0x3E, 0x02, 0x02, 0xFE, 0, 0]


class TestGlyphFiles(unittest.TestCase):
    """The hand-drawn glyphs the bake lays over the zone rule's (#127)."""

    def read(self, text, height=10):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'glyphs.txt')
            with open(path, 'w', encoding='utf-8', newline='') as stream:
                stream.write(text)
            return read_glyphs(path, height)

    def test_a_block_reads_as_rows(self):
        self.assertEqual(self.read(HEADER + '\na4 E\n' + '\n'.join(E_10) + '\n'), {0xA4: E_10_ROWS})

    def test_upper_case_crlf_and_trailing_spaces_read_the_same(self):
        text = HEADER + '\nA4 E\n' + '\n'.join(line + '  ' for line in E_10) + '\n'
        self.assertEqual(self.read(text.replace('\n', '\r\n')), {0xA4: E_10_ROWS})

    def test_a_byte_order_mark_reads_the_same(self):
        # Editors on Windows often save UTF-8 with a BOM.
        self.assertEqual(self.read('\ufeff' + HEADER + '\na4 E\n' + '\n'.join(E_10) + '\n'), {0xA4: E_10_ROWS})

    def test_no_file_or_no_blocks_means_no_replacements(self):
        self.assertEqual(read_glyphs(os.path.join(tempfile.gettempdir(), 'no-such-glyphs.txt'), 10), {})
        self.assertEqual(self.read(HEADER), {})

    def test_refusals(self):
        cases = {
            'too few lines': '\na4 E\n' + '\n'.join(E_10[:9]) + '\n',
            'eight columns': '\na4 E\n' + '\n'.join(E_10[:9] + ['........']) + '\n',
            'not # or .': '\na4 E\n' + '\n'.join(E_10[:9] + ['....x....']) + '\n',
            'a code twice': ('\na4 E\n' + '\n'.join(E_10) + '\n') * 2,
            'not a code': '\ng4 E\n' + '\n'.join(E_10) + '\n',
            'the wrong character': '\na4 F\n' + '\n'.join(E_10) + '\n',
        }
        for (name, body) in cases.items():
            with self.subTest(name), self.assertRaisesRegex(GlyphFileError, r'glyphs\.txt:\d+: '):
                self.read(HEADER + body)

    def test_overlay_replaces_the_drawn_codes_only(self):
        table = [[0] * 10 for _ in range(256)]
        table[0xA4] = [0, 1] + [0] * 8
        table[0xA5] = [0, 2] + [0] * 8
        out = overlay(table, {0xA4: E_10_ROWS}, 10)
        self.assertEqual((out[0xA4], out[0xA5], table[0xA4]), (E_10_ROWS, [0, 2] + [0] * 8, [0, 1] + [0] * 8))

    def test_overlay_refuses_a_code_the_rule_draws_blank(self):
        with self.assertRaisesRegex(GlyphFileError, 'a4'):
            overlay([[0] * 10 for _ in range(256)], {0xA4: E_10_ROWS}, 10)

    def test_the_glyph_files_carry_the_ofl_header_and_read(self):
        for (height, path) in GLYPH_FILES.items():
            with open(path, encoding='utf-8') as stream:
                self.assertEqual(stream.read()[:len(HEADER)], HEADER, path)
            self.assertIsInstance(read_glyphs(path, height), dict)


class TestSheet(unittest.TestCase):
    """The sheet the review reads (#127): every glyph with ink, the hand-drawn ones marked."""

    def test_the_sheet_shows_every_glyph_with_ink(self):
        table = [[0] * 19 for _ in range(256)]
        (table[0x00][5], table[0xA4][9]) = (1, 1)
        self.assertEqual(sheet_codes(table), [0x00, 0xA4])

    def test_a_drawn_glyph_is_labelled_with_its_heights(self):
        self.assertEqual(sheet_label(0xA4, 'U+0045', {14: [], 10: [0xA4]}), 'A4 U+0045 drawn at 10')
        self.assertEqual(sheet_label(0xA4, 'U+0045', {14: [0xA4], 10: [0xA4]}), 'A4 U+0045 drawn at 14, 10')
        self.assertEqual(sheet_label(0xA4, 'U+0045', {14: [], 10: []}), 'A4 U+0045')
