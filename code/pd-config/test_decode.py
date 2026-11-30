"""python3 test_decode.py - self-check of the image parsers (no TI files needed)."""
import decode

# two records (0x27, 3 bytes; 0x70, 1 byte), then a non-record byte
blob = bytes([0xAA, 0x0F, 0x27, 0, 2, 0x05, 0x09, 0x14, 0x0F, 0x70, 0, 0, 0x03, 0x64])
assert decode.parse_records(blob, 1) == {0x27: b"\x05\x09\x14", 0x70: b"\x03"}
# PP3 Config = bits 18:16 of 0x27 -> 4
assert decode.field_value(b"\x05\x09\x14", dict(off=16, n=3)) == 4
# event table: 1-byte write, 2-byte write, a 1-byte non-write, then end (0)
ev = bytes.fromhex("7b62011000" "7b6301010348" "09010000" "00")
assert decode.bq_events(ev, 0) == [(0x7B, 0x62, 1, b"\x10\x00"),
                                   (0x7B, 0x63, 1, b"\x01\x03\x48"),
                                   (0x09, 0x01, 0, b"\x00")]
assert decode.parse_enum("[Off=0;On=1]") == {0: "Off", 1: "On"}
assert decode.parse_enum("[0,127,1,W]") == {}
print("ok")
