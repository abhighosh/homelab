import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('extra',Path(__file__).with_name('setup-additional-emulator.py'))
extra=importlib.util.module_from_spec(spec);spec.loader.exec_module(extra)


class AdditionalEmulatorTests(unittest.TestCase):
    def test_register_preserves_original_records(self):
        data=bytearray(0x650);data[16:32]=b'\x11'*16;data[32:48]=b'\x11'*16
        owner='DA60'+'AB'*14
        out,slot=extra.register_owner(bytes(data),owner)
        self.assertEqual(slot,1);self.assertEqual(out[:216],data[:216])
        self.assertEqual(out[216:232][::-1].hex().upper(),owner)
        self.assertEqual(len(out),0x650)
        self.assertEqual(extra.register_owner(out,owner),(out,1))

    def test_unknown_profile_format_rejected(self):
        with self.assertRaises(ValueError):extra.register_owner(b'wrong','DA60'+'AB'*14)

    def test_ini_keeps_unrelated_settings(self):
        src='[System]\ncurrent_user=0\ncurrent_user\\default=true\n[Other]\nvalue=keep\n'
        out=extra.patch_ini(src,{'System':{'current_user':1},'Data%20Storage':{'nand_directory':'/private/nand'}})
        self.assertIn('current_user=1\ncurrent_user\\default=false',out)
        self.assertIn('[Other]\nvalue=keep',out)
        self.assertIn('nand_directory=/private/nand',out)

    def test_shortcut_roundtrip_and_target_only(self):
        tree={'shortcuts':(0,{'0':(0,{'appid':(2,0xf0000000),'exe':(1,'"/old/image"'),'appname':(1,'unchanged'),'tags':(0,{})})})}
        raw=extra.encode_vdf(tree);out=extra.decode_vdf(raw)
        self.assertEqual(extra.encode_vdf(out),raw)
        out['shortcuts'][1]['0'][1]['exe']=(1,'"/new/wrapper"')
        self.assertEqual(out['shortcuts'][1]['0'][1]['appname'][1],'unchanged')


if __name__=='__main__':unittest.main()
