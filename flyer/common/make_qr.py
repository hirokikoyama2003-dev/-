"""QRコードをSVGで書き出す。使い方: python3 make_qr.py <URLまたは tel:0334277711> <出力.svg> [version]"""
import sys
import segno
qr = segno.make(sys.argv[1], error="m", micro=False, boost_error=True,
                version=int(sys.argv[3]) if len(sys.argv) > 3 else None)
qr.save(sys.argv[2], scale=10, border=4, dark="#000000", light="#ffffff")
print(f"version {qr.version}, error {qr.error}, {qr.symbol_size(border=4)[0]} modules")
