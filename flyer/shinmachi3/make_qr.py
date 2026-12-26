"""チラシ用QRコードを img/qr.svg に書き出す。使い方: python3 make_qr.py <URL>"""
import sys
import segno
qr = segno.make(sys.argv[1], error="m", micro=False, boost_error=True)
qr.save("img/qr.svg", scale=10, border=4, dark="#000000", light="#ffffff")
print(f"version {qr.version}, error {qr.error}, {qr.symbol_size(border=4)[0]} modules")
