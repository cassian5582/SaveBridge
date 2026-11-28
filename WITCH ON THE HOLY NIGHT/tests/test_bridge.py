import hashlib
import random
import struct
import tempfile
import unittest
from pathlib import Path
import sys
import zipfile
import contextlib
import io

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from savebridge.codec import (decode_sdc, decode_dcfs, decode_state,
                              encode_sdc, encode_dcfs, encode_state)
from savebridge.formats import (encode_sud, decode_sud, pc_files, switch_records,
                                BASE, STRIDE, SIZE, page)
from savebridge.forward import ForwardConverter, F_BITS, F_BYTES
from savebridge.reverse import reconstruct, read_f
from savebridge.profile import load_profile
from savebridge.bridge import convert, to_switch, to_pc
from savebridge.automatic import detect_source
from savebridge.defaults import new_switch_save, CONFIG_DEFAULTS
from app import main

FIXTURES = Path(__file__).parent/'fixtures'


class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = load_profile()
        cls.native = decode_state(decode_dcfs(decode_sdc(
            (FIXTURES/'native-initial.sdc').read_bytes()))[-1])
        cls.swpage = (FIXTURES/'native-switch-page.bin').read_bytes()

    def test_native_sdc_fixture(self):
        self.assertEqual(hashlib.sha256(self.native).hexdigest(),
                         'f00cbf9d8db3cdc34f2c11aa900a750c7890cdd96ffad11af58023153854ac2f')

    def test_sdc_checksum_rejects_corruption(self):
        data = bytearray((FIXTURES/'native-initial.sdc').read_bytes());data[-1] ^= 1
        with self.assertRaisesRegex(ValueError, 'checksum'):
            decode_sdc(data)

    def test_encoder_nontrivial_sizes_and_seed_carry(self):
        rng = random.Random(711)
        for data in [b'\0'*100_003, bytes(range(256))*10,
                     bytes(rng.randrange(256) for _ in range(65_539)), self.native]:
            self.assertEqual(decode_state(encode_state(data)), data)
            self.assertEqual(decode_state(decode_dcfs(decode_sdc(
                encode_sdc(encode_dcfs(data), seed=0xffffffff)))[0]), data)

    def test_forward_native_script_and_position_calibration(self):
        result, details = ForwardConverter(self.profile).page(self.native, b'$000000')
        self.assertEqual(result[8:30], self.swpage[8:30])
        self.assertEqual(struct.unpack_from('<qqH', result, 8), (841, 860, 1))
        for layer, image, x, y in [(1, 415, 120.0, 90.66666412353516),
                                   (2, 1234, 119.0, 105.33333587646484)]:
            self.assertEqual(struct.unpack_from('<h', result, 88+2*layer)[0], image)
            self.assertEqual(struct.unpack_from('<f', result, 84+164+4*layer)[0], x)
            self.assertEqual(struct.unpack_from('<f', result, 84+324+4*layer)[0], y)

    def test_text_page_mode_regression(self):
        p, _ = ForwardConverter(self.profile).page(self.native, b'$000000')
        self.assertEqual(F_BITS.index(822), 11)
        self.assertTrue(p[12955] & 8)
        self.assertEqual(p[12955] & 8, self.swpage[12955] & 8)

    def test_reverse_compiled_pc_context(self):
        raw, details = reconstruct(self.swpage, self.profile)
        self.assertEqual(details['pc'], 0x760)
        self.assertEqual(struct.unpack_from('<I', raw, 0x1010)[0], 0x760)
        self.assertEqual(struct.unpack_from('<I', raw, 0x100c)[0], 6)
        self.assertEqual(struct.unpack_from('<6I', raw, 12), (1, 1, 1, 0, 0, 0x7dcd))
        self.assertEqual(struct.unpack_from('<I', raw, 0x135c8)[0], 44)
        self.assertEqual(raw[0x1352c:0x13534], b'1_0.chs\0')

    def test_reverse_sud_native_container_fields(self):
        raw, details = reconstruct(self.swpage, self.profile)
        sud = encode_sud(raw, b'$000000', '1_0', 1, details['pc'], 0,
                         (2026, 1, 16, 19, 24, 28), 0)
        self.assertEqual(sud[:4], b'\0\0\x01\0')
        self.assertEqual(struct.unpack_from('<4I', sud, 0x19c), (0x760, 1, 0, 0))
        self.assertEqual(sud[-516:], bytes(516))
        self.assertEqual(decode_sud(sud), (raw, 1))
        with self.assertRaises(ValueError):decode_sud(sud[:-1])

    def test_profile_mismatch_rejected(self):
        p = bytearray(self.swpage);struct.pack_into('<q', p, 8, 999999)
        with self.assertRaisesRegex(ValueError, 'offsets'):
            reconstruct(p, self.profile)

    def test_bgm_round_trip(self):
        p = bytearray(self.swpage)
        struct.pack_into('<h', p, 38, 20);struct.pack_into('<h', p, 13276, 255)
        raw, _ = reconstruct(p, self.profile)
        self.assertIn(b'M19.hw\0\0'+struct.pack('<III', 100, 64, 1), raw)
        returned, _ = ForwardConverter(self.profile).page(raw, b'$000000')
        self.assertEqual(struct.unpack_from('<h', returned, 38)[0], 20)

    def test_signed_chapter_window_and_teatime_preview(self):
        scene = 138
        e = self.profile['scenes'][scene]['messages']['$024121']
        p = bytearray(self.swpage)
        struct.pack_into('<qqHHH', p, 8, e[0], e[1], scene, e[2], e[3])
        p[14016:14528] = bytes(512);p[14016:14023] = b'$024121'
        p[12961+F_BYTES.index(23)] = 141
        p[12961+F_BYTES.index(1105)] = 2
        raw, d = reconstruct(p, self.profile)
        self.assertEqual(struct.unpack_from('<i', raw, 0x11020+4*23)[0], -115)
        self.assertEqual(d['read_idx'], -1)
        sud = encode_sud(raw, b'$024121', 'TEATIME1', scene, d['pc'], d['read_idx'],
                         (2026, 9, 6, 14, 30, 16), 2)
        self.assertEqual(struct.unpack_from('<I', sud, 20)[0], 141)
        self.assertEqual(struct.unpack_from('<I', sud, 0x118)[0], 2)
        self.assertEqual(struct.unpack_from('<4I', sud, 0x19c), (2380, 138, 0xffffffff, 0))

    def test_safe_zip_basename_and_duplicate_handling(self):
        raw, details = reconstruct(self.swpage, self.profile)
        sud = encode_sud(raw, b'$000000', '1_0', 1, details['pc'], 0,
                         (2026, 1, 16, 19, 24, 28), 0)
        with tempfile.TemporaryDirectory() as temp:
            zpath = Path(temp)/'UserData.zip'
            with zipfile.ZipFile(zpath, 'w') as z:
                z.writestr('nested/UserData/WitchOnTheHolyNight000.sud', sud)
            self.assertEqual(pc_files(zpath), {0: sud})
            with zipfile.ZipFile(zpath, 'a') as z:
                z.writestr('WitchOnTheHolyNight000.sud', sud)
            with self.assertRaisesRegex(ValueError, 'Duplicate'):pc_files(zpath)

    def test_whole_pipeline_and_first_launch_regression(self):
        data = bytearray(SIZE)
        record = bytearray(STRIDE);struct.pack_into('<HHI', record, 0, 1000, 1, 0)
        record[8:8+14528] = self.swpage
        struct.pack_into('<H5B', record, 28040, 2026, 1, 16, 19, 24, 28)
        data[BASE:BASE+STRIDE] = record
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp);source = root/'savedata000';source.write_bytes(data)
            pcdir, swdir = root/'pc saves with spaces', root/'Switch output'
            report = to_pc(source, pcdir)
            self.assertFalse(report['failed'])
            report = to_switch(pcdir, source, swdir)
            result = (swdir/'savedata000').read_bytes()
            self.assertEqual(struct.unpack_from('<h', result, 344)[0], 1)
            records = switch_records(result)
            self.assertEqual(records[0], records[122])
            self.assertEqual(page(records[0])[8:30], self.swpage[8:30])
            self.assertEqual(source.read_bytes(), bytes(data))
            before = (swdir/'savedata000').read_bytes()
            with self.assertRaisesRegex(ValueError, 'already exists'):
                to_switch(pcdir, source, swdir)
            self.assertEqual((swdir/'savedata000').read_bytes(), before)

    def make_pc_source(self, directory, slot=0):
        path = Path(directory)/f'WitchOnTheHolyNight{slot:03}.sud'
        path.write_bytes(encode_sud(self.native, b'$000000', '1_0', 1, 0x760, 0,
                                    (2026, 1, 16, 19, 24, 28), slot))
        return path

    def test_default_system_has_no_progress(self):
        data = new_switch_save()
        self.assertEqual(len(CONFIG_DEFAULTS), 320)
        self.assertEqual(struct.unpack_from('<I', data)[0], 0x10000)
        self.assertEqual(struct.unpack_from('<h', data, 4+0x24)[0], -1)
        self.assertEqual(struct.unpack_from('<h', data, 4+0x14)[0], 127)
        self.assertEqual(data[324:], bytes(SIZE-324))

    def test_detect_original_save_formats(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pc = self.make_pc_source(root)
            self.assertEqual(detect_source(pc)[1], 'pc-to-switch')
            self.assertEqual(detect_source(root)[1], 'pc-to-switch')
            archive = root/'UserData.zip'
            with zipfile.ZipFile(archive, 'w') as z:z.write(pc, pc.name)
            self.assertEqual(detect_source(archive)[1], 'pc-to-switch')
            swdir = root/'Switch backup';swdir.mkdir()
            sw = swdir/'savedata000';sw.write_bytes(new_switch_save())
            self.assertEqual(detect_source(sw), (sw.resolve(), 'switch-to-pc'))
            self.assertEqual(detect_source(swdir), (sw.resolve(), 'switch-to-pc'))

    def test_single_input_both_directions_and_repeat_output(self):
        with tempfile.TemporaryDirectory(prefix='one input ') as temp:
            root = Path(temp);pc = self.make_pc_source(root)
            original = pc.read_bytes()
            report = convert(pc)
            self.assertEqual(report['system_settings'], 'built-in-defaults')
            output = Path(report['output_directory'])
            self.assertEqual(output.parent, root)
            sw = output/'savedata000';first = sw.read_bytes()
            self.assertEqual(set(switch_records(first)), {0, 122})
            self.assertEqual(struct.unpack_from('<h', first, 344)[0], 1)
            self.assertEqual(first[984:5528], bytes(5528-984))
            repeat = convert(pc)
            self.assertNotEqual(repeat['output_directory'], str(output))
            self.assertEqual(sw.read_bytes(), first)
            with contextlib.redirect_stdout(io.StringIO()):
                code = main([str(sw)])
            self.assertEqual(code, 0)
            reverse = output/'savedata000-to-Windows'
            self.assertEqual(set(pc_files(reverse)), {0, 130})
            self.assertEqual(pc.read_bytes(), original)

    def test_cli_single_path_needs_no_output_or_base(self):
        with tempfile.TemporaryDirectory() as temp:
            source = self.make_pc_source(temp)
            with contextlib.redirect_stdout(io.StringIO()) as log:
                code = main([str(source)])
            self.assertEqual(code, 0)
            output = Path(temp)/(source.stem+'-to-Switch')
            self.assertTrue((output/'savedata000').is_file())
            self.assertIn(str(output).replace('\\', '\\\\'), log.getvalue())
            with contextlib.redirect_stdout(io.StringIO()):
                code = main(['to-switch', '--source', str(source)])
            self.assertEqual(code, 0)
            self.assertTrue(output.with_name(output.name+'-2').is_dir())

    def test_quick_only_input_can_continue(self):
        with tempfile.TemporaryDirectory() as temp:
            report = convert(self.make_pc_source(temp, slot=120))
            data = (Path(report['output_directory'])/'savedata000').read_bytes()
            self.assertEqual(set(switch_records(data)), {120, 122})

    def test_ambiguous_folder_and_unknown_input_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp);self.make_pc_source(root)
            (root/'savedata000').write_bytes(new_switch_save())
            with self.assertRaisesRegex(ValueError, 'both platforms'):detect_source(root)
            unknown = root/'not-a-save';unknown.write_bytes(b'hello')
            with self.assertRaisesRegex(ValueError, 'Unsupported original'):convert(unknown)


if __name__ == '__main__':
    unittest.main()
