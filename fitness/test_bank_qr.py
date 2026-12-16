"""Synthetic image for storage tests only; not a valid payment QR."""
import base64,struct,zlib,unittest,tempfile
from fitness.business import FitnessBusiness,BusinessError
from fitness.bank_qr import BankQR,save_qr,read_qr
from pathlib import Path

def sample_png():
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))
    raw=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",128,128,8,0,0,0,0))+chunk(b"IDAT",zlib.compress(b"\x00"+b"\xff"*128)*0+zlib.compress((b"\x00"+b"\xff"*128)*128))+chunk(b"IEND",b"")
    return base64.b64encode(raw).decode()

class BankQRTests(unittest.TestCase):
    def test_confirmation_and_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=FitnessBusiness(Path(tmp)/"test.sqlite")
            with self.assertRaises(BusinessError):save_qr(s,BankQR(png=sample_png(),beneficiary="Demo"))
            with self.assertRaises(BusinessError):save_qr(s,BankQR(png="bad",beneficiary="Demo",confirmed=True))
            save_qr(s,BankQR(png=sample_png(),beneficiary="Demo",confirmed=True))
            self.assertEqual(read_qr(s,include_image=True)["png"],sample_png())
            self.assertNotIn("png",read_qr(s))
            save_qr(s,BankQR())
            self.assertFalse(read_qr(s)["configured"])
